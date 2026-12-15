from contextlib import contextmanager

from sqlalchemy import create_engine, event

from .config import settings

engine = create_engine(settings.database_url, connect_args={"check_same_thread": False})


@event.listens_for(engine, "connect")
def configure(connection, _):
    for pragma in (
        "busy_timeout=5000",
        "foreign_keys=ON",
        "synchronous=NORMAL",
        "temp_store=MEMORY",
    ):
        connection.execute("PRAGMA " + pragma).fetchall()


@event.listens_for(engine, "first_connect")
def initialize(connection, _):
    connection.execute("PRAGMA busy_timeout=5000")
    connection.execute("PRAGMA journal_mode=WAL").fetchall()


@contextmanager
def transaction(write=True):
    with engine.begin() as db:
        db.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
