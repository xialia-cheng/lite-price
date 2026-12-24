import json
import logging

from apscheduler.events import EVENT_JOB_ERROR
from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert

from app.catalog.registry import endpoints, hourly_source, library, meta, set_meta, sync
from app.collectors.jobs import dispatch, notify, run
from app.core.config import settings
from app.core.db import transaction
from app.core.schema import (
    ai_shadow_reviews,
    app_meta,
    audit_log,
    collector_runs,
    life_deals,
    login_attempts,
    price_history,
    quotes,
    raw_offers,
    register_codes,
    relay_quotes,
    reset_codes,
    sources,
    spu,
)
from app.core.security import now
from app.normalize.pipeline import digest, snapshot
from app.normalize.review_worker import review_pending
from app.normalize.shadow_worker import shadow_pending, stamp
from app.normalize.tier_history import cleanup_anomalies
from app.normalize.unmatched_report import persist_summary

logger = logging.getLogger(__name__)


def cleanup():
    t = now()
    with transaction() as db:
        db.execute(delete(life_deals).where(life_deals.c.expires_at <= t))
        for codes in (reset_codes, register_codes):
            db.execute(delete(codes).where(codes.c.expires_at <= t))
        db.execute(
            delete(ai_shadow_reviews).where(
                ai_shadow_reviews.c.created_at < stamp(t - 90 * 86400)
            )
        )
        for state, days in [("matched", 30), ("rejected", 30), ("unmatched", 90)]:
            db.execute(
                delete(raw_offers).where(
                    raw_offers.c.normalize_status == state,
                    raw_offers.c.fetched_at < t - days * 86400,
                )
            )
        for table, col, days in [
            (login_attempts, "created_at", 90),
            (audit_log, "created_at", 180),
            (collector_runs, "started_at", 90),
            (quotes, "ttl_expires_at", 30),
            (relay_quotes, "ttl_expires_at", 7),
            (price_history, "recorded_at", 365),
        ]:
            db.execute(delete(table).where(table.c[col] < t - 86400 * days))
        cleanup_anomalies(db)


def daily():
    with transaction() as db:
        for sid in db.scalars(select(spu.c.id)):
            snapshot(db, sid, now())
    try:
        persist_summary()
    except Exception:  # noqa: BLE001 - optional report must not stop other daily work.
        logger.warning("unmatched_report_failed")
    stale = sorted({p["key"] for p in library(now())["perks"] if p["stale"]})
    if stale:
        notify(
            "student-perks",
            f"学生权益待复核（{len(stale)} 项）",
            fingerprint=digest(stale),
            interval=7 * 86400,
        )
    else:
        # Reappearance after a healthy day is a change even with the same keys.
        with transaction() as db:
            if meta(db, "alert-set:student-perks"):
                set_meta(db, "alert-set:student-perks", "")


def heartbeat():
    with transaction() as db:
        db.execute(
            insert(app_meta)
            .values(key="heartbeat", value=str(now()))
            .on_conflict_do_update(index_elements=["key"], set_={"value": str(now())})
        )
    logger.info('{"event":"heartbeat"}')


def collection_slots(active_keys):
    """Spread each cadence over its whole period, without 144-source wraparound.

    Even seconds are reserved for daily jobs, odd seconds for hourly relays.
    This avoids exact cross-cadence collisions, including for >60 relays.
    """
    daily, hourly = [], []
    for key in active_keys:
        (hourly if hourly_source(key) else daily).append(key)
    for i, key in enumerate(daily):
        seconds = 2 * (i * (86400 // 2) // len(daily))
        hour, rem = divmod(seconds, 3600)
        yield key, (2 + hour) % 24, rem // 60, rem % 60
    for i, key in enumerate(hourly):
        seconds = 2 * (i * (3600 // 2) // len(hourly)) + 1
        yield key, "*", seconds // 60, seconds % 60


def register_jobs(scheduler):
    scheduler.add_job(cleanup, "cron", hour=3)
    scheduler.add_job(heartbeat, "interval", minutes=1)
    with transaction() as db:
        sync(db)
        retired = set(
            db.scalars(
                select(sources.c.key).where(sources.c.last_error == "probe_unavailable")
            )
        )
    scheduler.add_job(daily, "cron", hour=23, minute=55, max_instances=1)
    if settings.review_configured():
        # Explicit opt-in replaces, never supplements, the legacy writer.
        scheduler.add_job(
            shadow_pending if settings.ai_shadow_enabled else review_pending,
            "interval",
            minutes=1,
            max_instances=1,
            coalesce=True,
        )
    if settings.collector_enabled:
        scheduler.add_job(dispatch, "interval", seconds=15, max_instances=1)
        active = (k for k, urls in endpoints().items() if urls and k not in retired)
        for key, hour, minute, second in collection_slots(active):
            scheduler.add_job(
                run,
                "cron",
                args=[key],
                hour=hour,
                minute=minute,
                second=second,
                max_instances=1,
                coalesce=True,
            )


def report_job_failure(event):
    logger.error(
        json.dumps({"event": "worker_failed", "error": type(event.exception).__name__})
    )


if __name__ == "__main__":
    logging.basicConfig(level=settings.log_level, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    # APScheduler's default executor logs full exception traces, which can include
    # request URLs or DB parameters. Emit only the class from its error event.
    logging.getLogger("apscheduler.executors").setLevel(logging.CRITICAL)
    scheduler = BlockingScheduler(timezone="Asia/Shanghai")
    scheduler.add_listener(report_job_failure, EVENT_JOB_ERROR)
    register_jobs(scheduler)
    heartbeat()
    scheduler.start()
