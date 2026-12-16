from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import HTTPException
from sqlalchemy import func, insert, select, update

from app.auth import routes
from app.catalog.registry import endpoints
from app.core.schema import (
    favorites,
    invite_codes,
    ledger,
    merchant_notes,
    profiles,
    reset_codes,
    users,
)
from app.userdata.repository import get
from app.worker import cleanup, heartbeat

email = "first@example.com"
password = "password"
auth = "/v1/auth/"
me = "/v1/me"
admin = "/v1/admin/"


def invite(c):
    r = c.post(admin + "invite-codes", headers=c.admin, json={})
    assert r.status_code == 200, r.text
    return r.json()["invite_code"]


def register(c, name=email, code=None):
    return c.post(
        auth + "register",
        json={"email": name, "password": password, "invite_code": code or invite(c)},
    )


def signup(c, name=email):
    r = register(c, name)
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def login(c, pw=password, name=email):
    return c.post(auth + "login", json={"email": name, "password": pw})


def request(c, name=email):
    assert c.post(auth + "reset-request", json={"email": name}).json() == {"ok": True}


def confirm(c, code, name=email):
    return c.post(
        auth + "reset-confirm",
        json={"email": name, "code": code, "new_password": "newpassword"},
    )


def test_health_and_errors(client):
    c = client
    assert c.get("/health").json()["sources"] == {
        "healthy": 0,
        "degraded": 0,
        "down": 0,
        "disabled": len(endpoints()),
    }
    assert c.get("/docs").json()["code"] == "not_found"
    assert c.get(me).status_code == 401
    assert c.post(auth + "register", json={}).json()["code"] == "invalid_request"
    with routes.transaction(False) as db:
        for k, v in [
            ("journal_mode", "wal"),
            ("foreign_keys", 1),
            ("busy_timeout", 5000),
        ]:
            assert db.exec_driver_sql("pragma " + k).scalar() == v
        assert db.exec_driver_sql("select count(*) from unmatched_pool").scalar() == 0
    heartbeat()
    cleanup()


def test_invites(client):
    c = client
    assert register(c, code="bad").json()["code"] == "invalid_invite"
    code = invite(c)
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(lambda n: register(c, n, code), [email, "second@example.com"])
        )
    assert sorted(r.status_code for r in results) == [200, 400]
    assert (
        next(r for r in results if r.status_code == 400).json()["code"]
        == "invalid_invite"
    )
    with routes.transaction() as db:
        assert db.scalar(select(invite_codes.c.used_count)) == 1
        db.execute(update(invite_codes).values(expires_at=0))
    assert register(c, code=code).status_code == 400


def test_change_disable(client):
    c = client
    h = signup(c, email.upper())
    assert c.get(me, headers=h).json()["email"] == email
    assert c.get(admin + "users", headers=h).status_code == 403
    data = c.get(admin + "users", headers=c.admin).json()["items"]
    assert all(
        set(row) == {"id", "email", "created_at", "last_login_at", "role", "status"}
        for row in data
    )
    uid = c.get(me, headers=h).json()["id"]
    r = c.post(
        me + "/change-password",
        headers=h,
        json={"old_password": password, "new_password": "changed1"},
    )
    fresh = {"Authorization": "Bearer " + r.json()["token"]}
    assert c.get(me, headers=h).status_code == 401
    assert c.get(me, headers=fresh).status_code == 200
    assert (
        c.post(admin + "users/" + uid + "/disable", headers=c.admin).status_code == 200
    )
    assert c.get(me, headers=fresh).status_code == 401
    assert login(c, "changed1").status_code == 401


def test_lock(client, monkeypatch):
    c = client
    signup(c)
    t = routes.now()
    monkeypatch.setattr(routes, "now", lambda: t)
    for _ in range(5):
        assert login(c, "bad").json()["code"] == "invalid_credentials"
    assert login(c).status_code == 401
    for delay in (900, 1800, 3600, 7200, 14400, 28800, 57600, 86400, 86400):
        with routes.transaction(False) as db:
            assert (
                db.scalar(select(users.c.locked_until).where(users.c.email == email))
                == t + delay
            )
        t += delay
        assert login(c, "bad").status_code == 401
    t += 86400
    assert login(c).status_code == 200


def test_reset(client, monkeypatch):
    c = client
    h = signup(c)
    request(c, "unknown@example.com")
    assert not c.sent
    assert (
        confirm(c, "123456", "unknown@example.com").json()["code"]
        == "invalid_reset_code"
    )
    t = routes.now()
    monkeypatch.setattr(routes, "now", lambda: t)
    request(c)
    request(c)
    assert len(c.sent) == 1
    code = c.sent[-1][1]
    assert len(code) == 6 and code.isdigit()
    for _ in range(5):
        assert confirm(c, "wrong").json()["code"] == "invalid_reset_code"
    assert confirm(c, code).json()["code"] == "invalid_reset_code"
    t += 60
    request(c)
    t += 600
    assert confirm(c, c.sent[-1][1]).json()["code"] == "reset_code_expired"
    assert c.get(me, headers=h).status_code == 200
    request(c)
    code = c.sent[-1][1]
    assert confirm(c, code).json() == {"ok": True}
    assert confirm(c, code).json()["code"] == "invalid_reset_code"
    assert c.get(me, headers=h).status_code == 401
    assert login(c, "newpassword").status_code == 200


def test_limits(client, monkeypatch):
    c = client
    names = [email, "other@example.com", "admin@example.com"]
    for name in names[:2]:
        signup(c, name)
    t = 1800000000
    monkeypatch.setattr(routes, "now", lambda: t)
    for name in names[:2]:
        for _ in range(6):
            request(c, name)
            t += 60
        assert sum(e == name for e, _ in c.sent) == 5
    request(c, names[-1])
    assert len(c.sent) == 10
    t += 3600
    request(c, names[-1])
    assert len(c.sent) == 11


def test_private_data(client):
    c = client
    h = signup(c)
    other = signup(c, "next@example.com")
    uid = c.get(me, headers=h).json()["id"]
    oid = c.get(me, headers=other).json()["id"]
    assert (
        c.put(me + "/profile", headers=h, json={"region": "上海"}).json()["region"]
        == "上海"
    )
    assert c.get(me + "/profile", headers=other).json()["region"] == ""
    with routes.transaction() as db:
        for table, values in [
            (
                ledger,
                {
                    "title": "a",
                    "merchant": "b",
                    "paid_cents": 1,
                    "status": "active",
                    "created_at": 0,
                },
            ),
            (favorites, {"target_type": "spu", "target_id": "1", "created_at": 0}),
            (merchant_notes, {"merchant_key": "a", "label": "backup", "updated_at": 0}),
        ]:
            db.execute(insert(table).values(user_id=uid, **values))
            with pytest.raises(HTTPException) as exc:
                get(db, table, oid, 1)
            assert exc.value.status_code == 404
    request(c)
    assert (
        c.request("DELETE", me, headers=h, json={"password": "bad"}).status_code == 401
    )
    assert (
        c.request("DELETE", me, headers=h, json={"password": password}).status_code
        == 200
    )
    assert c.get(me, headers=h).status_code == 401
    with routes.transaction(False) as db:
        for table in (ledger, profiles, favorites, merchant_notes):
            assert not db.scalar(
                select(func.count()).select_from(table).where(table.c.user_id == uid)
            )
        assert not db.scalar(select(func.count()).select_from(reset_codes))
        assert db.scalar(select(users.c.status).where(users.c.id == uid)) == "deleted"


def test_ip_limits_and_audit(client, caplog):
    import logging

    from app.core.schema import login_attempts
    from app.core.security import digest

    c = client
    caplog.set_level(logging.INFO)
    for _ in range(5):
        assert register(c, code="bad").status_code == 400
    limited = register(c, code="bad")
    assert limited.status_code == 429 and limited.headers["retry-after"] == "3600"
    with routes.transaction() as db:
        db.execute(
            insert(login_attempts),
            [
                {
                    "ip": "testclient",
                    "email_hash": digest("email", email),
                    "success": 0,
                    "created_at": routes.now(),
                }
                for _ in range(20)
            ],
        )
    assert login(c).status_code == 429
    assert email not in caplog.text and password not in caplog.text


def test_invite_rollback_expiry_and_revocation(client):
    c = client
    signup(c)
    fresh = invite(c)
    assert register(c, code=fresh).status_code == 409
    assert register(c, "other@example.com", fresh).status_code == 200
    expired = invite(c)
    with routes.transaction() as db:
        db.execute(update(invite_codes).values(expires_at=0))
    assert register(c, code=expired).json()["code"] == "invalid_invite"
    revoked = invite(c)
    with routes.transaction() as db:
        db.execute(update(invite_codes).values(revoked=1))
    assert register(c, code=revoked).json()["code"] == "invalid_invite"


def test_jwt_and_worker(client):
    import jwt

    c = client
    h = signup(c)
    claims = jwt.decode(
        h["Authorization"].split()[1], options={"verify_signature": False}
    )
    assert (
        claims["exp"] - claims["iat"] == 30 * 86400
        and claims["role"] == "user"
        and claims["tv"] == 0
    )
    assert (
        c.get(me, headers={"Authorization": h["Authorization"] + "broken"}).status_code
        == 401
    )
    request(c)
    with routes.transaction() as db:
        row = db.execute(select(reset_codes)).one()
        assert row.code_hash != c.sent[0][1]
        db.execute(update(reset_codes).values(expires_at=0))
    cleanup()
    request(c)
    assert len(c.sent) == 1
    with routes.transaction(False) as db:
        assert db.scalar(select(func.count()).select_from(reset_codes)) == 0


def test_private_api_and_etags(client):
    c = client
    a = signup(c)
    b = signup(c, "other@example.com")
    assert c.get("/v1/admin/unmatched", headers=a).status_code == 403
    assert c.post("/v1/admin/collectors/litellm/run", headers=b).status_code == 403
    payloads = {
        "ledger": {
            "title": "会员",
            "merchant": "one",
            "spu_id": 1,
            "paid_cents": 2000,
            "list_price_cents": None,
            "warranty_until": None,
            "expires_at": routes.now() + 3600,
            "order_no": None,
            "note": None,
            "status": "active",
        },
        "favorites": {
            "target_type": "spu",
            "target_id": "1",
            "target_price_cents": None,
        },
        "merchant-notes": {
            "merchant_key": "one",
            "label": "trusted",
            "note": "private",
        },
    }
    for name, body in payloads.items():
        url = "/v1/" + name
        r = c.post(url, json=body, headers=a)
        assert r.status_code == 200, r.text
        rid = r.json()["id"]
        listing = c.get(url, headers=a)
        assert listing.json()["items"] == [r.json()]
        assert (
            c.get(url, headers={**b, "If-None-Match": listing.headers["etag"]}).json()[
                "items"
            ]
            == []
        )
        if name == "ledger":
            assert c.get(url + "/expiring", headers=a).json()["items"] == [r.json()]
            assert c.put(url, headers=b, json=r.json()).status_code == 404
            assert (
                c.put(url, headers=a, json={**r.json(), "paid_cents": 3000}).json()[
                    "paid_cents"
                ]
                == 3000
            )
        assert c.delete(url, params={"id": rid}, headers=b).status_code == 404
        assert c.delete(url, params={"id": rid}, headers=a).status_code == 200
        assert not c.get(url, headers=a).json()["items"]
