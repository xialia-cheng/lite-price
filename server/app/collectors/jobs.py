"""Single worker consumes both scheduled and administrator requests."""

import httpx
from sqlalchemy import insert, select, update

from app.catalog.registry import PRODUCTS, endpoints, meta, set_meta, sync
from app.core.config import settings
from app.core.db import engine
from app.core.schema import (
    collector_runs,
    official_prices,
    quotes,
    relay_quotes,
    sources,
)
from app.core.security import error, now
from app.normalize.pipeline import digest, ingest
from app.notify.mail import MailSender

from .adapters import collect


def enqueue(db, key):
    s = db.execute(select(sources).where(sources.c.key == key)).first()
    if not s:
        error("not_found", 404)
    if not settings.collector_enabled or not s.enabled:
        error("source_disabled", 409)
    if (
        meta(db, "pending:" + key) == "1"
        or int(meta(db, "lease:" + key, 0)) > now()
        or (s.health == "down" and int(meta(db, "probe:" + key, 0)) > now())
    ):
        error("collector_busy", 409)
    set_meta(db, "pending:" + key, 1)


def notify(key, reason):
    if not settings.admin_email:
        return
    with engine.begin() as db:
        db.exec_driver_sql("BEGIN IMMEDIATE")
        if now() - int(meta(db, "alert:" + key, 0)) < 86400:
            return
        set_meta(db, "alert:" + key, now())
    MailSender().alert(settings.admin_email, f"{key} · {reason}")


def run(key, transport=None, manual=False):
    if not settings.collector_enabled:
        return
    start = now()
    with engine.begin() as db:
        db.exec_driver_sql("BEGIN IMMEDIATE")
        sync(db)
        src = db.execute(select(sources).where(sources.c.key == key)).first()
        if not src or not src.enabled or int(meta(db, "lease:" + key, 0)) > start:
            return
        if src.health == "down" and int(meta(db, "probe:" + key, 0)) > start:
            return
        if manual and meta(db, "pending:" + key) != "1":
            return
        set_meta(db, "lease:" + key, start + 900)
        set_meta(db, "pending:" + key, 0)
    reason = None
    try:
        with httpx.Client(transport=transport) as client:
            records = collect(
                key, endpoints()[key], client, settings.aiprice_official_url
            )
        if not records:
            raise ValueError("Empty response")
        t = now()
        fingerprint = digest([PRODUCTS, records] if key == "aiprice" else records)
        with engine.begin() as db:
            db.exec_driver_sql("BEGIN IMMEDIATE")
            unchanged = meta(db, "hash:" + key) == fingerprint
            if not unchanged:
                set_meta(db, "hash:" + key, fingerprint)
                set_meta(db, "changed:" + key, t)
            elif (
                src.schedule_tier == "A"
                and t - int(meta(db, "changed:" + key, t)) >= 259200
            ):
                reason = "开放数据连续三天未更新"
            matched = ingest(db, src, records, t, unchanged)
            if not meta(db, "first:" + str(src.id)):
                set_meta(db, "first:" + str(src.id), t)
            table = relay_quotes if src.schedule_tier == "B" else quotes
            times = db.scalars(
                select(table.c.ttl_expires_at).where(table.c.source_id == src.id)
            ).all()
            fresh = sum(x > t for x in times)
            if fresh * 2 < len(times):
                reason = "新鲜报价不足一半"
            deviations = []
            if key in ("litellm", "models_dev"):
                c = official_prices.c
                rates = {}
                for model, price in db.execute(
                    select(c.product_key, c.input_per_m).where(
                        c.channel == "api", c.input_per_m.is_not(None)
                    )
                ):
                    rates.setdefault(model, set()).add(price)
                deviations = [
                    {"model": k, "spread": float(max(v) - min(v))}
                    for k, v in rates.items()
                    if len(v) > 1
                ]
            quality = dict(
                freshness={"fresh": fresh, "total": len(times), "unchanged": unchanged},
                deviations=sorted(deviations, key=lambda x: -x["spread"])[:20],
            )
            db.execute(
                insert(collector_runs).values(
                    source_id=src.id,
                    started_at=start,
                    finished_at=t,
                    status="ok" if matched == len(records) else "partial",
                    fetched_count=len(records),
                    matched_count=matched,
                    quality=quality,
                )
            )
            db.execute(
                update(sources)
                .where(sources.c.id == src.id)
                .values(
                    health="healthy" if matched else "degraded",
                    consecutive_failures=0,
                    last_ok_at=t,
                    last_error=None,
                )
            )
            set_meta(db, "lease:" + key, 0)
    except Exception as exc:
        failures = src.consecutive_failures + 1
        summary = type(exc).__name__
        with engine.begin() as db:
            db.execute(
                update(sources)
                .where(sources.c.id == src.id)
                .values(
                    health="down" if failures >= 3 else "degraded",
                    consecutive_failures=failures,
                    last_error=summary,
                )
            )
            db.execute(
                insert(collector_runs).values(
                    source_id=src.id,
                    started_at=start,
                    finished_at=now(),
                    status="failed",
                    fetched_count=0,
                    matched_count=0,
                    error_summary=summary,
                )
            )
            set_meta(db, "lease:" + key, 0)
            if failures >= 3:
                set_meta(db, "probe:" + key, now() + 86400)
                reason = "连续采集失败，已降频"
    if reason:
        notify(key, reason)


def dispatch():
    if not settings.collector_enabled:
        return
    for key in endpoints():
        with engine.connect() as db:
            pending = meta(db, "pending:" + key) == "1"
            probe = (
                db.scalar(select(sources.c.health).where(sources.c.key == key))
                == "down"
                and int(meta(db, "probe:" + key, 0)) <= now()
            )
        if pending or probe:
            run(key, manual=not probe)
