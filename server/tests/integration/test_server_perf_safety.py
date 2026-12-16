from collections import Counter

from sqlalchemy import event, insert, select

from app import worker
from app.auth import routes
from app.core.db import engine, transaction
from app.core.schema import (
    favorites,
    price_history,
    quotes,
    relay_quotes,
    sources,
    spu,
    users,
)
from app.core.security import now

DAY = 86400


def test_catalog_sql_budgets(client):
    with transaction() as db:
        uid = db.scalar(select(users.c.id).where(users.c.role == "admin"))
        products = db.scalars(
            select(spu.c.id).where(spu.c.risk_level == "normal")
        ).all()
        assert len(products) >= 10
        # Measure a populated catalog, not only an empty /deals response.
        source_id = db.scalar(select(sources.c.id).where(sources.c.key == "steam"))
        t = now()
        db.execute(
            insert(quotes),
            [
                {
                    "spu_id": sid,
                    "source_id": source_id,
                    "merchant_key": "fixture",
                    "merchant_name": "fixture",
                    "spec_fingerprint": "fixture",
                    "delivery": "direct",
                    "price_cents": 1000 + sid,
                    "total_cents": 1000 + sid,
                    "stock_status": "in_stock",
                    "spec_match": "exact",
                    "risk_flags": [],
                    "source_url": f"https://example.invalid/{sid}",
                    "verified_at": t,
                    "collected_at": t,
                    "ttl_expires_at": t + DAY,
                    "updated_at": t,
                }
                for sid in products
            ],
        )
        db.execute(
            insert(favorites),
            [
                {
                    "user_id": uid,
                    "target_type": "spu",
                    "target_id": str(sid),
                    "created_at": 1,
                }
                for sid in products
            ],
        )
    statements = Counter()

    def count(conn, cursor, sql, parameters, context, executemany):
        if sql.lstrip().upper().startswith("SELECT"):
            statements["queries"] += 1

    def get(path, limit):
        statements.clear()
        result = client.get(path, headers=client.admin)
        assert result.status_code == 200
        assert 1 <= statements["queries"] <= limit, (path, statements)
        return result.json()

    event.listen(engine, "before_cursor_execute", count)
    try:
        cards = []
        cursor = None
        for start in range(0, len(products), 50):
            suffix = f"?cursor={cursor}" if cursor else ""
            page = get("/v1/deals" + suffix, 4)
            assert len(page["items"]) == min(50, len(products) - start)
            cards.extend(page["items"])
            cursor = page["next_cursor"]
            assert bool(cursor) == (start + 50 < len(products))
        assert [card["id"] for card in cards] == sorted(products)
        assert all(
            card["has_link_offer"]
            and card["lowest_cents"] == card["median_cents"] == 1000 + card["id"]
            and card["channel_count"] == 1
            for card in cards
        )
        assert get(f"/v1/spu/{cards[0]['id']}", 5)["deal"] == cards[0]
        # The catalog now spans multiple default pages. Keep the same SQL
        # budget on each page and verify that no favorite is lost or repeated.
        ids = []
        cursor = None
        for start in range(0, len(products), 50):
            suffix = f"?cursor={cursor}" if cursor else ""
            page = get("/v1/favorites/changes" + suffix, 4)
            assert len(page["items"]) == min(50, len(products) - start)
            ids.extend(item["id"] for item in page["items"])
            cursor = page["next_cursor"]
            assert bool(cursor) == (start + 50 < len(products))
        assert len(set(ids)) == len(products)
    finally:
        event.remove(engine, "before_cursor_execute", count)


def test_last_active_admin_cannot_delete(client):
    response = client.request(
        "DELETE", "/v1/me", headers=client.admin, json={"password": "password"}
    )
    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"
    assert client.get("/v1/me", headers=client.admin).status_code == 200

    with transaction() as db:
        routes.create_user(
            db, "second-admin@example.com", routes.hasher.hash("password"), role="admin"
        )
    result = client.request(
        "DELETE", "/v1/me", headers=client.admin, json={"password": "password"}
    )
    assert result.status_code == 200


def test_save_rejects_oversized_text(client):
    response = client.post(
        "/v1/favorites",
        headers=client.admin,
        json={"target_type": "spu", "target_id": "a" * 1025},
    )
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_request"


def test_cleanup_only_removes_expired_rows_past_retention(client, monkeypatch):
    instant = 2_000_000_000
    monkeypatch.setattr(worker, "now", lambda: instant)
    with transaction() as db:
        sid = db.scalar(select(spu.c.id).limit(1))
        source = db.scalar(select(sources.c.id).limit(1))
        for key, offset in [("old", 1), ("kept", 0)]:
            db.execute(
                insert(quotes).values(
                    spu_id=sid,
                    source_id=source,
                    merchant_key=key,
                    merchant_name=key,
                    delivery="direct",
                    spec_fingerprint=key,
                    price_cents=100,
                    total_cents=100,
                    stock_status="in_stock",
                    spec_match="exact",
                    risk_flags=[],
                    collected_at=instant - 60 * DAY,
                    verified_at=instant - 60 * DAY,
                    updated_at=instant - 60 * DAY,
                    ttl_expires_at=instant - 30 * DAY - offset,
                )
            )
            db.execute(
                insert(relay_quotes).values(
                    source_id=source,
                    site_name=key,
                    recharge_price=1,
                    recharge_verified=1,
                    group_name="test",
                    group_ratio=1,
                    model_key="test",
                    model_ratio=1,
                    completion_ratio=1,
                    effective_ratio=1,
                    collected_at=instant - 20 * DAY,
                    ttl_expires_at=instant - 7 * DAY - offset,
                )
            )
            db.execute(
                insert(price_history).values(
                    spu_id=sid,
                    source_id=source,
                    merchant_key=key,
                    total_cents=100,
                    stock_status="in_stock",
                    recorded_at=instant - 365 * DAY - offset,
                )
            )
    worker.cleanup()
    with engine.connect() as db:
        assert db.scalars(select(quotes.c.merchant_key)).all() == ["kept"]
        assert db.scalars(select(relay_quotes.c.site_name)).all() == ["kept"]
        assert db.scalars(select(price_history.c.merchant_key)).all() == ["kept"]
