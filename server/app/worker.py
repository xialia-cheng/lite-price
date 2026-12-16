import json
import logging

from apscheduler.events import EVENT_JOB_ERROR
from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert

from app.catalog.registry import endpoints, hourly_source, library, sync
from app.collectors.jobs import dispatch, notify, run
from app.core.config import settings
from app.core.db import transaction
from app.core.schema import (
    app_meta,
    audit_log,
    collector_runs,
    life_deals,
    login_attempts,
    price_history,
    quotes,
    raw_offers,
    relay_quotes,
    reset_codes,
    sources,
    spu,
)
from app.core.security import now
from app.normalize.pipeline import snapshot
from app.normalize.review_worker import review_pending

logger = logging.getLogger(__name__)


def cleanup():
    t = now()
    with transaction() as db:
        db.execute(delete(life_deals).where(life_deals.c.expires_at <= t))
        db.execute(delete(reset_codes).where(reset_codes.c.expires_at <= t))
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


def daily():
    with transaction() as db:
        for sid in db.scalars(select(spu.c.id)):
            snapshot(db, sid, now())
    if any(p["stale"] for p in library(now())["perks"]):
        notify("student-perks", "学生权益待复核")


def heartbeat():
    with transaction() as db:
        db.execute(
            insert(app_meta)
            .values(key="heartbeat", value=str(now()))
            .on_conflict_do_update(index_elements=["key"], set_={"value": str(now())})
        )
    logger.info('{"event":"heartbeat"}')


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
        scheduler.add_job(
            review_pending, "interval", minutes=1, max_instances=1, coalesce=True
        )
    if settings.collector_enabled:
        scheduler.add_job(dispatch, "interval", seconds=15, max_instances=1)
        for i, (key, urls) in enumerate(endpoints().items()):
            if urls and key not in retired:
                scheduler.add_job(
                    run,
                    "cron",
                    args=[key],
                    hour="*" if hourly_source(key) else (2 + (i * 10) // 60) % 24,
                    minute=(i * 10) % 60,
                    max_instances=1,
                    coalesce=True,
                )


def report_job_failure(event):
    logger.error(
        json.dumps(dict(event="worker_failed", error=type(event.exception).__name__))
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
