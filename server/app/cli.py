import getpass
import os

from sqlalchemy import select

from app.auth.models import Login
from app.auth.routes import audit, create_user, issue, transaction
from app.core.config import settings
from app.core.schema import users
from app.core.security import hasher


def bootstrap():
    email = Login(email=settings.admin_email, password="").email.lower()
    password = os.getenv("ADMIN_PASSWORD") or getpass.getpass("Admin password: ")
    if not 8 <= len(password) <= 256:
        raise SystemExit("Require 8-256 characters")
    with transaction() as db:
        if db.scalar(
            select(users.c.id).where(
                users.c.role == "admin", users.c.status == "active"
            )
        ):
            raise SystemExit("Administrator exists")
        admin = create_user(db, email, hasher.hash(password), role="admin")
        audit(db, "admin_bootstrap", admin.id, "local")
        invite = issue(db, admin.id, 1)
    print(invite.invite_code)


if __name__ == "__main__":
    bootstrap()
