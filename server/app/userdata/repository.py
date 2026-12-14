from sqlalchemy import delete, select, update

from app.core.schema import favorites, ledger, merchant_notes, profiles
from app.core.security import error

owned = (profiles, favorites, ledger, merchant_notes)


def scoped(table, user_id, record_id=None):
    if table not in owned:
        raise ValueError("unsupported table")
    clause = table.c.user_id == user_id
    if table is not profiles:
        clause &= table.c.id == record_id
    return clause


def get(db, table, user_id, record_id=None):
    row = db.execute(select(table).where(scoped(table, user_id, record_id))).first()
    if not row:
        error("not_found", 404)
    return row


def replace_profile(db, user_id, values):
    db.execute(update(profiles).where(scoped(profiles, user_id)).values(**values))


def purge(db, user_id):
    for table in owned:
        db.execute(delete(table).where(table.c.user_id == user_id))
