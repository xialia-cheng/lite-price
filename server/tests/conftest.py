import os
import secrets
import tempfile
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient

from alembic import command

temp = tempfile.TemporaryDirectory()
os.environ.update(
    JWT_SECRET=secrets.token_hex(32),
    DATABASE_URL=f"sqlite:///{temp.name}/test.db",
    MAIL_PROVIDER="console",
    ENVIRONMENT="development",
)
from app.auth import routes
from app.core.db import engine
from app.core.security import buckets, hasher
from app.main import app


@pytest.fixture
def client(monkeypatch):
    engine.dispose()
    Path(temp.name, "test.db").unlink(missing_ok=True)
    command.upgrade(Config("alembic.ini"), "head")
    buckets.entries.clear()
    sent = []
    monkeypatch.setattr(
        routes.mail, "send", lambda email, code: sent.append((email, code))
    )
    with TestClient(app) as c:
        c.sent = sent
        with routes.transaction() as db:
            admin = routes.create_user(
                db, "admin@example.com", hasher.hash("password"), role="admin"
            )
            c.admin = {"Authorization": "Bearer " + routes.token(admin)}
        yield c
