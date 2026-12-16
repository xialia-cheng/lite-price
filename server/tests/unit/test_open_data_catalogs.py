"""Offline parser tests for the open-data sources (fixtures only)."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from app.collectors import adapters, catalogs, jobs

HERE = Path("tests/fixtures/batch3")


def read(name):
    return (HERE / name).read_text()


def test_mofcloud_fields_and_vram_guard():
    records = list(catalogs.compute(read("mofcloud.csv"), "https://raw.example/x.csv"))
    # 2-GPU rows stay excluded; 40GB matches a100-40gb-hour and never a100-80gb-hour.
    assert [r["merchant_key"] for _, r in records] == [
        "ExampleCloud:gpu.1x",
        "ExampleCloud:gpu.40",
        "CnCloud:ecs.gn7e",
    ]
    usd80, usd40, cny = records[0][1], records[1][1], records[2][1]
    assert (usd80["product_key"], usd80["currency"], usd80["price_minor"]) == (
        "a100-80gb-hour",
        "USD",
        Decimal("150.00"),
    )
    assert (usd40["product_key"], usd40["currency"], usd40["price_minor"]) == (
        "a100-40gb-hour",
        "USD",
        Decimal("90.00"),
    )
    assert usd80["source_url"] == "https://example.com/a100-80"
    assert usd80["stock_status"] == "in_stock"
    # Native leg is used only when the USD leg is empty.
    assert (cny["currency"], cny["price_minor"]) == ("CNY", 1069)


def test_united_compute_offers_and_spot_variant():
    records = list(
        catalogs.compute(read("united_compute.json"), "https://raw.example/x.json")
    )
    assert len(records) == 3
    on_demand, spot, a100_40 = records[0][1], records[1][1], records[2][1]
    assert on_demand["delivery"] == "gpu_hour"
    assert on_demand["price_minor"] == Decimal("125.00")
    assert on_demand["stock_status"] == "in_stock"
    assert spot["delivery"] == "gpu_hour_spot"
    assert spot["spec_match"] == "variant"
    assert a100_40["product_key"] == "a100-40gb-hour"
    assert a100_40["price_minor"] == Decimal("70.00")
    assert a100_40["stock_status"] == "out_of_stock"


def test_sinan_floor_and_relay_rows():
    records = list(catalogs.sinan(read("sinan.json")))
    official = [r for kind, r in records if kind == "official"]
    relay = [r for kind, r in records if kind == "relay"]
    assert [(r["product_key"], r["input_per_m"]) for r in official] == [
        ("gpt-4o", Decimal("2.5")),
        ("claude-sonnet-5", Decimal("3.0")),
    ]
    # Held rows are excluded; ratio is the effective ratio vs the floor.
    assert len(relay) == 1
    row = relay[0]
    assert row["group_name"] == "relay.example"
    assert row["effective_ratio"] == Decimal("0.5")
    assert row["input_cny_per_m"] == Decimal("1.25")
    assert row["model_ratio"] == Decimal("1.25")
    assert row["completion_ratio"] == Decimal(4)
    assert row["rankable"] is True


def test_genai_prices_tiers_and_dated_entries():
    payload = json.loads(read("genai_prices.json"), parse_float=Decimal)
    records = list(catalogs.genai_prices(payload, today=date(2026, 12, 15)))
    assert [(r["product_key"], r["input_per_m"]) for _, r in records] == [
        ("claude-sonnet-5", Decimal(3)),  # tiered: base price
        ("claude-haiku-5", Decimal("0.8")),  # latest started entry
    ]


def test_subscription_list_and_block_layouts():
    otter = list(
        catalogs.subscription(read("otter.txt"), "https://shuita.xyz/llms.txt")
    )
    assert [(r["product_key"], r["price_minor"]) for _, r in otter] == [
        ("chatgpt-plus", 5800),
        ("claude-pro", 13200),
        ("claude-max-5x", 72000),
    ]
    assert otter[0][1]["stock_status"] == "in_stock"
    assert otter[0][1]["source_url"] == "https://shuita.xyz/sku/chatgpt-plus"

    aiapi = list(
        catalogs.subscription(
            read("aiapiprice.txt"), "https://aiapiprice.com/subscriptions.md"
        )
    )
    # Channel price wins over the 约 official price in the block layout.
    assert [(r["product_key"], r["price_minor"]) for _, r in aiapi] == [
        ("chatgpt-plus", 5500),
        ("claude-pro", 13000),
    ]
    assert aiapi[0][1]["source_url"] == "https://aiapiprice.com/gpt-plus-recharge"


def test_real_api_pricing_plan_reference():
    records = list(
        catalogs.real_api_pricing(
            read("real_api_pricing.csv"), "https://raw.example/points.csv"
        )
    )
    assert [
        (r["product_key"], r["currency"], r["price_minor"]) for _, r in records
    ] == [
        ("chatgpt-plus", "USD", 2000),
        ("claude-pro", "USD", 2000),
    ]
    assert "真实单价" in records[0][1]["tax_note"]


def test_open_feed_429_backs_off_and_daily_sources(monkeypatch):
    monkeypatch.setattr(adapters.Adapter, "last", {})
    calls = []
    sleeps = []

    def reply(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "7"})
        return httpx.Response(200, json=[])

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        reader = adapters.Adapter(
            client, clock=lambda: sum(sleeps), sleep=sleeps.append
        )
        assert reader.read("https://example.org/feed") == []
    assert len(calls) == 2
    assert sleeps and sleeps[0] >= 7
    assert reader.interval >= 5
    assert "sinan" not in jobs.DAILY_SOURCES
    for key in (
        "mofcloud",
        "united_compute",
        "genai_prices",
        "otter",
        "aiapiprice",
        "real_api_pricing",
    ):
        assert key in jobs.DAILY_SOURCES


def test_canonical_product_keys_do_not_bypass_other_sources():
    from app.normalize.pipeline import match

    row = {"title": "ChatGPT Plus", "product_key": "chatgpt-plus"}
    assert match("cccsup", row) is None
    assert match("united_compute", row) is None
    assert match("unknown", row) is None
    assert match("steam", row) is None
    assert match("otter", {"title": "A100", "product_key": "a100-80gb-hour"}) is None


@pytest.mark.parametrize(
    ("status", "retry_after", "expected_sleeps"),
    [
        (403, "", []),
        (429, "", [5, 20, 60]),
        (429, "121", []),
        (500, "", [5, 20, 60]),
        (599, "7", [7, 20, 60]),
        (600, "", []),
    ],
)
def test_open_feed_bounded_retries(monkeypatch, status, retry_after, expected_sleeps):
    monkeypatch.setattr(adapters.Adapter, "last", {})
    monkeypatch.setattr(adapters.random, "random", lambda: 0)
    sleeps = []

    def reply(request):
        return httpx.Response(status, headers={"Retry-After": retry_after})

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        reader = adapters.Adapter(
            client, clock=lambda: sum(sleeps), sleep=sleeps.append
        )
        with pytest.raises(httpx.HTTPStatusError):
            reader.read("https://example.org/feed")
    assert sleeps == expected_sleeps
    assert reader.remaining == 50 - (len(sleeps) + 1)


def test_new_catalog_keys_use_explicit_spu_bindings():
    from app.catalog.registry import PRODUCTS
    from app.normalize.pipeline import match

    retired = {"kbb", "kbb_mingyang", "kbb_6cdk", "kkam_tysqu", "quova", "sinan"}
    assert (
        len({p["key"] for p in PRODUCTS})
        == len({p["id"] for p in PRODUCTS})
        == len(PRODUCTS)
    )
    assert set(range(1, 27)) | set(range(31, 42)) | set(range(51, 61)) <= {
        p["id"] for p in PRODUCTS
    }
    for product in PRODUCTS:
        rules = product["bindings"]
        assert len({repr(sorted(rule.items())) for rule in rules}) == len(rules)
        assert not {rule["source"] for rule in rules} & retired
    expected = {
        "united_compute": ("a100-80gb-hour",),
        "otter": ("chatgpt-plus", "claude-pro"),
        "aiapiprice": ("chatgpt-plus", "claude-pro"),
        "real_api_pricing": ("chatgpt-plus", "claude-pro", "cursor-pro", "gemini-pro"),
    }
    for source, keys in expected.items():
        for sku in keys:
            row = {"title": "fixture", "product_key": sku}
            result = match(source, row)
            assert result is not None and result["key"] == sku
    assert (
        match("real_api_pricing", {"title": "fixture", "product_key": "perplexity-pro"})
        is None
    )
