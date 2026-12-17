import json
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from app.catalog.registry import CATEGORIES, PRODUCTS, sync
from app.collectors import adapters, jobs
from app.core.config import settings
from app.core.db import engine
from app.core.schema import (
    collector_runs,
    official_prices,
    price_history,
    quotes,
    sources,
    spu,
    spu_daily_stats,
)
from app.core.security import now
from app.notify.mail import MailSender


def fixture(name):
    return json.loads(Path("tests/fixtures", name + ".json").read_text())


@pytest.fixture
def enabled(client, monkeypatch):
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(
        settings, "aiprice_lowest_url", "https://aiprice.club/mock.json"
    )
    monkeypatch.setattr(settings, "new_api_base", "https://new.example.org")
    monkeypatch.setattr(
        settings, "sub2api_pricing_url", "https://sub.example.org/pricing"
    )
    monkeypatch.setattr(adapters.Adapter, "last", {})
    with engine.begin() as db:
        sync(db)
    return client


def collect(name, payload=None):
    def reply(request):
        if request.url.path == "/api/status":
            return httpx.Response(200, json={"data": {"price": 2}})
        return httpx.Response(200, json=payload or fixture(name))

    jobs.run(name, httpx.MockTransport(reply))
    with engine.connect() as db:
        run = db.execute(
            select(collector_runs).order_by(collector_runs.c.id.desc())
        ).first()
        assert run and run.status != "failed", run


def test_catalog(client, monkeypatch):
    monkeypatch.setattr("app.catalog.registry.CATEGORIES", list(reversed(CATEGORIES)))
    with engine.begin() as db:
        sync(db)
        sync(db)
        assert db.scalar(select(func.count()).select_from(spu)) == len(PRODUCTS)
        assert set(range(1, 21)) <= {p["id"] for p in PRODUCTS}
        assert not db.exec_driver_sql("pragma foreign_key_check").all()
    c = client
    for path in (
        "meta/sources",
        "meta/categories",
        "student-perks",
        "deals",
        "spu/1",
        "spu/1/history",
        "relay/sites",
        "relay/models/test",
        "favorites",
        "favorites/changes",
        "merchant-notes",
        "ledger",
        "ledger/expiring",
        "admin/unmatched",
        "admin/collector-runs",
        "search?q=Plus",
    ):
        r = c.get("/v1/" + path, headers=c.admin)
        assert r.status_code == 200, (path, r.text)
        assert "private" in r.headers["cache-control"]
        headers = {"If-None-Match": r.headers["etag"]}
        assert c.get("/v1/" + path, headers=headers).status_code == 401
        cached = c.get("/v1/" + path, headers={**c.admin, **headers})
        assert cached.status_code == 304 and not cached.content
    data = c.get("/v1/student-perks", headers=c.admin).json()
    assert data["version"] == c.get("/health").json()["manual_version"]
    assert len(data["perks"]) == 18 and all("stale" in p for p in data["perks"])
    assert (
        c.post("/v1/admin/collectors/aiprice/run", headers=c.admin).status_code == 409
    )


def test_pipeline(enabled):
    c = enabled
    collect("aiprice")

    def get(path):
        r = c.get("/v1/" + path, headers=c.admin)
        assert r.status_code == 200, (path, r.text)
        return r.json()

    rows = get("deals")["items"]
    assert (
        len(rows) == 1
        and rows[0]["lowest_cents"] == 12050
        and rows[0]["channel_count"] == 1
    )
    assert "CC BY" in rows[0]["attribution"]
    assert get("spu/1/history?days=7")["points"][0]["min_cents"] == 12050
    assert get("spu/17")["quotes"][0]["source_url"] is None
    assert get("spu/17")["deal"]["lowest_cents"] is None
    assert all(
        x["lowest_cents"] is None for x in get("deals?section=high_risk")["items"]
    )
    assert get("admin/unmatched")["items"][0]["raw_title"] == "未收录"
    assert get("admin/collector-runs")["items"][0]["matched_count"] == 3
    # Carpool titles are credential offers and must not appear under standard SPUs.
    assert get("spu/2")["quotes"] == []
    assert get("search?q=ChatGPT")["items"][0]["key"] == "1"
    collect("aiprice")
    with engine.connect() as db:
        assert db.scalar(select(func.count()).select_from(price_history)) == 1
    payload = fixture("aiprice")
    payload["data"][0]["lowest_cny"] = 10
    collect("aiprice", payload)
    assert not get("deals")["items"]
    with engine.connect() as db:
        row = db.execute(select(quotes).where(quotes.c.merchant_key == "one")).one()
        assert row.is_outlier and row.baseline_cents == 12050
        assert db.scalar(select(spu_daily_stats.c.lowest_cents)) == 12050
    payload["data"][0]["lowest_cny"] = 100
    collect("aiprice", payload)
    assert get("spu/1/history")["points"][0]["avg_cents"] == 10000
    assert (
        c.post("/v1/admin/collectors/aiprice/run", headers=c.admin).status_code == 200
    )
    assert (
        c.post("/v1/admin/collectors/aiprice/run", headers=c.admin).status_code == 409
    )


def test_models_and_relays(enabled):
    for key in ["litellm", "models_dev", "new_api", "sub2api"]:
        collect(key)
    c = enabled
    with engine.connect() as db:
        assert db.scalar(select(func.count()).select_from(official_prices)) == 2
        assert db.scalar(select(official_prices.c.price_cny_cents)) is None

    def get(path):
        r = c.get("/v1/relay/" + path, headers=c.admin)
        assert r.status_code == 200, r.text
        return r.json()

    assert not get("sites")["items"]
    rows = get("sites?view=lowest")["items"]
    assert (
        len(rows) == 2
        and rows[0]["effective_ratio"] == 2
        and not rows[1]["recharge_verified"]
    )
    assert get("sites/" + str(rows[0]["id"]))["rates"][0]["input_cny_per_m"] == 8
    assert len(get("models/gpt-4o")["sites"]) == 2
    assert not get("models/bait")["sites"]
    assert (
        c.post(
            "/v1/relay/calc",
            json={"recharge_price": 3, "group_ratio": 0, "model_key": "gpt-4o"},
            headers=c.admin,
        ).json()["rates"][0]["output_cny_per_m"]
        == 36
    )


def test_fuse(enabled, monkeypatch):
    sent = []
    monkeypatch.setattr(settings, "admin_email", "admin@example.com")
    monkeypatch.setattr(MailSender, "alert", lambda *args: sent.append(args))
    for _ in range(4):
        jobs.run("litellm", httpx.MockTransport(lambda req: httpx.Response(403)))
    with engine.connect() as db:
        row = db.execute(select(sources).where(sources.c.key == "litellm")).one()
        assert row.health == "down" and row.consecutive_failures == 3
    assert len(sent) == 1
    jobs.notify("litellm", "repeat")
    assert len(sent) == 1
    with engine.begin() as db:
        jobs.set_meta(db, "probe:litellm", 0)
    collect("litellm")
    with engine.connect() as db:
        assert (
            db.scalar(select(sources.c.health).where(sources.c.key == "litellm"))
            == "healthy"
        )


def test_retry():
    clock = [0]
    calls = []

    def reply(req):
        calls.append(clock[0])
        return httpx.Response(503 if len(calls) < 4 else 200, json={})

    def wait(dt):
        clock[0] += dt

    with httpx.Client(transport=httpx.MockTransport(reply)) as c:
        reader = adapters.Adapter(c, lambda: clock[0], wait)
        for _ in range(2):
            reader.read("https://mock.example.org/file")
    assert len(calls) == 5 and calls[3] >= 85 and calls[4] - calls[3] >= 2


def test_official_and_rejected_credentials(enabled):
    from app.core.schema import raw_offers
    from app.normalize.pipeline import ingest

    with engine.begin() as db:
        src = db.execute(select(sources).where(sources.c.key == "aiprice")).one()
        records = list(
            adapters.aiprice(
                [
                    {
                        "product_key": "chatgpt-plus",
                        "cheapest_region": "CN",
                        "lowest_cny": 123.45,
                    }
                ],
                True,
            )
        )
        records += list(
            adapters.aiprice(
                [
                    {
                        "product_key": "chatgpt-plus",
                        "title": "ChatGPT Plus 共享账号",
                        "lowest_cny": 1,
                        "in_stock_offers": 10,
                        "source_url": "https://example.org",
                    }
                ]
            )
        )
        assert ingest(db, src, records, now()) == 1
        assert db.scalar(select(official_prices.c.price_cny_cents)) == 12345
        assert db.scalar(select(raw_offers.c.normalize_status)) == "rejected"
        assert not db.scalar(select(func.count()).select_from(quotes))


def test_boundary_and_personalization(enabled):
    c = enabled
    collect("aiprice")
    payload = fixture("aiprice")
    payload["data"][0]["lowest_cny"] = 60.25
    collect("aiprice", payload)
    path = "/v1/spu/1"
    first = c.get(path, headers=c.admin)
    assert first.json()["deal"]["lowest_cents"] == 6025
    assert (
        c.post(
            "/v1/merchant-notes",
            headers=c.admin,
            json={"merchant_key": "one", "label": "blacklist", "note": None},
        ).status_code
        == 200
    )
    second = c.get(path, headers={**c.admin, "If-None-Match": first.headers["etag"]})
    assert second.json()["quotes"][0]["my_label"] == "blacklist"
    pages = c.get("/v1/meta/sources", headers=c.admin).json()
    assert any(r["health"] == "healthy" for r in pages)
    with engine.begin() as db:
        db.execute(quotes.update().values(ttl_expires_at=now()))
    assert not c.get("/v1/deals", headers=c.admin).json()["items"]
    assert not c.get(path, headers=c.admin).json()["quotes"][0]["fresh"]


def test_pagination_and_credential_guards(enabled):
    c = enabled
    for sid in (1, 2, 3):
        assert (
            c.post(
                "/v1/favorites",
                json={
                    "target_id": str(sid),
                    "target_type": "spu",
                    "target_price_cents": None,
                },
                headers=c.admin,
            ).status_code
            == 200
        )
    first = c.get("/v1/favorites?limit=2", headers=c.admin).json()
    assert len(first["items"]) == 2
    second = c.get(
        "/v1/favorites", params={"cursor": first["next_cursor"]}, headers=c.admin
    ).json()
    assert [r["target_id"] for r in second["items"]] == ["3"]
    assert (
        c.get("/v1/favorites?cursor=bad", headers=c.admin).json()["code"]
        == "invalid_cursor"
    )
    assert c.get("/v1/deals?limit=101", headers=c.admin).status_code == 400
    assert c.get("/v1/spu/9999", headers=c.admin).status_code == 404


def test_public_aiprice_snapshots(enabled, monkeypatch):
    from datetime import datetime

    from app.catalog.registry import endpoints
    from app.core.config import Settings

    for field in ("aiprice_lowest_url", "aiprice_official_url"):
        monkeypatch.setattr(settings, field, Settings.model_fields[field].default)
    urls = endpoints()["aiprice"]
    assert urls == [
        "https://raw.githubusercontent.com/AIprice-club/aiprice/main/data/"
        + name
        + ".json"
        for name in ["kawang-lowest", "official-price"]
    ]
    seen = []

    def request(req):
        seen.append(str(req.url))
        return httpx.Response(200, json=fixture(Path(req.url.path).stem))

    t = int(datetime.fromisoformat("2026-12-13T22:29:22+08:00").timestamp())
    monkeypatch.setattr(jobs, "now", lambda: t + 20)
    monkeypatch.setattr("app.catalog.routes.now", lambda: t + 20)
    jobs.run("aiprice", httpx.MockTransport(request))
    assert seen == urls
    with engine.connect() as db:
        row = db.execute(
            select(official_prices).where(official_prices.c.product_key == "gpt-plus")
        ).one()
        assert (
            row.price_cny_cents == 10400
            and row.checked_at == t
            and row.channel == "app_store"
        )
        assert "菲律宾" in row.region
        assert db.scalar(select(func.count()).select_from(quotes)) == 2
        assert db.scalar(select(func.count()).select_from(price_history)) == 1
    c = enabled
    data = c.get("/v1/spu/1", headers=c.admin).json()
    counts = c.get("/v1/admin/collector-runs", headers=c.admin).json()["items"][0][
        "freshness"
    ]["quote_counts"]
    assert counts == {
        "credential": 2,
        "unmatched": 1,
        "matched": 2,
        "below_anchor": 1,
        "rankable": 1,
    }
    assert [d["name"] for d in c.get("/v1/deals", headers=c.admin).json()["items"]] == [
        "Claude Pro"
    ]
    # The 11.50 aggregate is below 30% of the 104.00 App Store anchor.
    assert data["deal"]["lowest_cents"] is None
    assert data["quotes"][0]["total_cents"] == 1150
    assert "below_anchor" in data["quotes"][0]["risk_flags"]
    # Unknown delivery + price anomaly is orange, so even the historical
    # aggregate detail link must be suppressed.
    assert data["quotes"][0]["source_url"] is None
    with engine.connect() as db:
        suspicious = db.execute(select(quotes).filter_by(spu_id=1)).one()
        assert (suspicious.risk_level, suspicious.tier) == ("orange", "tier3")
        assert suspicious.price_anchor_source is None  # aiprice is T2, not T1
    assert data["quotes"][0]["verified_at"] == t
    assert "https://aiprice.club/" in data["deal"]["attribution"]
    assert data["history"]["points"] == []
    assert c.get("/v1/spu/2/history", headers=c.admin).json()["points"] == [
        {"date_label": "12-13", "min_cents": 13900, "avg_cents": 13900}
    ]
    assert [
        item["raw_title"]
        for item in c.get("/v1/admin/unmatched", headers=c.admin).json()["items"]
    ] == ["Cursor"]


def test_aiprice_aggregate_cannot_impersonate_official_plan(enabled):
    from app.catalog.registry import set_meta
    from app.collectors.catalogs import official_plans
    from app.normalize.pipeline import ingest
    from app.normalize.policy import anchors

    t = now()
    with engine.begin() as db:
        set_meta(db, "usd_cny_rate", "7.00")
        set_meta(db, "usd_cny_date", t)
        src = db.execute(
            select(sources).where(sources.c.key == "official_chatgpt_pro")
        ).one()
        plans = official_plans(src.key, "Monthly price (USD) Pro 500 $500 Highest")
        assert ingest(db, src, list(plans), t) == 1
    collect(
        "aiprice",
        [
            {
                "product": "ChatGPT Pro 500",
                "url": "https://aiprice.club/market/category/gpt-pro-500",
                "lowest_cny": 1134,
                "in_stock_offers": 1,
                "price_type": "official",
                "delivery": "direct",
            }
        ],
    )
    with engine.connect() as db:
        src = db.execute(select(sources).where(sources.c.key == "aiprice")).one()
        assert (src.trust_tier, src.price_type, src.health) == (
            "T2",
            "official",
            "healthy",
        )
        assert db.execute(anchors(now())).scalars().all() == [350000]
    [card] = enabled.get("/v1/deals", headers=enabled.admin).json()["items"]
    detail = enabled.get("/v1/spu/603", headers=enabled.admin).json()
    assert card == detail["deal"]
    assert card["quote_label"] == "游客参考" and card["reference_only"] is True
    assert card["daily_ratio"] is None and card["lowest_cents"] == 113400
    [quote] = detail["quotes"]
    assert quote["price_type"] == "guest_display" and quote["delivery"] == "unknown"
    assert quote["degraded"] is True and not quote["risk_flags"]


def test_quote_price_type_is_validated_and_can_only_downgrade(enabled):
    from app.normalize.pipeline import normalize

    row = {
        "title": "ChatGPT Plus 月卡",
        "product_key": "chatgpt-plus",
        "price_cents": 2000,
        "source_url": "https://vip.kkam.cn/",
        "price_type": "official",
    }
    with engine.begin() as db:
        src = db.execute(select(sources).where(sources.c.key == "kkam")).one()
        assert normalize(db, src, row, now()) == 1
        assert db.scalar(select(quotes.c.price_type)) == "guest_display"
        with pytest.raises(ValueError, match="Invalid quote price type"):
            normalize(db, src, dict(row, price_type="unknown"), now())
        assert normalize(db, src, dict(row, price_type="reference"), now()) == 1
        quote = db.execute(select(quotes)).one()
        assert quote.price_type == "reference" and quote.source_url is None


def test_aiprice_google_name_without_slug(enabled):
    # The registry display name is also the adapter fallback when no slug exists.
    payload = {
        "items": [
            {
                "product": "Google AI Pro",
                "lowest_cny": 88.9,
                "in_stock_offers": 2,
                # A public link with no slug still exercises name matching.
                "source_url": "https://example.invalid/",
            },
            {
                "product_key": "google-ai-pro",
                "product": "Google AI Pro 共享账号",
                "lowest_cny": 1,
                "in_stock_offers": 1,
            },
        ]
    }
    collect("aiprice", payload)
    deals = enabled.get("/v1/deals", headers=enabled.admin).json()["items"]
    assert [(d["name"], d["lowest_cents"]) for d in deals] == [("Google AI Pro", 8890)]
