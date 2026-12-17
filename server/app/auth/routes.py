import hmac
import secrets
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Query, Request
from sqlalchemy import delete, func, insert, select, update

from app.core.db import transaction
from app.core.schema import (
    audit_log,
    invite_codes,
    login_attempts,
    profiles,
    register_codes,
    reset_codes,
    users,
)
from app.core.security import buckets, decode, digest, error, hasher, now, token, verify
from app.notify.mail import MailSender
from app.userdata import repository

from . import models as m

router = APIRouter(prefix="/v1")
mail = MailSender()


def ip(request):
    return request.client.host if request.client else "unknown"


def audit(db, action, uid, addr, detail=None):
    db.execute(
        insert(audit_log).values(
            user_id=uid, ip=addr, action=action, created_at=now(), detail=detail
        )
    )


def count(db, table, *conditions):
    return db.scalar(select(func.count()).select_from(table).where(*conditions))


def guard(request, key, scope, limit=120, seconds=60, ip_limit: int | None = None):
    for kind, value, capacity in (
        ("ip", ip(request), ip_limit if ip_limit is not None else limit),
        ("account", key, limit),
    ):
        if not buckets.allow((scope, kind, value), capacity, seconds):
            error("rate_limited", 429, seconds)


def current(db, request, admin=False, *, check_rate=True):
    claims = decode(request.headers.get("authorization", ""))
    if check_rate:
        guard(request, claims["sub"], "query", limit=600, ip_limit=3000)
    user = db.execute(select(users).where(users.c.id == claims["sub"])).first()
    if (
        not user
        or user.status != "active"
        or user.token_version != claims["tv"]
        or user.role != claims["role"]
    ):
        error("unauthorized", 401)
    if admin and user.role != "admin":
        error("forbidden", 403)
    return user


def public(row, model=m.User):
    return model(**{k: getattr(row, k) for k in model.model_fields})


def create_user(db, email, password_hash, invite_id=None, role="user"):
    uid = str(uuid.uuid4())
    user = db.execute(
        insert(users)
        .values(
            id=uid,
            email=email,
            password_hash=password_hash,
            role=role,
            invite_code_id=invite_id,
            created_at=now(),
        )
        .returning(*users.c)
    ).one()
    db.execute(
        insert(profiles).values(
            user_id=uid, updated_at=now(), **m.Profile().model_dump()
        )
    )
    return user


def issue(db, admin, max_uses):
    code = secrets.token_urlsafe(24)
    expires = now() + 7 * 86400
    db.execute(
        insert(invite_codes).values(
            code_hash=digest("invite", code),
            max_uses=max_uses,
            expires_at=expires,
            created_by=admin,
            created_at=now(),
        )
    )
    return m.Issued(invite_code=code, expires_at=expires)


def available_invite(code, t):
    c = invite_codes.c
    return (
        c.code_hash == digest("invite", code),
        c.revoked == 0,
        c.expires_at > t,
        c.used_count < c.max_uses,
    )


def otp_request_allowed(scene, addr, key):
    return buckets.allow((scene + "-ip", addr), 60) and buckets.allow(
        (scene + "-email", key), 10
    )


def otp_retry_after(db, scene, key, addr, t):
    """Audit quotas survive code cleanup. Caller holds the write transaction."""
    a = audit_log.c
    sent = a.action == scene + "_sent"
    day = int(
        datetime.fromtimestamp(t, ZoneInfo("Asia/Shanghai"))
        .replace(hour=0, minute=0, second=0, microsecond=0)
        .timestamp()
    )
    daily, latest = db.execute(
        select(func.count().filter(a.created_at >= day), func.max(a.created_at)).where(
            sent, a.detail == key, a.created_at >= min(day, t - 60)
        )
    ).one()
    if latest is not None and latest > t - 60:
        return latest + 60 - t
    if daily >= 5:
        return day + 86400 - t
    hourly, first = db.execute(
        select(func.count(), func.min(a.created_at)).where(
            sent, a.ip == addr, a.created_at > t - 3600
        )
    ).one()
    return first + 3600 - t if hourly >= 10 else 0


def issue_otp(db, table, scene, email, addr, key, t, uid=None):
    code = f"{secrets.randbelow(1000000):06d}"
    db.execute(
        update(table).where(table.c.email == email, table.c.used == 0).values(used=1)
    )
    db.execute(
        insert(table).values(
            email=email,
            code_hash=digest(scene, email + ":" + code),
            expires_at=t + 600,
            created_at=t,
            ip=addr,
        )
    )
    audit(db, scene + "_sent", uid, addr, key)
    return code


@router.post("/auth/register-code", response_description="成功")
def register_code(
    body: m.RegisterCode, request: Request, tasks: BackgroundTasks
) -> m.Ok:
    email = body.email.lower()
    addr = ip(request)
    key = digest("email", email)
    if not otp_request_allowed("register", addr, key):
        error("rate_limited", 429, 60)
    with transaction() as db:
        t = now()
        if not db.scalar(
            select(invite_codes.c.id).where(*available_invite(body.invite_code, t))
        ):
            error("invalid_invite")
        if db.scalar(select(users.c.id).where(users.c.email == email)):
            error("email_taken", 409)
        if retry := otp_retry_after(db, "register", key, addr, t):
            error("rate_limited", 429, retry)
        code = issue_otp(db, register_codes, "register", email, addr, key, t)
    tasks.add_task(mail.send_register_code, email, code)
    return m.Ok()


def register_candidate(db, email):
    c = register_codes.c
    row = db.execute(
        select(register_codes)
        .where(c.email == email)
        .order_by(c.created_at.desc(), c.id.desc())
        .limit(1)
    ).first()
    if not row or row.used or row.attempts >= 5:
        error("invalid_register_code")
    if row.expires_at <= now():
        error("register_code_expired")
    return row


@router.post("/auth/register", response_description="成功")
def register(body: m.Register, request: Request) -> m.Session:
    email = body.email.lower()
    guard(request, digest("email", email), "register", 5, 3600, ip_limit=30)
    submitted = digest("register", email + ":" + body.verification_code)
    # Do expensive password hashing outside SQLite's write lock, only on a match.
    with transaction(False) as db:
        candidate = register_candidate(db, email)
    matches = hmac.compare_digest(candidate.code_hash, submitted)
    hashed = hasher.hash(body.password) if matches else None
    with transaction() as db:
        row = register_candidate(db, email)
        if row.id != candidate.id or not hmac.compare_digest(
            row.code_hash, candidate.code_hash
        ):
            error("invalid_register_code")
        target = update(register_codes).where(register_codes.c.id == row.id)
        if matches:
            # The OTP, invite and account all commit or roll back together.
            db.execute(target.values(used=1))
            if db.scalar(select(users.c.id).where(users.c.email == email)):
                error("email_taken", 409)
            iid = db.scalar(
                update(invite_codes)
                .where(*available_invite(body.invite_code, now()))
                .values(used_count=invite_codes.c.used_count + 1)
                .returning(invite_codes.c.id)
            )
            if not iid:
                error("invalid_invite")
            user = create_user(db, email, hashed, iid)
            audit(db, "register", user.id, ip(request))
            return m.Session(token=token(user), user=public(user))
        db.execute(
            target.values(attempts=row.attempts + 1, used=int(row.attempts >= 4))
        )
    # A failed attempt must commit even when the response is an error.
    error("invalid_register_code")


@router.post("/auth/login", response_description="成功")
def login(body: m.Login, request: Request) -> m.Session:
    email = body.email.lower()
    key = digest("email", email)
    addr = ip(request)
    guard(request, key, "login", 60)
    a = login_attempts.c
    with transaction(False) as db:
        if (
            count(
                db,
                login_attempts,
                a.ip == addr,
                a.success == 0,
                a.created_at > now() - 3600,
            )
            >= 20
        ):
            error("rate_limited", 429, 3600)
        stored = db.scalar(select(users.c.password_hash).where(users.c.email == email))
    valid = verify(stored, body.password)
    with transaction() as db:
        t = now()
        user = db.execute(select(users).where(users.c.email == email)).first()
        available = (
            user
            and user.status == "active"
            and user.locked_until <= t
            and user.password_hash == stored
        )
        success = bool(available and valid)
        db.execute(
            insert(login_attempts).values(
                email_hash=key, ip=addr, success=success, created_at=t
            )
        )
        if success:
            db.execute(
                update(users)
                .where(users.c.id == user.id)
                .values(failures=0, locked_until=0, last_login_at=t)
            )
            audit(db, "login", user.id, addr)
            return m.Session(token=token(user), user=public(user))
        if available:
            failures = user.failures + 1
            until = (
                t + min(86400, 900 * 2 ** min(7, failures - 5)) if failures >= 5 else 0
            )
            db.execute(
                update(users)
                .where(users.c.id == user.id)
                .values(failures=failures, locked_until=until)
            )
    # Failure counters must commit before raising.
    error("invalid_credentials", 401)


@router.post("/auth/reset-request", response_description="成功")
def reset_request(body: m.Email, request: Request, tasks: BackgroundTasks) -> m.Ok:
    email = body.email.lower()
    addr = ip(request)
    key = digest("email", email)
    if not otp_request_allowed("reset", addr, key):
        return m.Ok()
    with transaction() as db:
        t = now()
        uid = db.scalar(
            select(users.c.id).where(users.c.email == email, users.c.status == "active")
        )
        if not uid or otp_retry_after(db, "reset", key, addr, t):
            return m.Ok()
        code = issue_otp(db, reset_codes, "reset", email, addr, key, t, uid)
    tasks.add_task(mail.send, email, code)
    return m.Ok()


def rotate(db, uid, hashed):
    db.execute(
        update(reset_codes)
        .where(
            reset_codes.c.email
            == select(users.c.email).where(users.c.id == uid).scalar_subquery()
        )
        .values(used=1)
    )
    return db.execute(
        update(users)
        .where(users.c.id == uid)
        .values(
            password_hash=hashed,
            token_version=users.c.token_version + 1,
            failures=0,
            locked_until=0,
        )
        .returning(*users.c)
    ).one()


def reset_candidate(db, email):
    c = reset_codes.c
    row = db.execute(
        select(reset_codes).where(c.email == email).order_by(c.id.desc()).limit(1)
    ).first()
    uid = db.scalar(
        select(users.c.id).where(users.c.email == email, users.c.status == "active")
    )
    if not uid or not row or row.used or row.attempts >= 5:
        error("invalid_reset_code")
    if row.expires_at <= now():
        error("reset_code_expired")
    return uid, row


@router.post("/auth/reset-confirm", response_description="成功")
def reset_confirm(body: m.Confirm, request: Request) -> m.Ok:
    email = body.email.lower()
    guard(request, digest("email", email), "confirm")
    submitted = digest("reset", email + ":" + body.code)
    with transaction(False) as db:
        uid, candidate = reset_candidate(db, email)
    matches = hmac.compare_digest(candidate.code_hash, submitted)
    hashed = hasher.hash(body.new_password) if matches else None
    with transaction() as db:
        fresh_uid, row = reset_candidate(db, email)
        if (
            fresh_uid != uid
            or row.id != candidate.id
            or row.code_hash != candidate.code_hash
        ):
            error("invalid_reset_code")
        if matches:
            rotate(db, uid, hashed)
            audit(db, "reset", uid, ip(request))
            return m.Ok()
        db.execute(
            update(reset_codes)
            .where(reset_codes.c.id == row.id)
            .values(attempts=row.attempts + 1, used=int(row.attempts >= 4))
        )
    error("invalid_reset_code")


@router.get("/me", response_description="成功")
def me(request: Request) -> m.User:
    with transaction(False) as db:
        return public(current(db, request))


@router.post("/me/change-password", response_description="成功")
def change(body: m.Change, request: Request) -> m.Token:
    previous = verify_user(request, body.old_password)
    hashed = hasher.hash(body.new_password)
    with transaction() as db:
        user = verified_current(db, request, previous)
        updated = rotate(db, user.id, hashed)
        audit(db, "change_password", user.id, ip(request))
        return m.Token(token=token(updated))


def verify_user(request, password):
    with transaction(False) as db:
        user = current(db, request)
    if not verify(user.password_hash, password):
        error("invalid_credentials", 401)
    return user


def verified_current(db, request, previous):
    user = current(db, request, check_rate=False)
    if user.id != previous.id or user.password_hash != previous.password_hash:
        error("unauthorized", 401)
    return user


@router.delete("/me", response_description="成功")
def remove(body: m.Delete, request: Request) -> m.Ok:
    previous = verify_user(request, body.password)
    with transaction() as db:
        user = verified_current(db, request, previous)
        if (
            user.role == "admin"
            and count(db, users, users.c.role == "admin", users.c.status == "active")
            <= 1
        ):
            error("forbidden", 403)
        repository.purge(db, user.id)
        for codes in (reset_codes, register_codes):
            db.execute(delete(codes).where(codes.c.email == user.email))
        db.execute(
            update(users)
            .where(users.c.id == user.id)
            .values(
                email=user.id + "@deleted.example.com",
                password_hash="",
                status="deleted",
                token_version=user.token_version + 1,
            )
        )
        audit(db, "delete", user.id, ip(request))
        return m.Ok()


@router.get("/me/profile", response_description="成功")
def profile(request: Request) -> m.Profile:
    with transaction(False) as db:
        return public(repository.get(db, profiles, current(db, request).id), m.Profile)


@router.put("/me/profile", response_description="成功")
def put_profile(body: m.Profile, request: Request) -> m.Profile:
    with transaction() as db:
        repository.replace_profile(
            db, current(db, request).id, dict(updated_at=now(), **body.model_dump())
        )
        return body


@router.post("/admin/invite-codes", response_description="成功")
def invite(body: m.Invite, request: Request) -> m.Issued:
    with transaction() as db:
        admin = current(db, request, True)
        audit(db, "admin_invite", admin.id, ip(request))
        return issue(db, admin.id, body.max_uses)


@router.get("/admin/users", response_description="成功")
def listing(
    request: Request, cursor: str = "", limit: int = Query(50, ge=1, le=100)
) -> m.Users:
    with transaction(False) as db:
        current(db, request, True)
        rows = db.execute(
            select(*(users.c[k] for k in m.AdminUser.model_fields))
            .where(users.c.id > cursor)
            .order_by(users.c.id)
            .limit(limit + 1)
        ).all()
        return m.Users(
            items=[public(r, m.AdminUser) for r in rows[:limit]],
            next_cursor=rows[limit - 1].id if len(rows) > limit else None,
        )


@router.post("/admin/users/{id}/disable", response_description="成功")
def disable(id: str, request: Request) -> m.Ok:
    with transaction() as db:
        admin = current(db, request, True)
        if not db.execute(
            update(users)
            .where(users.c.id == id, users.c.status == "active", users.c.role == "user")
            .values(status="disabled", token_version=users.c.token_version + 1)
        ).rowcount:
            error("not_found", 404)
        audit(db, "admin_disable", admin.id, ip(request), id)
        return m.Ok()
