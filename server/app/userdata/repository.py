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


def records(db, table, user_id):
    if table not in (favorites, ledger, merchant_notes):
        raise ValueError("unknown resource")
    return db.execute(
        select(table).where(table.c.user_id == user_id).order_by(table.c.id)
    ).all()


def save(db, table, user_id, body, t, replace=False):
    from sqlalchemy.dialects.sqlite import insert

    from app.core.schema import spu

    values = body.model_dump()
    for k, v in values.items():
        if isinstance(v, str) and len(v) > 1024:
            error("invalid_request")
        if (
            (k.endswith("_cents") or k in ("expires_at", "warranty_until", "spu_id"))
            and v is not None
            and not 0 <= v < 2**63
        ):
            error("invalid_request")
    if (
        table is ledger
        and body.spu_id is not None
        and not db.scalar(select(spu.c.id).where(spu.c.id == body.spu_id))
    ):
        error("not_found", 404)
    if replace:
        rid = values.pop("id")
        get(db, table, user_id, rid)
        db.execute(update(table).where(scoped(table, user_id, rid)).values(**values))
        return body
    if table is merchant_notes:
        values["updated_at"] = t
    else:
        values["created_at"] = t
    stmt = insert(table).values(**values, user_id=user_id)
    if table is not ledger:
        keys = (
            ["user_id", "merchant_key"]
            if table is merchant_notes
            else ["user_id", "target_type", "target_id"]
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=keys,
            set_={
                k: v for k, v in values.items() if k not in keys and k != "created_at"
            },
        )
    return db.execute(stmt.returning(*table.c)).one()


def remove(db, table, user_id, rid):
    if not db.execute(delete(table).where(scoped(table, user_id, rid))).rowcount:
        error("not_found", 404)
