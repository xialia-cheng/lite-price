from sqlalchemy import create_engine, event

from .config import settings

engine = create_engine(settings.database_url, connect_args={"check_same_thread": False})


@event.listens_for(engine, "connect")
def configure(connection, _):
    for pragma in ("busy_timeout=5000", "foreign_keys=ON", "journal_mode=WAL"):
        connection.execute("PRAGMA " + pragma).fetchall()
