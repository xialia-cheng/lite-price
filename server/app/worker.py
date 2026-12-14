import logging

from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy import delete
from sqlalchemy.dialects.sqlite import insert

from app.core.db import engine
from app.core.schema import (
    app_meta,
    audit_log,
    collector_runs,
    login_attempts,
    reset_codes,
)
from app.core.security import now


def cleanup():
    with engine.begin() as db:
        db.execute(delete(reset_codes).where(reset_codes.c.expires_at <= now()))
        for table, col, days in [
            (login_attempts, "created_at", 90),
            (audit_log, "created_at", 180),
            (collector_runs, "started_at", 90),
        ]:
            db.execute(delete(table).where(table.c[col] < now() - 86400 * days))


def heartbeat():
    with engine.begin() as db:
        db.execute(
            insert(app_meta)
            .values(key="heartbeat", value=str(now()))
            .on_conflict_do_update(index_elements=["key"], set_={"value": str(now())})
        )
    logging.info('{"event":"heartbeat"}')


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    scheduler = BlockingScheduler(timezone="Asia/Shanghai")
    scheduler.add_job(cleanup, "cron", hour=3)
    scheduler.add_job(heartbeat, "interval", minutes=1)
    heartbeat()
    scheduler.start()
