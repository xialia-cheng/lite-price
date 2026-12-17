"""No network: exercise startup, calendar budgets, normalization and currency policy."""

import json
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
from itertools import pairwise
from pathlib import Path

import httpx
import pytest
from apscheduler.schedulers.blocking import BlockingScheduler
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select

from app import worker
from app.catalog import query
from app.catalog.registry import endpoints, meta, set_meta, sync
from app.collectors import adapters, catalogs, jobs
from app.core.config import Settings, settings
from app.core.db import engine
from app.core.schema import collector_runs, official_prices, quotes, raw_offers, sources
from app.main import app

FIXTURES = Path("tests/fixtures/batch3")
TODAY = int(datetime(2026, 12, 14, tzinfo=UTC).timestamp())


def test_obsolete_urls_degrade_individually_on_api_and_worker_start(
    client, monkeypatch, caplog
):
    bad = {
        "cccsup": "https://vip.cccsup.com/",
        "dayu": "https://vip.dayu22.cn/front/diy/goods/index",
        "tokenprice": "https://tokenprice.cc/",
        "otter": "https://[invalid",
        "new_api": "https://invalid:99999",
        "aiapiprice": "https://example.org/?key=private-value",
        "sub2api": "https://user:private-value@example.org",
    }
    monkeypatch.setattr(settings, "collector_enabled", True)
    # Exercise URL quarantine with signed sources explicitly enabled.
    for key in ("cccsup", "dayu"):
        monkeypatch.setattr(settings, key + "_sign_key", SecretStr("offline"))
    with engine.begin() as db:
        sid = db.scalar(select(sources.c.id).where(sources.c.key == "cccsup"))
        db.execute(
            raw_offers.insert().values(
                source_id=sid,
                raw_title="历史记录",
                raw_payload={},
                payload_hash="example",
                fetched_at=TODAY,
                normalize_status="unmatched",
            )
        )
        set_meta(db, "pending:cccsup", 1)
    for key, url in bad.items():
        field = {"new_api": "new_api_base", "sub2api": "sub2api_pricing_url"}.get(
            key, key + "_url"
        )
        monkeypatch.setenv(field.upper(), url)
        monkeypatch.setattr(settings, field, getattr(Settings(), field))
    with TestClient(app) as restarted:
        health = restarted.get("/health")
        assert health.status_code == 200 and health.json()["db"]
        panel = restarted.get("/v1/meta/sources", headers=client.admin).json()
        assert "private-value" not in json.dumps(panel)
        assert {r["key"] for r in panel if r["health"] == "degraded"} >= set(bad)
    scheduler = BlockingScheduler(timezone="Asia/Shanghai")
    worker.register_jobs(scheduler)
    active = {job.args[0] for job in scheduler.get_jobs() if job.func == jobs.run}
    assert not active.intersection(bad) and "openrouter" in active
    assert "private-value" not in caplog.text and "invalid_source_url" in caplog.text
    for key in bad:
        assert endpoints()[key] == []
        jobs.run(key, httpx.MockTransport(lambda _: pytest.fail("invalid URL fetched")))
    with engine.begin() as db:
        rows = db.execute(select(sources).where(sources.c.key.in_(bad))).all()
        assert len(rows) == len(bad)
        assert all(
            not r.enabled
            and r.health == "degraded"
            and r.last_error == "invalid_source_url"
            for r in rows
        )
        assert meta(db, "pending:cccsup") == "0"
        assert db.scalar(select(raw_offers.c.source_id)) == sid
        assert not db.exec_driver_sql("PRAGMA foreign_key_check").all()
        monkeypatch.setattr(
            settings, "cccsup_url", Settings.model_fields["cccsup_url"].default
        )
        sync(db)
        restored = db.execute(select(sources).where(sources.c.id == sid)).one()
        assert restored.enabled and restored.last_error is None
        monkeypatch.setattr(settings, "cccsup_url", "")
        sync(db)
        assert (
            db.scalar(select(sources.c.health).where(sources.c.id == sid)) == "disabled"
        )


@pytest.fixture
def active(client, monkeypatch):
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(settings, "collector_params", {})
    monkeypatch.setattr(adapters.Adapter, "last", {})
    monkeypatch.setattr(jobs, "now", lambda: TODAY)
    monkeypatch.setattr("app.catalog.routes.now", lambda: TODAY)
    for key in ("porkbun", "tokenprice", "frankfurter", "openrouter"):
        name = key + "_url"
        monkeypatch.setattr(settings, name, Settings.model_fields[name].default)
    with engine.begin() as db:
        sync(db)
    return client


def run(key):
    calls = []
    filename = "tokenprice_gpt.md" if key == "tokenprice" else key + ".json"

    def send(req):
        calls.append(req)
        return httpx.Response(200, content=(FIXTURES / filename).read_bytes())

    jobs.run(key, httpx.MockTransport(send))
    assert len(calls) == 1
    if key in ("tokenprice", "porkbun"):
        assert str(calls[0].url) == Settings.model_fields[key + "_url"].default
        assert calls[0].method == "GET"
        assert {"authorization", "cookie", "sign"}.isdisjoint(calls[0].headers)
        jobs.run(
            key, httpx.MockTransport(lambda _: pytest.fail("repeated daily request"))
        )
    with engine.connect() as db:
        return db.execute(
            select(collector_runs)
            .join(sources)
            .where(sources.c.key == key)
            .order_by(collector_runs.c.id.desc())
        ).first()


def test_porkbun_no_premium_or_coupon_or_transfer_and_fx_gate(active, monkeypatch):
    first = run("porkbun")
    assert (first.status, first.fetched_count, first.matched_count) == ("partial", 6, 0)
    with engine.connect() as db:
        assert db.execute(select(quotes)).first() is None
    run("frankfurter")
    monkeypatch.setattr(jobs, "now", lambda: TODAY + 86400)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    assert run("porkbun").matched_count == 6
    with engine.connect() as db:
        rows = {q.spu_id: q for q in db.execute(select(quotes))}
        ai_ids = {p["id"] for p in catalogs.PRODUCTS if p["spec"].get("tld") == "ai"}
        assert len(ai_ids) == 2
        assert set(rows) == {51, 52, 57, 58, *ai_ids}
        assert all(rows[sid].total_cents == 58924 for sid in ai_ids)
        assert rows[51].total_cents == 8415
        assert (
            rows[57].delivery == "domain_registration" and rows[57].total_cents == 1454
        )
        assert rows[58].delivery == "domain_renewal" and rows[58].total_cents == 10125
        assert rows[57].source_url == "https://porkbun.com/tld/xyz"
        assert all(r.trust_tier == "T1" and not r.is_outlier for r in rows.values())


def test_tokenprice_t4_cny_and_unchanged_do_not_refresh_old_publication(
    active, monkeypatch
):
    run("openrouter")
    result = run("tokenprice")
    assert result.matched_count == 1
    assert result.quality["deviations"] == []  # no FX yet
    assert result.quality["freshness"]["cny_per_m"]["gpt-4o"]["中转最低输入"] == "¥0.1"
    run("frankfurter")
    monkeypatch.setattr(jobs, "now", lambda: TODAY + 86400)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    result = run("tokenprice")
    assert result.quality["freshness"]["unchanged"]
    assert result.quality["deviations"] == [{"model": "gpt-4o", "spread": 0.5}]
    with engine.connect() as db:
        row = db.execute(
            select(official_prices).join(sources).where(sources.c.key == "tokenprice")
        ).one()
        assert row.currency == "CNY" and row.input_per_m == Decimal("14.25")
        assert row.checked_at == TODAY - 1800
        assert query.official(db, "gpt-4o", TODAY + 86400) == 1781
        assert db.execute(select(quotes)).first() is None
    monkeypatch.setattr(jobs, "now", lambda: TODAY + 7 * 86400)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    assert run("tokenprice").status == "failed"


def test_tokenprice_rejects_old_usd_feed_and_wrong_table():
    sample = (FIXTURES / "tokenprice_gpt.md").read_text()
    for text in (
        (FIXTURES / "tokenprice.json").read_text(),
        sample.replace("人民币", "美元"),
        sample.replace("官方输入", "其他"),
        sample.replace("¥14.25", "$14.25"),
    ):
        with pytest.raises(ValueError):
            list(catalogs.tokenprice(text))


def test_sized_compute_only_and_steam_cn_batch():
    row = {
        "gpu_name": "H100 SXM",
        "vram_gb": 80,
        "pricing": "on_demand",
        "price_per_hour": 1.123,
        "currency": "USD",
        "gpu_count": 1,
        "in_stock": True,
    }
    invalid = [
        {"vram_gb": 94},
        {"vram_gb": None},
        {"gpu_count": 8},
        {"fresh": False},
        {"gpu_name": "H100 80GB", "vram_gb": 40},
        {"pricing": "reserved"},
    ]
    payload = json.dumps({"offers": [row, *[row | bad for bad in invalid]]})
    [(_, offer)] = catalogs.compute(payload, "https://example.org/prices")
    assert (offer["product_key"], offer["price_minor"]) == (
        "h100-80gb-hour",
        Decimal("112.30"),
    )
    data = {
        "success": True,
        "data": {"price_overview": {"currency": "CNY", "final": 4800}},
    }
    games = {
        "413150": data,
        "105600": {"success": True, "data": []},
        "620": {
            "success": True,
            "data": {"price_overview": {"currency": "USD", "final": 1}},
        },
    }
    [(_, game)] = catalogs.steam(games, "https://store.steampowered.com/api/appdetails")
    assert game["product_key"] == "steam-413150" and game["price_minor"] == 4800


def test_expanded_deals_fit_every_retry_in_budget(monkeypatch):
    assert {"steam", "cheapshark", "tokenprice", "porkbun"} <= jobs.DAILY_SOURCES
    assert len(catalogs.GAMES) >= 52
    started = []
    delays = []
    original = adapters.Adapter
    monkeypatch.setattr(original, "last", {})
    monkeypatch.setattr(
        adapters,
        "Adapter",
        lambda client, **kwargs: original(
            client, clock=lambda: sum(delays), sleep=delays.append, **kwargs
        ),
    )

    def send(req):
        started.append(sum(delays))
        if len(started) % 4:
            return httpx.Response(429 if len(started) % 2 else 503)
        return httpx.Response(200, json=[])

    with httpx.Client(transport=httpx.MockTransport(send)) as client:
        adapters.collect(
            "cheapshark", ["https://www.cheapshark.com/api/1.0/deals"], client
        )
    assert len(started) == 4  # one page even when every retry is needed
    assert all(b - a >= 5 - 1e-8 for a, b in pairwise(started))


def test_cheapshark_bulk_normalization_and_store_isolation(client, monkeypatch):
    from app.normalize.pipeline import match

    for appid, product in catalogs.GAMES.items():
        assert product["key"] == "steam-" + appid
        for source in ("cheapshark", "steam"):
            assert (
                match(source, {"title": "", "product_key": product["key"]}) == product
            )

    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(
        settings, "cheapshark_url", "https://www.cheapshark.com/api/1.0/deals"
    )
    monkeypatch.setattr(adapters.Adapter, "last", {})
    monkeypatch.setattr(jobs, "now", lambda: TODAY)
    page = [
        {"storeID": "1", "steamAppID": "620", "salePrice": "1.99", "dealID": "portal"},
        {"storeID": 1, "steamAppID": 292030, "salePrice": "7.50", "dealID": "witcher"},
        {"storeID": "1", "steamAppID": "999999900", "salePrice": "2.50"},
        {"storeID": 2, "steamAppID": 620, "salePrice": "0.01"},
        {"storeID": 1, "steamAppID": 620, "salePrice": "invalid"},
        {"storeID": "1", "steamAppID": None, "salePrice": "4.99"},
        None,
    ]
    quality = {}
    rows = list(catalogs.cheapshark(page, settings.cheapshark_url, quality=quality))
    assert quality == {"fetched": 3}
    assert [(r["product_key"], r["price_minor"]) for _, r in rows] == [
        ("steam-620", 199),
        ("steam-292030", 750),
    ]
    assert all(r["currency"] == "USD" and r["spec_match"] == "variant" for _, r in rows)

    # Today's public top list may have no overlap with the selected games.
    calls = []

    def respond(req):
        calls.append(req.url)
        return httpx.Response(200, json=[page[2]])

    transport = httpx.MockTransport(respond)
    jobs.run("cheapshark", transport)
    jobs.run("cheapshark", transport)
    assert len(calls) == 1
    with engine.connect() as db:
        run = db.execute(select(collector_runs)).one()
        assert (run.status, run.fetched_count, run.matched_count) == ("partial", 1, 0)
        assert (
            db.scalar(select(sources.c.health).where(sources.c.key == "cheapshark"))
            == "healthy"
        )
        assert not db.execute(select(quotes)).all()


def test_catalog_expansion_contiguous_ids_and_exact_source_identifiers():
    # Legacy catalog already includes 611..633 and other IDs through 763.
    expanded = [p for p in catalogs.PRODUCTS if 764 <= p["id"] <= 875]
    assert [p["id"] for p in expanded] == list(range(764, 876))
    assert Counter(p["category_key"] for p in expanded) == {
        "games": 68,
        "vps": 8,
        "compute": 12,
        "domains": 24,
    }
    for p in expanded:
        assert p["bindings"] and all(
            b["product_key"] == p["key"] for b in p["bindings"]
        )
        if p["category_key"] == "games":
            assert catalogs.GAMES[str(p["spec"]["steam_appid"])] == p
            assert {b["source"] for b in p["bindings"]} == {"steam", "cheapshark"}
    gpus = [p for p in expanded if p["category_key"] == "compute"]
    rows = []
    for p in gpus:
        model, capacity = p["spec"]["gpu"].rsplit(" ", 1)
        assert capacity.endswith("GB")
        rows.append({"gpu_name": model, "vram_gb": int(capacity[:-2]), "price_cny": 10})
    rows.append({"gpu_name": "A40", "vram_gb": 24, "price_cny": 1})
    parsed = catalogs.compute(json.dumps({"offers": rows}), "https://example.org/gpu")
    assert [r["product_key"] for _, r in parsed] == [p["key"] for p in gpus]


def test_provider_plan_ids_preserve_existing_vps_tiers():
    for parser, payload, expected in (
        (
            catalogs.vultr,
            {
                "plans": [
                    {"id": f"vc2-{cores}c-{ram}gb", "type": "vc2", "monthly_cost": 10}
                    for cores, ram in ((6, 16), (8, 32), (16, 64), (24, 96))
                ]
            },
            {
                "vps-vultr-vc2-6c-16gb",
                "vps-vultr-vc2-8c-32gb",
                "vps-vultr-vc2-16c-64gb",
                "vps-vultr-vc2-24c-96gb",
            },
        ),
        (
            catalogs.linode,
            {
                "data": [
                    {
                        "id": f"g6-standard-{cores}",
                        "class": "standard",
                        "price": {"monthly": 10},
                    }
                    for cores in (6, 8, 16, 20)
                ]
            },
            {f"vps-linode-standard-{ram}gb" for ram in (16, 32, 64, 96)},
        ),
    ):
        parsed = parser(payload, "https://example.org/plans")
        assert {r["product_key"] for _, r in parsed} == expected | {"vps-tier-6c-16gb"}
