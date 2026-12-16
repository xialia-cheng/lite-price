"""Public response shapes with synthetic prices; no upstream HTTP."""

from decimal import Decimal
from urllib.parse import urlsplit

import httpx
import pytest
from sqlalchemy import select

from app.catalog.registry import endpoints, meta, set_meta, sync
from app.collectors import adapters, catalogs, jobs
from app.core.config import settings
from app.core.db import engine
from app.core.schema import collector_runs, relay_quotes, sources
from app.core.security import now
from app.pricing.kernel import TTL_SECONDS


def snapshot():
    return {
        "schema_version": "ai-transit.v1",
        "billing": {
            "currency": "CNY",
            "credit_currency": "USD",
            "recharge_multiplier": 2,
            "recharge_multiplier_unit": "USD balance per 1 CNY",
        },
        "groups": [
            {
                "name": "standard",
                "rate_multiplier": 0.5,
                "models": [
                    {"billing_mode": "request", "price": {"request_price": 1}},
                    {"billing_mode": "token", "price": None},
                    {
                        "standard_model": "gpt-demo",
                        "billing_mode": "token",
                        "price": {
                            "input_usd_per_token": 0.000004,
                            "output_usd_per_token": 0.000012,
                            "cache_read_usd_per_token": 0.0000004,
                        },
                    },
                ],
            }
        ],
    }


def test_snapshot_per_token_and_rate_direction():
    body = snapshot()
    [(_, result)] = catalogs.transit_snapshot(body)
    assert result["input_cny_per_m"] == 1
    assert result["output_cny_per_m"] == 3
    assert result["cache_cny_per_m"] == Decimal("0.1")
    assert result["effective_ratio"] == Decimal("0.25")
    body["groups"][0]["models"][-1]["rate_multiplier"] = 3
    [(_, result)] = catalogs.transit_snapshot(body)
    assert result["input_cny_per_m"] == 6
    body["billing"]["recharge_multiplier_unit"] = "CNY per USD"
    with pytest.raises(ValueError):
        list(catalogs.transit_snapshot(body))


@pytest.fixture
def active(client, monkeypatch):
    monkeypatch.setattr(settings, "collector_enabled", True)
    # Exercise Adapter.read's clock and budget without real sleeps.
    time = [0.0]
    init = adapters.Adapter.__init__

    def delay(n):
        time[0] += n

    def simulated(self, client, **kw):
        init(self, client, lambda: time[0], delay, **kw)

    monkeypatch.setattr(adapters.Adapter, "__init__", simulated)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    t = now()
    monkeypatch.setattr(jobs, "now", lambda: t)
    with engine.begin() as db:
        sync(db)
    return client


def test_relay_list_override_dedup_and_bad_member_isolation(
    active, monkeypatch, caplog
):
    monkeypatch.setattr(settings, "new_api_base", "https://legacy.example")
    monkeypatch.setattr(settings, "sub2api_pricing_url", "https://sub.example/pricing")
    monkeypatch.setattr(
        settings,
        "new_api_bases",
        "legacy.example,abc.example,https://ABC.example/,https://user:secret@example.org,127.0.0.1",
    )
    monkeypatch.setattr(settings, "sub2api_bases", "")
    with engine.begin() as db:
        sync(db)
        current = endpoints()
        assert current["new_api"][1] == "https://legacy.example/api/pricing"
        assert current["sub2api"] == ["https://sub.example/pricing"]
        assert {k for k, v in current.items() if k.startswith("new_api_") and v} == {
            "new_api_abc_example"
        }
        assert not any(k.startswith("sub2api_") for k in current)
        for k in ("new_api_invalid_3", "new_api_invalid_4"):
            row = db.execute(select(sources).where(sources.c.key == k)).one()
            assert row.health == "degraded" and not row.enabled
    assert "secret" not in caplog.text


def test_default_relays_run_independently(active):
    urls = endpoints()
    keys = [
        k
        for k in urls
        if k.startswith(("new_api_", "sub2api_")) or k in ("zivv", "onehop")
    ]
    hosts = {urlsplit(urls[k][0]).hostname for k in keys}
    assert len(keys) == len({jobs.round_key(k) for k in keys}) == len(hosts)
    assert len(keys) == 52
    assert {"buzzai.cc", "xingyi888.com"} <= hosts
    assert {"sudocode.chat", "api.franklybuilds.com", "aliuapi.top"}.isdisjoint(hosts)
    assert all("?" not in u for k in keys for u in urls[k])
    t = jobs.now()

    def reply(req):
        assert req.method == "GET"
        assert "Cookie" not in req.headers and "Authorization" not in req.headers
        if req.url.path == "/api/public/transit/v1/snapshot":
            return httpx.Response(200, json=snapshot())
        if req.url.path == "/api/status":
            return httpx.Response(404)
        if req.url.path == "/api/pricing":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "model_name": "gpt-demo",
                            "model_ratio": 2,
                            "quota_type": 0,
                            "completion_ratio": 3,
                        },
                        {"model_name": "per-call", "model_ratio": 3, "quota_type": 1},
                    ],
                },
            )
        if req.url.path == "/public/models":
            assert dict(req.url.params) == {"locale": "zh-Hans", "limit": "100"}
            model = {
                "officialModelId": "gpt-demo",
                "available": True,
                "inputPricePer1m": "4.00",
                "outputPricePer1m": "12.00",
                "officialInputPricePer1m": "7.00",
            }
            return httpx.Response(
                200, json={"data": {"items": [model, dict(model, retired=True)]}}
            )
        assert req.url.path == "/api/models/hub"
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "gpt-demo",
                        "price_currency": "USD",
                        "fixed_price": 0,
                        "groups": [
                            {
                                "name": "base",
                                "multiplier": 2,
                                "input_rate": 4,
                                "output_rate": 12,
                            }
                        ],
                    }
                ]
            },
        )

    transport = httpx.MockTransport(reply)
    jobs.run("onehop", transport)
    with engine.begin() as db:
        assert db.execute(select(relay_quotes)).first() is None
        set_meta(db, "usd_cny_date", t - TTL_SECONDS["official"] + 600)
        set_meta(db, "usd_cny_rate", "7")
    for key in keys:
        jobs.run(key, transport)
    bad = "sub2api_mfttai_com"
    jobs.run(bad, httpx.MockTransport(lambda req: httpx.Response(403)))
    with engine.connect() as db:
        all_sources = {
            s.id: s for s in db.execute(select(sources).where(sources.c.key.in_(keys)))
        }
        assert len(all_sources) == len(keys)
        for source in all_sources.values():
            assert source.schedule_tier == "B" and source.trust_tier == "T2"
            assert source.health == ("degraded" if source.key == bad else "healthy")
            assert meta(db, jobs.round_key(source.key)) == str(t)
            assert meta(db, "lease:" + source.key) == "0"
        rows = db.execute(select(relay_quotes)).all()
        assert len(rows) == len(keys)
        for row in rows:
            src = all_sources[row.source_id]
            if src.key in ("zivv", "onehop"):
                assert not row.recharge_verified and row.input_cny_per_m == 28
                assert row.ttl_expires_at == t + 600
            elif src.type == "new_api":
                assert not row.recharge_verified and row.input_cny_per_m == Decimal(
                    "29.2"
                )
            else:
                assert src.type == "sub2api" and row.input_cny_per_m == 1
        result = db.execute(
            select(collector_runs).order_by(collector_runs.c.id.desc())
        ).first()
        assert result.status == "failed" and all_sources[result.source_id].key == bad
    # Exercise the normal client page size even when the registry exceeds it.
    params = {"view": "lowest"}
    listed = []
    while True:
        page = active.get("/v1/relay/sites", params=params, headers=active.admin).json()
        listed.extend(site["id"] for site in page["items"])
        assert len(listed) <= len(keys)
        if not page["next_cursor"]:
            break
        assert page["items"]
        params["cursor"] = page["next_cursor"]
    assert set(listed) == set(all_sources)


def test_retired_relay_keys_disabled_without_deleting_history(active, monkeypatch):
    retired = {
        "new_api_sudocode_chat",
        "new_api_api_franklybuilds_com",
        "sub2api_aliuapi_top",
    }
    with engine.begin() as db:
        query = select(sources).where(sources.c.key.in_(retired))
        with monkeypatch.context() as old:
            old.setattr(
                settings, "new_api_bases", "sudocode.chat,api.franklybuilds.com"
            )
            old.setattr(settings, "sub2api_bases", "aliuapi.top")
            sync(db)
            previous = {s.key: s.id for s in db.execute(query) if s.enabled}
            assert previous.keys() == retired
        sync(db)
        rows = db.execute(query).all()
        assert {s.key: s.id for s in rows} == previous
        assert all(not s.enabled and s.health == "disabled" for s in rows)


def test_retired_relay_with_fresh_history_is_not_recommended(active, monkeypatch):
    def visible():
        data = active.get(
            "/v1/relay/sites", params={"view": "lowest"}, headers=active.admin
        ).json()
        return {row["id"] for row in data["items"]}

    with monkeypatch.context() as old:
        old.setattr(settings, "sub2api_bases", "aliuapi.top")
        key = "sub2api_aliuapi_top"
        jobs.run(
            key, httpx.MockTransport(lambda req: httpx.Response(200, json=snapshot()))
        )
        with engine.connect() as db:
            source_id = db.scalar(select(sources.c.id).where(sources.c.key == key))
        assert source_id in visible()
    with engine.begin() as db:
        sync(db)
        assert db.scalar(
            select(relay_quotes.c.id).where(relay_quotes.c.source_id == source_id)
        )
    assert source_id not in visible()
