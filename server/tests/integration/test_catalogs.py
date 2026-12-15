"""End-to-end collection on synthetic, offline public snapshots."""

from datetime import UTC, datetime
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pytest
from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy import func, select

from app import worker
from app.catalog import query
from app.catalog.registry import (
    GUEST_HOSTS,
    REFERENCE,
    VALIDATORS,
    endpoints,
    meta,
    sync,
)
from app.collectors import adapters, jobs
from app.collectors.catalogs import validation
from app.core.config import Settings, settings
from app.core.db import engine
from app.core.schema import (
    collector_runs,
    official_prices,
    quotes,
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
        "quova",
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
        if key == "kkam":
            url = f"https://{domain}/inside/getGoods"
        elif key == "quova":
            url = "https://vip.quova.me"
        elif key.startswith("kbb"):
            url = f"https://{domain}/inside/getGoods"
        elif key == "kkam_tysqu":
            url = ""
        monkeypatch.setattr(settings, field, url)
    with engine.begin() as db:
        sync(db)
    return client


def run(key, filename=None, *, status="ok"):
    file = HERE / filename if filename else next(HERE.glob(key + ".*"))
    seen = []

    def send(request):
        seen.append(request)
        return httpx.Response(200, content=file.read_bytes())

    jobs.run(key, httpx.MockTransport(send))
    assert len(seen) == 1
    with engine.connect() as db:
        result = db.execute(
            select(collector_runs)
            .join(sources)
            .where(sources.c.key == key)
            .order_by(collector_runs.c.id.desc())
        ).first()
        assert result and result.status == status, result
    return seen[0], result


def test_defaults_schedule_and_topology(feeds, monkeypatch):
    assert endpoints()["frankfurter"] == ["https://api.frankfurter.dev/v1/latest"]
    assert endpoints()["openrouter"] == ["https://openrouter.ai/api/v1/models"]
    assert endpoints()["quova"] == ["https://vip.quova.me"]
    assert endpoints()["sinan"] == ["https://compute.sinanlab.com/data_v2.json"]
    assert endpoints()["otter"] == ["https://shuita.xyz/llms.txt"]
    assert endpoints()["aiapiprice"] == ["https://aiapiprice.com/llms.txt"]
    for key in ("mofcloud", "united_compute", "genai_prices", "real_api_pricing"):
        assert endpoints()[key][0].startswith("https://raw.githubusercontent.com/")
    for key in (
        "steam",
        "cheapshark",
        "kkam",
        "quova",
        "kbb",
        "kbb_mingyang",
        "kbb_6cdk",
        "kkam_tysqu",
        "cccsup",
        "dayu",
        *VALIDATORS,
    ):
        assert Settings.model_fields[key + "_url"].default == ""
    for key, domain in GUEST_HOSTS.items():
        if key.startswith("kbb"):
            assert endpoints()[key] == [f"https://{domain}/inside/getGoods"]
    monkeypatch.setattr(settings, "new_api_base", "https://api.example.org")
    scheduler = BlockingScheduler(timezone="Asia/Shanghai")
    worker.register_jobs(scheduler)
    tasks = {job.args[0]: job for job in scheduler.get_jobs() if job.func == jobs.run}
    assert len(tasks) > 7
    for i, (key, urls) in enumerate(endpoints().items()):
        if not urls:
            assert key not in tasks
            continue
        fields = {field.name: str(field) for field in tasks[key].trigger.fields}
        assert fields["minute"] == str(i * 10 % 60)
        assert fields["hour"] == (
            "*" if key == "new_api" else str((2 + i * 10 // 60) % 24)
        )
    with engine.connect() as db:
        assert not db.exec_driver_sql("PRAGMA foreign_key_check").all()
        for src in db.execute(select(sources)):
            assert src.attribution and src.license_note
            if src.key in GUEST_HOSTS:
                assert (src.type, src.trust_tier, src.price_type) == (
                    "kawang",
                    "T2",
                    "guest_display",
                )
            if src.key in VALIDATORS | REFERENCE:
                assert (src.trust_tier, src.price_type) == ("T4", "reference")
    monkeypatch.setattr(settings, "sinan_url", "https://vip.yeard.cn/other")
    with engine.begin() as db, pytest.raises(ValueError, match="rate-limited"):
        sync(db)


def test_exchange_rate_backfill_decimal_and_expiry(feeds, monkeypatch):
    run("openrouter")
    with engine.connect() as db:
        assert query.official(db, "gpt-4o", TODAY) is None
    request, result = run("frankfurter")
    assert dict(request.url.params) == {"base": "USD", "symbols": "CNY"}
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
        _, result = run(key)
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
    run("mofcloud")
    run("united_compute")
    steam, _ = run("steam")
    assert steam.url.params["appids"] == "1145360" and steam.url.params["cc"] == "cn"
    us, _ = run("cheapshark")
    assert us.url.params["storeID"] == "1"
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
    assert [(r["id"], r["channel_count"]) for r in deals] == [(19, 3), (20, 1)]
    game = feeds.get("/v1/spu/20", headers=feeds.admin).json()
    assert [q["source_url"] for q in game["quotes"]] == [
        "https://store.steampowered.com/app/1145360/",
        "https://www.cheapshark.com/redirect?dealID=Ab%2Bc%2Fd%3D",
    ]


def test_downgrade_survives_worker_registry_sync(feeds):
    with engine.begin() as db:
        db.execute(
            sources.update().where(sources.c.key == "kbb").values(trust_tier="T5")
        )
    run("kbb")
    detail = feeds.get("/v1/spu/14", headers=feeds.admin).json()
    assert detail["deal"]["lowest_cents"] is None
    assert {q["trust_tier"] for q in detail["quotes"]} == {"T5"}
    assert not detail["history"]["points"]


def test_quova_membership_and_public_only(feeds):
    run("quova")
    for key in ("kbb", "cccsup", "dayu"):
        run(key)
        jobs.run(key, httpx.MockTransport(lambda request: pytest.fail("daily quota")))
        assert (
            feeds.post(
                f"/v1/admin/collectors/{key}/run", headers=feeds.admin
            ).status_code
            == 409
        )
    with engine.connect() as db:
        official = db.execute(select(official_prices)).all()
        assert len(official) == 4
        assert {r.product_key: r.price_cny_cents for r in official} == {
            "iqiyi": 2590,
            "bilibili": 2500,
            "tencent-video": 3000,
            "baidu-svip": 2999,
        }
        prices = {r.merchant_key: r for r in db.execute(select(quotes))}
        assert len(prices) == 6
        assert prices["kbb:15"].total_cents == 1999
        assert prices["kbb:16"].spec_match == "nonstandard"
        assert {"bait", "first_month", "self_pay"} <= set(prices["kbb:17"].risk_flags)
        assert prices["cccsup"].source_url is None
        assert prices["dayu:17"].total_cents == 2280
        assert prices["dayu"].stock_status == "out_of_stock"
        assert all(
            (p.trust_tier, p.price_type) == ("T2", "guest_display")
            for p in prices.values()
        )
    assert (
        feeds.get("/v1/spu/14", headers=feeds.admin).json()["deal"]["lowest_cents"]
        == 1999
    )


@pytest.mark.parametrize("status", [403, 429])
def test_immediate_shop_circuit(feeds, status):
    calls = []

    def reply(request):
        calls.append(request)
        return httpx.Response(status, headers={"Location": "/other"})

    for _ in range(3):
        jobs.run("kbb", httpx.MockTransport(reply))
    jobs.dispatch()
    assert len(calls) == 1
    with engine.connect() as db:
        src = db.execute(select(sources).where(sources.c.key == "kbb")).one()
        assert (src.health, src.consecutive_failures, src.last_error) == (
            "down",
            1,
            f"HTTP {status}",
        )
        assert int(meta(db, "probe:kbb")) == TODAY + 86400
        assert db.scalar(select(func.count()).select_from(collector_runs)) == 1


def test_per_site_spacing_and_budget(monkeypatch):
    monkeypatch.setattr(adapters.Adapter, "last", {})
    seen = []
    t = [0]

    def reply(request):
        seen.append(t[0])
        return httpx.Response(200, json=[])

    def sleep(seconds):
        t[0] += seconds

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        reader = adapters.Adapter(client, lambda: t[0], sleep, guest=True)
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


@pytest.mark.parametrize("key", ["cccsup", "dayu"])
def test_guest_html_reaches_database_with_existing_spu(feeds, key):
    run(key, "guest_ssr.html")
    with engine.connect() as db:
        row = db.execute(select(quotes)).one()
    assert (row.spu_id, row.total_cents, row.stock_status) == (14, 2000, "in_stock")
    assert (row.trust_tier, row.price_type) == ("T2", "guest_display")


def test_kkam_post_ingest_and_daily_limit(feeds, monkeypatch):
    real_adapter = adapters.Adapter
    clock = [0.0]

    def sleep(delay):
        clock[0] += delay

    class OfflineAdapter(real_adapter):
        def __init__(self, client, *, guest=False):
            super().__init__(client, clock=lambda: clock[0], sleep=sleep, guest=guest)

    monkeypatch.setattr(adapters, "Adapter", OfflineAdapter)
    monkeypatch.setattr(settings, "kkam_tysqu_url", "https://tysqu.com/inside/getGoods")
    assert not endpoints()["kkam_tysqu"]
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
    monkeypatch.setattr(settings, "kkam_url", "")
    assert endpoints()["kkam_tysqu"]
    jobs.run(
        "kkam_tysqu", httpx.MockTransport(lambda request: pytest.fail("shared quota"))
    )
    assert 16 <= len(seen) <= 25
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


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        (
            '<html><body><div id="app">private@example.com</div><script>token="private"</script></body></html>',
            "html_no_cards",
        ),
        ('{"data":{"email":"private@example.com"}}', "json_no_list"),
        ('{"items":[{"name":"腾讯音乐 VIP","price":5}]}', "no_matching_products"),
        ("private@example.com", "invalid_payload"),
        (
            "<title>安全验证</title><article>爱奇艺黄金会员 月卡 ￥1 现货</article>",
            "access_restricted",
        ),
    ],
)
def test_guest_diagnostics(feeds, body, reason):
    def handler(request):
        assert request.method == "GET"
        return httpx.Response(
            200,
            text=body,
            headers={
                "Content-Type": "text/html; charset=utf-8",
                "Set-Cookie": "id=private",
            },
        )

    jobs.run("cccsup", httpx.MockTransport(handler))
    with engine.connect() as db:
        result = db.execute(select(collector_runs)).one()
        assert result.status == "failed"
        assert result.error_summary.startswith(
            reason + " HTTP 200 type=text/html bytes="
        )
        assert (
            "private" not in result.error_summary
            and "token" not in result.error_summary
        )
        assert ("shape=" in result.error_summary) == (reason != "access_restricted")
        assert (
            db.scalar(select(sources.c.last_error).where(sources.c.key == "cccsup"))
            == "ValueError"
        )
        assert not db.scalar(select(func.count()).select_from(quotes))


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
        }
        assert all(q.price_type == "reference" for q in reference)
        assert all(q.source_url is None for q in reference)
    detail = feeds.get("/v1/spu/1", headers=feeds.admin).json()
    # Reference floors are inspectable but never become the lowest price.
    assert detail["deal"]["lowest_cents"] is None
