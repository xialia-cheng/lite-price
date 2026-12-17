"""End-to-end collection on synthetic, offline public snapshots."""

from datetime import UTC, datetime
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pytest
from apscheduler.schedulers.blocking import BlockingScheduler
from pydantic import SecretStr
from sqlalchemy import func, select

from app import worker
from app.catalog import query
from app.catalog.domestic import DOMESTIC_GUEST_HOSTS
from app.catalog.registry import (
    DIY_HOSTS,
    DIY_OPTIONAL_HOSTS,
    DIY_PATH,
    GUEST_HOSTS,
    REFERENCE,
    VALIDATORS,
    endpoints,
    meta,
    set_meta,
    sync,
)
from app.collectors import adapters, jobs
from app.collectors.catalogs import GAMES, validation
from app.core.config import Settings, settings
from app.core.db import engine
from app.core.schema import (
    collector_runs,
    official_prices,
    quotes,
    raw_offers,
    relay_quotes,
    sources,
)
from app.pricing.fx import convert

HERE = Path("tests/fixtures/batch3")
TODAY = int(datetime(2026, 12, 14, tzinfo=UTC).timestamp())


@pytest.fixture
def feeds(client, monkeypatch):
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(settings, "admin_email", "")
    monkeypatch.setattr(settings, "collector_params", {})
    monkeypatch.setattr(settings, "aiapiprice_subscriptions_url", "")
    monkeypatch.setattr(jobs, "now", lambda: TODAY)
    monkeypatch.setattr("app.catalog.routes.now", lambda: TODAY)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    for key in (
        "frankfurter",
        "openrouter",
        "sinan",
        "mofcloud",
        "united_compute",
        "genai_prices",
        "aiapiprice",
        "real_api_pricing",
        "steam",
        "cheapshark",
        *VALIDATORS,
        *GUEST_HOSTS,
    ):
        field = key + "_url"
        default = Settings.model_fields[field].default
        domain = GUEST_HOSTS.get(key, key.replace("_", "-") + ".example.org")
        url = default or f"https://{domain}/fixture"
        if key in DIY_HOSTS:
            monkeypatch.setattr(settings, key + "_sign_key", SecretStr("offline"))
            url = "https://" + DIY_HOSTS[key] + DIY_PATH
        if key == "kkam" or key.startswith("kbb"):
            url = f"https://{domain}/inside/getGoods"
        monkeypatch.setattr(settings, field, url)
    with engine.begin() as db:
        sync(db)
    return client


def run(key, filename=None, *, status="ok", expected_requests=1):
    file = HERE / filename if filename else next(HERE.glob(key + ".*"))
    seen = []

    def send(request):
        seen.append(request)
        return httpx.Response(200, content=file.read_bytes())

    jobs.run(key, httpx.MockTransport(send))
    assert len(seen) == expected_requests
    with engine.connect() as db:
        result = db.execute(
            select(collector_runs)
            .join(sources)
            .where(sources.c.key == key)
            .order_by(collector_runs.c.id.desc())
        ).first()
        assert result and result.status == status, result
    return seen if expected_requests > 1 else seen[0], result


def test_defaults_schedule_and_topology(feeds, monkeypatch):
    assert endpoints()["frankfurter"] == ["https://api.frankfurter.dev/v1/latest"]
    assert endpoints()["openrouter"] == ["https://openrouter.ai/api/v1/models"]
    assert endpoints()["sinan"] == ["https://compute.sinanlab.com/data_v2.json"]
    assert endpoints()["otter"] == ["https://shuita.xyz/llms.txt"]
    assert endpoints()["aiapiprice"] == ["https://aiapiprice.com/llms.txt"]
    for key in ("mofcloud", "united_compute", "genai_prices", "real_api_pricing"):
        assert endpoints()[key][0].startswith("https://raw.githubusercontent.com/")
    assert endpoints()["steam"] == ["https://store.steampowered.com/api/appdetails"]
    assert endpoints()["cheapshark"] == ["https://www.cheapshark.com/api/1.0/deals"]
    assert endpoints()["kkam"] == ["https://vip.kkam.cn/inside/getGoods"]
    assert Settings.model_fields["otter_github_url"].default == ""
    assert endpoints()["tokenprice"] == ["https://tokenprice.cc/md/relay/gpt.md"]
    assert endpoints()["porkbun"] == ["https://api.porkbun.com/api/json/v3/pricing/get"]
    for key, host in DIY_HOSTS.items():
        url = "https://" + host + DIY_PATH
        assert Settings.model_fields[key + "_url"].default == (
            "" if key in DIY_OPTIONAL_HOSTS else url
        )
        assert endpoints()[key] == [url]
    for key, domain in GUEST_HOSTS.items():
        if key.startswith("kbb"):
            assert endpoints()[key] == [f"https://{domain}/inside/getGoods"]
    monkeypatch.setattr(settings, "new_api_base", "https://api.example.org")
    monkeypatch.setattr(settings, "sub2api_pricing_url", "https://sub.example/pricing")
    scheduler = BlockingScheduler(timezone="Asia/Shanghai")
    worker.register_jobs(scheduler)
    tasks = {job.args[0]: job for job in scheduler.get_jobs() if job.func == jobs.run}
    assert len(tasks) > 7
    hourly_keys = {"new_api", "sub2api", "sinan", "onehop", "zivv"} | {
        k for k in tasks if k.startswith(("new_api_", "sub2api_"))
    }
    assert hourly_keys <= set(tasks)
    active = [k for k, urls in endpoints().items() if urls]
    assert tasks.keys() == set(active)
    for key, hour, minute, second in worker.collection_slots(active):
        fields = {field.name: str(field) for field in tasks[key].trigger.fields}
        assert fields["minute"] == str(minute)
        assert fields["hour"] == str(hour)
        assert fields["second"] == str(second)
        assert (hour == "*") == (key in hourly_keys)
    with engine.connect() as db:
        assert not db.exec_driver_sql("PRAGMA foreign_key_check").all()
        for src in db.execute(select(sources)):
            assert src.attribution and src.license_note
            if src.key in tasks:
                assert src.schedule_tier == ("B" if src.key in hourly_keys else "A")
            if src.key in GUEST_HOSTS:
                assert (src.type, src.trust_tier, src.price_type) == (
                    "kawang",
                    "T2",
                    "guest_display",
                )
            if src.key in VALIDATORS | REFERENCE:
                assert (src.trust_tier, src.price_type) == ("T4", "reference")
    monkeypatch.setattr(settings, "sinan_url", "https://xmang.cc/other")
    with engine.begin() as db:
        sync(db)
        row = db.execute(select(sources).where(sources.c.key == "sinan")).one()
        assert row.health == "degraded" and not row.enabled
        assert endpoints()["sinan"] == []


def test_exchange_rate_backfill_decimal_and_expiry(feeds, monkeypatch):
    run("openrouter")
    with engine.connect() as db:
        assert query.official(db, "gpt-4o", TODAY) is None
    request, result = run("frankfurter")
    assert dict(request.url.params) == {"base": "USD", "symbols": "CNY,KRW"}
    assert result.fetched_count == result.matched_count == 1
    with engine.connect() as db:
        assert meta(db, "usd_cny_rate") == "7.125"
        assert int(meta(db, "usd_cny_date")) == TODAY - 3 * 86400
        rows = {r.product_key: r for r in db.execute(select(official_prices))}
        assert set(rows) == {"gpt-4o", "other/subcent"}
        assert rows["gpt-4o"].fx_rate == Decimal("7.125")
        assert rows["gpt-4o"].price_cny_cents == 1781
        assert rows["other/subcent"].price_cny_cents == 1
        assert (
            convert(db, {"price_minor": 4, "currency": "USD"}, TODAY)["price_cny_cents"]
            == 29
        )
        assert query.official(db, "gpt-4o", TODAY + 4 * 86400) is None
    run("litellm", "../litellm.json")
    _, models = run("models_dev", "../models_dev.json")
    assert models.quality["deviations"] == [{"model": "gpt-4o", "spread": 0.1}]
    with engine.connect() as db:
        # Later USD inserts use the same exact Decimal rate.
        assert query.official(db, "gpt-4o", TODAY) == 1853
    monkeypatch.setattr(jobs, "now", lambda: TODAY + 4 * 86400)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    run("frankfurter", status="failed")
    run("mofcloud", status="partial")
    with engine.connect() as db:
        # The USD row needs a live rate; the native CNY row still lands.
        assert db.scalar(select(func.count()).select_from(quotes)) == 1


def test_near_expiry_conversion_does_not_backdate_history(feeds, monkeypatch):
    run("frankfurter")
    expiry = TODAY + 4 * 86400
    monkeypatch.setattr(jobs, "now", lambda: expiry - 3600)
    run("mofcloud")
    with engine.connect() as db:
        row = db.execute(
            select(quotes).where(quotes.c.merchant_key == "ExampleCloud:gpu.1x")
        ).one()
        assert row.verified_at == row.collected_at == expiry - 3600
        assert row.ttl_expires_at == expiry


def test_validation_is_not_an_official_anchor(feeds):
    run("frankfurter")
    run("openrouter")
    for key in ("otter_github", "tokenprice"):
        _, result = run(key, "tokenprice_gpt.md" if key == "tokenprice" else None)
        assert result.quality["deviations"][0]["model"] == "gpt-4o"
        jobs.run(key, httpx.MockTransport(lambda request: pytest.fail("second round")))
        assert (
            feeds.post(
                f"/v1/admin/collectors/{key}/run", headers=feeds.admin
            ).status_code
            == 409
        )
    with engine.connect() as db:
        assert query.official(db, "gpt-4o", TODAY) == 1781
        assert not db.execute(select(quotes)).first()
        assert db.scalar(select(func.count()).select_from(official_prices)) == 4
    rows = validation("| Model | Input ($/1M) |\n| --- | --- |\n| gpt-4o | $0.05 |")
    assert next(iter(rows))[1]["input_per_m"] == Decimal("0.05")


def test_sinan_renews_relay_ttl_within_day_and_preserves_deviations(feeds, monkeypatch):
    run("models_dev", "../models_dev.json")
    _, first = run("sinan")
    assert first.quality["deviations"] == [{"model": "gpt-4o", "spread": 0.1}]
    later = TODAY + 3600
    monkeypatch.setattr(jobs, "now", lambda: later)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    _, second = run("sinan")
    assert second.quality["freshness"]["unchanged"]
    assert second.quality["deviations"] == first.quality["deviations"]
    with engine.connect() as db:
        relay = db.execute(select(relay_quotes)).one()
        assert relay.collected_at == later
        assert relay.ttl_expires_at == later + 3 * 3600
        assert meta(db, jobs.round_key("sinan")) is None


def test_compute_and_game_whitelists(feeds, monkeypatch):
    monkeypatch.setattr(settings, "collector_params", {"sinan": {"region": "public"}})
    monkeypatch.setattr(
        settings, "steam_url", "https://store.steampowered.com/api/appdetails"
    )
    monkeypatch.setattr(
        settings, "cheapshark_url", "https://www.cheapshark.com/api/1.0/deals"
    )
    run("frankfurter")
    req, _ = run("sinan")
    assert req.url.params["region"] == "public"
    original_adapter = adapters.Adapter
    delays = []
    monkeypatch.setattr(
        adapters,
        "Adapter",
        lambda c, **kw: original_adapter(
            c, clock=lambda: sum(delays), sleep=delays.append, **kw
        ),
    )
    run("mofcloud")
    run("united_compute")
    steam_reqs, _ = run("steam", expected_requests=(len(GAMES) + 49) // 50)
    chunks = [r.url.params["appids"].split(",") for r in steam_reqs]
    assert all(1 <= len(chunk) <= 50 for chunk in chunks)
    assert [aid for chunk in chunks for aid in chunk] == list(GAMES)
    assert all(
        r.url.params["cc"] == "cn" and r.url.params["filters"] == "price_overview"
        for r in steam_reqs
    )
    monkeypatch.setattr(
        settings,
        "collector_params",
        {"cheapshark": {"steamAppID": "620", "pageNumber": "7"}},
    )
    us, _ = run("cheapshark")
    assert dict(us.url.params) == {
        "storeID": "1",
        "pageSize": "60",
        "sortBy": "DealRating",
    }
    with engine.connect() as db:
        prices = {r.merchant_key: r for r in db.execute(select(quotes))}
        assert prices["ExampleCloud:gpu.1x"].total_cents == 1069
        assert prices["steam"].total_cents == 4600
        assert prices["cheapshark"].total_cents == 4980
        assert not any(key.startswith("sinan") for key in prices)
        relay = db.execute(select(relay_quotes)).all()
        assert [(r.model_key, r.group_name) for r in relay] == [
            ("gpt-4o", "relay.example")
        ]
        assert prices["cheapshark"].spec_match == "variant"
        assert all(q.trust_tier == "T1" for q in prices.values())
    deals = feeds.get("/v1/deals", headers=feeds.admin).json()["items"]
    assert {(r["id"], r["channel_count"]) for r in deals} == {
        (19, 3),
        (20, 1),
        (615, 1),
    }
    game = feeds.get("/v1/spu/20", headers=feeds.admin).json()
    assert [q["source_url"] for q in game["quotes"]] == [
        "https://store.steampowered.com/app/1145360/",
        "https://www.cheapshark.com/redirect?dealID=Ab%2Bc%2Fd%3D",
    ]


def test_optional_diy_shops_are_not_scheduled_without_explicit_url(feeds, monkeypatch):
    for key in DIY_OPTIONAL_HOSTS:
        monkeypatch.setattr(settings, key + "_url", "")
    with engine.begin() as db:
        sync(db)
        for key in DIY_OPTIONAL_HOSTS:
            assert endpoints()[key] == []
            row = db.execute(select(sources).where(sources.c.key == key)).one()
            assert not row.enabled and row.health == "disabled"
    scheduler = BlockingScheduler(timezone="Asia/Shanghai")
    worker.register_jobs(scheduler)
    assert all(
        job.args[0] not in DIY_OPTIONAL_HOSTS
        for job in scheduler.get_jobs()
        if job.func == jobs.run
    )


def test_missing_diy_keys_stay_silent_on_restart(feeds, monkeypatch):
    for index, key in enumerate(DIY_HOSTS):
        monkeypatch.setattr(
            settings, key + "_sign_key", SecretStr(" " if index % 2 else "")
        )
    monkeypatch.setattr(jobs, "notify", lambda *_: pytest.fail("unexpected alert"))
    with engine.begin() as db:
        db.execute(
            sources.update()
            .where(sources.c.key.in_(DIY_HOSTS))
            .values(health="down", last_error="diy_key_unavailable")
        )
        set_meta(db, "pending:cccsup", 1)
        sync(db)
        assert meta(db, "pending:cccsup") == "0"
    scheduler = BlockingScheduler(timezone="Asia/Shanghai")
    worker.register_jobs(scheduler)  # another sync, as on worker restart
    assert not any(
        task.args[0] in DIY_HOSTS
        for task in scheduler.get_jobs()
        if task.func == jobs.run
    )
    urls = endpoints()
    transport = httpx.MockTransport(lambda _: pytest.fail("unexpected request"))
    for key in DIY_HOSTS:
        assert urls[key] == []
        jobs.run(key, transport)
    with engine.begin() as db:
        rows = db.execute(select(sources).where(sources.c.key.in_(DIY_HOSTS))).all()
        assert len(rows) == len(DIY_HOSTS)
        assert all(r.base_url == "https://" + DIY_HOSTS[r.key] for r in rows)
        assert all(
            not r.enabled and r.health == "disabled" and not r.last_error for r in rows
        )
        assert not db.scalar(select(func.count()).select_from(collector_runs))
        monkeypatch.setattr(settings, "cccsup_sign_key", SecretStr("offline"))
        sync(db)
        assert set(
            db.scalars(
                select(sources.c.key).where(
                    sources.c.key.in_(DIY_HOSTS), sources.c.enabled == 1
                )
            )
        ) == {"cccsup"}


@pytest.mark.parametrize("key", list(DIY_HOSTS))
def test_diy_get_ingests_once_per_day(feeds, monkeypatch, key):
    host = DIY_HOSTS[key]
    monkeypatch.setattr(settings, key + "_sign_key", SecretStr("demo-key"))
    monkeypatch.setattr(
        settings, "collector_params", {key: {"keyword": "", "page": "999"}}
    )
    factory, tick, calls = adapters.Adapter, [0.0], []

    def sleep(delay):
        tick[0] += delay

    monkeypatch.setattr(
        adapters,
        "Adapter",
        lambda client, *, guest: factory(
            client, clock=lambda: tick[0], sleep=sleep, guest=guest
        ),
    )
    monkeypatch.setattr(adapters, "_diy_time", lambda: 1800000000.5)
    fixture = (HERE / "diy_goods_list.json").read_bytes()

    def handler(request):
        assert (
            request.method == "GET"
            and request.url.host == host
            and request.url.path == DIY_PATH
        )
        assert not request.content
        assert not {"cookie", "authorization", "timestamp"} & set(request.headers)
        assert request.headers["sign"] == "938022213d81ee81145c0debd647d9791800000001"
        keyword = request.url.params["keyword"]
        assert keyword
        assert dict(request.url.params) == {
            "keyword": keyword,
            "sort_type": "1",
            "sort": "",
            "page": "1",
            "limit": "12",
            "pcategory_id": "",
            "category_id": "",
            "gcategory_id": "",
        }
        calls.append((keyword, tick[0]))
        # Duplicate result sets emulate overlap between searches and must dedupe.
        body = (
            fixture
            if keyword in {"爱奇艺", "百度网盘"}
            else b'{"code":200,"data":{"total":0,"list":[]}}'
        )
        return httpx.Response(
            200, content=body, headers={"set-cookie": "ignored=value"}
        )

    transport = httpx.MockTransport(handler)
    jobs.run(key, transport)
    jobs.run(key, transport)
    expected = ("爱奇艺",) if key in DOMESTIC_GUEST_HOSTS else adapters.XMANG_KEYWORDS
    assert calls == [(word, idx * 5) for idx, word in enumerate(expected)]
    assert (
        feeds.post(f"/v1/admin/collectors/{key}/run", headers=feeds.admin).status_code
        == 409
    )
    with engine.connect() as db:
        rows = db.execute(select(quotes).order_by(quotes.c.id)).all()
        assert len(rows) == 2
        row = rows[0]
        assert (row.spu_id, row.total_cents, row.stock_status) == (14, 2280, "in_stock")
        assert (row.trust_tier, row.price_type) == ("T2", "guest_display")
        assert row.source_url == f"https://{host}/goods?id=17"
        assert rows[1].stock_status == "out_of_stock"
        result = db.execute(select(collector_runs)).one()
        assert (result.fetched_count, result.matched_count) == (3, 2)
        rejected = db.execute(
            select(raw_offers).where(raw_offers.c.normalize_status == "rejected")
        ).one()
        assert (
            rejected.raw_id is None
            and rejected.raw_payload["title"] == rejected.raw_title
            and rejected.raw_payload["rule_risk_level"] == "red"
            and "source_url" not in rejected.raw_payload
        )


@pytest.mark.parametrize(
    ("key_value", "response", "expected"),
    [
        (
            "demo-key",
            httpx.Response(200, json={"code": 403, "msg": "not-for-logs"}),
            "diy_request_rejected",
        ),
        ("demo-key", httpx.Response(401), "HTTP 401"),
        ("demo-key", httpx.Response(403), "HTTP 403"),
        (
            "demo-key",
            httpx.Response(200, text="<title>安全验证</title>"),
            "diy_invalid_response",
        ),
    ],
)
def test_diy_failure_trips_circuit_and_alerts_without_secrets(
    feeds, monkeypatch, key_value, response, expected
):
    calls, alerts = [], []
    monkeypatch.setattr(settings, "cccsup_sign_key", SecretStr(key_value))
    monkeypatch.setattr(
        jobs, "notify", lambda key, reason: alerts.append((key, reason))
    )

    def handler(request):
        calls.append(request)
        return response

    transport = httpx.MockTransport(handler)
    jobs.run("cccsup", transport)
    jobs.run("cccsup", transport)
    assert len(calls) == 1
    assert alerts == [("cccsup", f"{expected}，已熔断")]
    with engine.connect() as db:
        result = db.execute(select(collector_runs)).one()
        assert (result.status, result.error_summary) == ("failed", expected)
        src = db.execute(select(sources).where(sources.c.key == "cccsup")).one()
        assert (src.health, src.last_error) == ("down", expected)
        assert int(meta(db, "probe:cccsup")) == TODAY + 86400
        assert not db.scalar(select(func.count()).select_from(quotes))


@pytest.mark.parametrize("status", [403, 429])
def test_immediate_shop_circuit(feeds, status):
    calls = []

    def reply(request):
        calls.append(request)
        return httpx.Response(status, headers={"Location": "/other"})

    for _ in range(3):
        jobs.run("kbb_xmang", httpx.MockTransport(reply))
    jobs.dispatch()
    assert len(calls) == 1
    with engine.connect() as db:
        src = db.execute(select(sources).where(sources.c.key == "kbb_xmang")).one()
        assert (src.health, src.consecutive_failures, src.last_error) == (
            "down",
            1,
            f"HTTP {status}",
        )
        assert int(meta(db, "probe:kbb_xmang")) == TODAY + 86400
        assert db.scalar(select(func.count()).select_from(collector_runs)) == 1


@pytest.mark.parametrize("guest", [True, False])
def test_per_site_spacing_and_budget(monkeypatch, guest):
    monkeypatch.setattr(adapters.Adapter, "last", {})
    seen = []
    t = [0]

    def reply(request):
        seen.append(t[0])
        return httpx.Response(200, json=[])

    def sleep(seconds):
        t[0] += seconds

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        reader = adapters.Adapter(client, lambda: t[0], sleep, guest=guest)
        for _ in range(50):
            reader.read("https://example.org/list")
        with pytest.raises(ValueError, match="budget"):
            reader.read("https://example.org/list")
    assert seen == list(range(0, 250, 5))


@pytest.mark.parametrize("policy", [{"trust_tier": "T3"}, {"price_type": "reference"}])
def test_untrusted_fx_stays_reference_only(feeds, policy):
    run("openrouter")
    with engine.begin() as db:
        db.execute(
            sources.update().where(sources.c.key == "frankfurter").values(**policy)
        )
    run("frankfurter")
    with engine.connect() as db:
        assert meta(db, "reference_usd_cny_rate") == "7.125"
        assert not meta(db, "usd_cny_rate")
        assert query.official(db, "gpt-4o", TODAY) is None


def test_downgrade_in_flight_does_not_replace_previous_rate(feeds, monkeypatch):
    run("frankfurter")
    monkeypatch.setattr(adapters.Adapter, "last", {})

    def downgrade(request):
        with engine.begin() as db:
            db.execute(
                sources.update()
                .where(sources.c.key == "frankfurter")
                .values(trust_tier="T4")
            )
        return httpx.Response(
            200, json={"base": "USD", "date": "2026-12-14", "rates": {"CNY": 1.5}}
        )

    jobs.run("frankfurter", httpx.MockTransport(downgrade))
    with engine.connect() as db:
        assert meta(db, "reference_usd_cny_rate") == "1.5"
        assert meta(db, "usd_cny_rate") == "7.125"
        assert int(meta(db, "usd_cny_date")) == TODAY - 3 * 86400


def test_validation_zero_is_a_price_not_missing():
    entries = list(
        validation('[{"model":"a","input_per_m":0},{"model":"b","input_per_m":"0"}]')
    )
    assert [row["input_per_m"] for _, row in entries] == [Decimal(0), Decimal(0)]


def test_kkam_post_ingest_and_daily_limit(feeds, monkeypatch):
    real_adapter = adapters.Adapter
    clock = [0.0]

    def sleep(delay):
        clock[0] += delay

    class OfflineAdapter(real_adapter):
        def __init__(self, client, *, guest=False):
            super().__init__(client, clock=lambda: clock[0], sleep=sleep, guest=guest)

    monkeypatch.setattr(adapters, "Adapter", OfflineAdapter)
    seen = []
    good = [
        {
            "Gid": 101,
            "Name": "chat GPT Plus 单月直充",
            "SalePrice": 139.95,
            "StockPrice": 1,
            "StockCount": 0,
            "IsHave": 0,
            "CardToDirectCharge": 0,
            "State": 1,
            "IsDelete": 0,
        },
        {
            "Gid": 102,
            "Name": "腾讯视频超级会员 30天 卡密",
            "SalePrice": 23.5,
            "StockCount": 0,
            "IsHave": 0,
            "CardToDirectCharge": 0,
            "State": 2,
            "IsDelete": 0,
        },
        {"Gid": 103, "Name": "腾讯音乐 VIP 月卡", "SalePrice": 16.5, "IsDelete": 0},
    ]

    def send(request):
        assert request.method == "POST"
        assert request.url.path == "/inside/getGoods"
        form = parse_qs(request.content.decode())
        assert form["NowPage"] == ["1"] and form["EveryPage"] == ["20"]
        seen.append((form["keyWord"][0], clock[0]))
        return httpx.Response(
            200, json={"data": {"goodsList": good if len(seen) in (2, 3) else []}}
        )

    jobs.run("kkam", httpx.MockTransport(send))
    jobs.run("kkam", httpx.MockTransport(lambda request: pytest.fail("daily quota")))
    assert len(seen) == len(adapters.XMANG_KEYWORDS) <= 15
    assert len({word for word, _ in seen}) == len(seen)
    assert all(b[1] - a[1] >= 5 for a, b in pairwise(seen))
    with engine.connect() as db:
        result = db.execute(select(collector_runs)).one()
        assert (result.status, result.fetched_count, result.matched_count) == (
            "partial",
            3,
            2,
        )
        freshness = result.quality["freshness"]
        assert (freshness["fetched"], freshness["matched"]) == (3, 2)
        assert {"term": "腾讯音乐", "count": 1} in freshness["unmatched_top"]
        prices = {r.merchant_key: r for r in db.execute(select(quotes))}
        assert {
            key: (r.spu_id, r.total_cents, r.stock_status) for key, r in prices.items()
        } == {
            "kkam:101": (1, 13995, "in_stock"),
            "kkam:102": (15, 2350, "in_stock"),
        }
        assert {q.source_url for q in prices.values()} == {"https://vip.kkam.cn/"}
    detail = feeds.get("/v1/spu/15", headers=feeds.admin).json()
    assert detail["quotes"][0]["source_url"] == "https://vip.kkam.cn/"
    runs = feeds.get("/v1/admin/collector-runs", headers=feeds.admin)
    assert runs.status_code == 200
    assert runs.json()["items"][0]["freshness"] == freshness


def test_example_public_urls(feeds, monkeypatch):
    from dotenv import dotenv_values

    env = dotenv_values(".env.example")
    for key in [
        "steam",
        "cheapshark",
        "otter",
        "frankfurter",
        "sinan",
        "mofcloud",
        "united_compute",
        "genai_prices",
        "aiapiprice",
        "real_api_pricing",
    ]:
        url = env[key.upper() + "_URL"]
        assert url and url.startswith("https://")
        monkeypatch.setattr(settings, key + "_url", url)
    with engine.begin() as db:
        sync(db)
    assert env["FRANKFURTER_URL"] == Settings.model_fields["frankfurter_url"].default


def test_fx_does_not_follow_redirects(feeds):
    seen = []

    def handler(request):
        seen.append(request.url.host)
        return httpx.Response(301, headers={"location": "https://other.invalid/"})

    jobs.run("frankfurter", httpx.MockTransport(handler))
    assert seen == ["api.frankfurter.dev"]
    with engine.connect() as db:
        assert db.scalar(select(collector_runs.c.status)) == "failed"


def test_retired_collectors_keep_history_but_leave_dashboard(feeds):
    retired = {"kbb", "kbb_mingyang", "kbb_6cdk", "kkam_tysqu", "quova"}
    assert retired.isdisjoint(endpoints())
    assert retired.isdisjoint(GUEST_HOSTS)
    assert all(key + "_url" not in Settings.model_fields for key in retired)
    ids = {}
    with engine.begin() as db:
        for key in retired:
            ids[key] = db.execute(
                sources.insert()
                .values(
                    key=key,
                    name=key,
                    base_url="https://legacy.example.org",
                    type="kawang",
                    schedule_tier="A",
                    enabled=1,
                    health="down",
                )
                .returning(sources.c.id)
            ).scalar_one()
            db.execute(
                raw_offers.insert().values(
                    source_id=ids[key],
                    raw_title="历史报价",
                    raw_payload={},
                    payload_hash=key,
                    fetched_at=TODAY,
                    normalize_status="unmatched",
                )
            )

    # Even before a worker refresh, the retired keys must not reach clients.
    meta_response = feeds.get("/v1/meta/sources", headers=feeds.admin)
    assert meta_response.status_code == 200
    assert retired.isdisjoint(row["key"] for row in meta_response.json())
    jobs.run(
        "kbb", httpx.MockTransport(lambda _: pytest.fail("retired source request"))
    )
    with engine.begin() as db:
        sync(db)
        rows = {
            r.key: (r.id, r.enabled, r.health)
            for r in db.execute(select(sources).where(sources.c.key.in_(retired)))
        }
        assert rows == {key: (sid, 0, "disabled") for key, sid in ids.items()}
        assert set(db.scalars(select(raw_offers.c.source_id))) == set(ids.values())
        assert not db.exec_driver_sql("PRAGMA foreign_key_check").all()

    scheduler = BlockingScheduler(timezone="Asia/Shanghai")
    worker.register_jobs(scheduler)
    assert retired.isdisjoint(
        job.args[0] for job in scheduler.get_jobs() if job.func == jobs.run
    )


def test_open_data_sources_end_to_end(feeds):
    run("frankfurter")
    run("genai_prices")
    for key in ("otter", "aiapiprice", "real_api_pricing"):
        run(key)
        # Reference feeds share the one-round-per-day guardrail.
        jobs.run(key, httpx.MockTransport(lambda request: pytest.fail("daily quota")))
    with engine.connect() as db:
        official = {
            r.product_key: r.input_per_m
            for r in db.execute(
                select(official_prices).where(
                    official_prices.c.product_key.like("claude-%")
                )
            )
        }
        assert official["claude-sonnet-5"] == Decimal(3)
        reference = [q for q in db.execute(select(quotes)) if q.trust_tier == "T4"]
        assert {q.merchant_key for q in reference} == {
            "chatgpt-plus",
            "claude-pro",
            "claude-max-5x",
        }
        assert all(q.price_type == "reference" for q in reference)
        assert all(q.source_url is None for q in reference)
    detail = feeds.get("/v1/spu/1", headers=feeds.admin).json()
    # Reference floors are inspectable but never become the lowest price.
    assert detail["deal"]["lowest_cents"] is None


def test_large_worker_schedule_is_uniform_and_collision_free(feeds, monkeypatch):
    daily = [f"day_{i}" for i in range(211)]
    hourly = [f"hour_{i}" for i in range(73)]
    active = {k: ["https://example.org/"] for k in [*daily, *hourly]}
    monkeypatch.setattr(worker, "endpoints", lambda: {**active, "disabled": []})
    monkeypatch.setattr(worker, "hourly_source", lambda k: k in hourly)
    scheduler = BlockingScheduler(timezone="Asia/Shanghai")
    worker.register_jobs(scheduler)
    tasks = {job.args[0]: job for job in scheduler.get_jobs() if job.func == jobs.run}
    assert tasks.keys() == active.keys()
    times = {True: [], False: []}
    for key, job in tasks.items():
        fields = {field.name: str(field) for field in job.trigger.fields}
        is_hourly = fields["hour"] == "*"
        assert is_hourly == (key in hourly)
        t = 60 * int(fields["minute"]) + int(fields["second"])
        if not is_hourly:
            t += int(fields["hour"]) * 3600
        times[is_hourly].append(t)
    for is_hourly, period in ((True, 3600), (False, 86400)):
        starts = sorted(times[is_hourly])
        gaps = [b - a for a, b in pairwise([*starts, starts[0] + period])]
        assert min(gaps) > 0
        assert max(gaps) - min(gaps) <= 2
    assert {t % 3600 for t in times[False]}.isdisjoint(times[True])
