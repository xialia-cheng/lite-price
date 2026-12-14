import logging

from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert

from app.catalog.registry import endpoints, library, sync
from app.collectors.jobs import dispatch, notify, run
from app.core.config import settings
from app.core.db import engine
from app.core.schema import (
    app_meta,
    audit_log,
    collector_runs,
    login_attempts,
    raw_offers,
    reset_codes,
    spu,
)
from app.core.security import now
from app.normalize.pipeline import snapshot


def cleanup():
    with engine.begin() as db:
        db.execute(delete(reset_codes).where(reset_codes.c.expires_at <= now()))
        for state, days in [("matched", 30), ("rejected", 30), ("unmatched", 90)]:
            db.execute(
                delete(raw_offers).where(
                    raw_offers.c.normalize_status == state,
                    raw_offers.c.fetched_at < now() - days * 86400,
                )
            )
        for table, col, days in [
            (login_attempts, "created_at", 90),
            (audit_log, "created_at", 180),
            (collector_runs, "started_at", 90),
        ]:
            db.execute(delete(table).where(table.c[col] < now() - 86400 * days))


def daily():
    with engine.begin() as db:
        for sid in db.scalars(select(spu.c.id)):
            snapshot(db, sid, now())
    if any(p["stale"] for p in library(now())["perks"]):
        notify("student-perks", "学生权益待复核")


def heartbeat():
    with engine.begin() as db:
        db.execute(
            insert(app_meta)
            .values(key="heartbeat", value=str(now()))
            .on_conflict_do_update(index_elements=["key"], set_={"value": str(now())})
        )
    logging.info('{"event":"heartbeat"}')


def register_jobs(scheduler):
    scheduler.add_job(cleanup, "cron", hour=3)
    scheduler.add_job(heartbeat, "interval", minutes=1)
    with engine.begin() as db:
        sync(db)
    scheduler.add_job(daily, "cron", hour=23, minute=55, max_instances=1)
    if settings.collector_enabled:
        scheduler.add_job(dispatch, "interval", seconds=15, max_instances=1)
        for i, (key, urls) in enumerate(endpoints().items()):
            if urls:
                scheduler.add_job(
                    run,
                    "cron",
                    args=[key],
                    hour="*"
                    if key in ("new_api", "sub2api")
                    else (2 + (i * 10) // 60) % 24,
                    minute=(i * 10) % 60,
                    max_instances=1,
                    coalesce=True,
                )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    scheduler = BlockingScheduler(timezone="Asia/Shanghai")
    register_jobs(scheduler)
    heartbeat()
    scheduler.start()
