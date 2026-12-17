"""KKAM public rows, catalog bindings and ranking exclusions, offline only."""

import json
from pathlib import Path

import pytest
from sqlalchemy import select

from app.catalog.registry import PRODUCTS, sync
from app.collectors.membership import EDITIONS, listings, memberships
from app.core.config import settings
from app.core.db import engine
from app.core.schema import quotes, raw_offers, sources, spu_daily_stats
from app.normalize.pipeline import ingest, match, rankable

FIXTURES = Path("tests/fixtures/batch3")
URL = "https://vip.kkam.cn/inside/getGoods"


def parse(*rows):
    return list(memberships("kkam", json.dumps({"goodsList": rows}), URL))


def item(title="腾讯视频超级会员 单月直充", **extra):
    return {"Gid": 1, "Name": title, "SalePrice": 25, **extra}


def test_public_gpt_page_is_not_six_plus_offers():
    # Actual anonymous keyword GPT / page 1. Only whitelisted fields retained;
    # Gid and GoodsNo replaced by synthetic sequential numbers.
    text = (FIXTURES / "kkam_gpt_public_redacted.json").read_text()
    assert len(list(listings("kkam", text))) == 6
    [(kind, offer)] = memberships("kkam", text, URL)
    assert kind == "quote" and offer["title"] == "chat GPT"
    assert match("kkam", offer)["key"] == "chatgpt-plus"
    assert offer["price_cents"] == 12650
    assert offer["stock_status"] == "in_stock"
    assert offer["delivery"] == "unknown"
    # WarrantyTime=30 does not establish a 30-day Plus plan.
    assert offer["duration_days"] is None and "nonstandard" in offer["risk_flags"]


def test_unconfirmed_tier_cannot_be_promoted_by_month_or_delivery_words():
    [(_, offer), (_, pro_offer)] = parse(
        item("chat GPT 单月直充"),
        item("chat GPT 生图积分 月卡"),
        item("chat GPT Pro 月卡"),
        item("腾讯音乐 VIP 月卡"),
    )
    assert offer["product_key"] == "chatgpt-plus"
    assert offer["risk_flags"] == ["nonstandard"]
    assert pro_offer["title"] == "chat GPT Pro 月卡"
    assert (
        pro_offer["product_key"] == "chatgpt-pro"
        and match("kkam", pro_offer)["key"] == "chatgpt-pro"
    )
    assert not parse(item("百度网盘 企业版 月卡"))


def test_synthetic_guest_rows_ignore_wholesale_and_stock_counters():
    text = (FIXTURES / "kkam_goods.json").read_text()
    assert [x["id"] for x in listings("kkam", text)] == ["101", "102", "103"]
    offers = [row for _, row in memberships("kkam", text, URL)]
    assert [
        (r["merchant_key"], r["product_key"], r["price_cents"], r["delivery"])
        for r in offers
    ] == [
        ("kkam:101", "chatgpt-plus", 13995, "direct"),
        ("kkam:102", "tencent-video", 2350, "cdk"),
    ]
    assert all(r["stock_status"] == "in_stock" and not r["risk_flags"] for r in offers)
    assert offers[0]["warranty_days"] == 30
    assert all("StockPrice" not in r for r in offers)


def test_all_standard_editions_have_bindings_and_monthly_matches():
    key = "kkam"
    assert all(
        binding["source"] != "kkam_tysqu"
        for product in PRODUCTS
        for binding in product["bindings"]
    )
    monthly = [
        p
        for p in PRODUCTS
        if p["risk_level"] == "normal"
        and p["spec"].get("duration_days") == 30
        and any(rule["source"] == key for rule in p["bindings"])
    ]
    assert len(monthly) == 79
    assert set(EDITIONS) == {p["key"] for p in monthly}
    data = {"goodsList": [item(p["name"] + " 月卡", Gid=p["id"]) for p in monthly]}
    offers = [row for _, row in memberships(key, json.dumps(data), URL)]
    assert [match(key, o)["id"] for o in offers] == [p["id"] for p in monthly]
    assert all(o["duration_days"] == 30 and not o["risk_flags"] for o in offers)


def test_bad_rows_are_not_downgraded_to_legacy_prices():
    assert not parse(
        None,
        {},
        item(Gid=None),
        item(Gid=False),
        item(Gid=-10),
        item(Gid="0"),
        item(Gid="https://example.invalid"),
        item(Name=[]),
        item(Name=""),
        item(IsDelete="1"),
        item(IsDelete=True),
        item(FaceValue="0.00", SalePrice="888.00"),
        item(SalePrice=None, StockPrice=1, price=3),
        item(SalePrice="NaN"),
        item(SalePrice=-99),
        item(SalePrice="咨询"),
        *(
            item("爱奇艺黄金会员 月卡 " + word)
            for word in ("公告", "注意事项", "教程", "广告")
        ),
    )
    [(_, offer)] = parse(item(Gid=None, GoodsNo="B-2", SalePrice="2.675", StockPrice=1))
    assert (offer["price_cents"], offer["merchant_key"]) == (268, "kkam:B-2")
    assert parse(item(SalePrice=888, FaceValue=888))


@pytest.mark.parametrize("sold", ["售罄", "缺货", "无货"])
def test_explicit_sold_out_titles_override_numerical_fields(sold):
    [(_, offer)] = parse(
        item("腾讯视频超级会员 单月 " + sold, StockCount=300, IsHave=1)
    )
    assert offer["stock_status"] == "out_of_stock"


@pytest.mark.parametrize(
    "extra",
    ["12个月", "两个月", "多月", "连续包月", "白金", "钻石", "月卡×3", "自动续费"],
)
def test_other_editions_and_terms_not_ranked(extra):
    [(_, offer)] = parse(item("腾讯视频超级会员 月卡 " + extra))
    assert offer["risk_flags"] == ["nonstandard"] and offer["duration_days"] is None


@pytest.mark.parametrize(
    "term",
    [
        "小时",
        "分钟",
        "单日",
        "1日",
        "按次",
        "单次",
        "天卡",
        "日卡",
        "代下",
        "解析",
        "1天",
    ],
)
def test_short_or_single_use_overrides_monthly_title(term):
    [(_, offer)] = parse(item(f"百度网盘超级会员 月卡 {term}", SalePrice="0.45"))
    assert offer["product_key"] == "baidu-svip"
    assert offer["duration_days"] is None and "nonstandard" in offer["risk_flags"]


def test_reclassified_gid_replaces_only_its_old_exact_quote(client, monkeypatch):
    monkeypatch.setattr(settings, "kkam_url", URL)
    monkeypatch.setattr(settings, "collector_enabled", True)
    t = 1800000000
    monkeypatch.setattr("app.catalog.routes.now", lambda: t)
    [(_, short)] = parse(item("百度网盘超级会员 月卡 1日", SalePrice="0.45"))
    [(_, monthly)] = parse(item("百度网盘超级会员 30天 卡密", Gid=2, SalePrice=20))
    # Seed a previously exact offer with the same Gid. A misleading 1日 title
    # is now detected even when the upstream metadata claims 30 days.
    legacy = dict(
        short,
        title="百度网盘超级会员 月卡",
        duration_days=30,
        risk_flags=[],
        source_url=None,
    )
    with engine.begin() as db:
        sync(db)
        source = db.execute(select(sources).where(sources.c.key == "kkam")).one()
        ingest(db, source, [("quote", dict(monthly, price_cents=1900))], t - 86400)
        ingest(db, source, [("quote", legacy), ("quote", monthly)], t - 1)
        assert min(q.total_cents for q in rankable(db.execute(select(quotes)), t)) == 45
        ingest(db, source, [("quote", short)], t)
        rows = {q.merchant_key: q for q in db.execute(select(quotes))}
        assert rows["kkam:1"].spec_match == "nonstandard"
        assert rows["kkam:2"].spec_match == "exact"
        stats = spu_daily_stats.c
        assert db.scalars(select(stats.lowest_cents).order_by(stats.date)).all() == [
            1900,
            2000,
        ]
    deals = client.get("/v1/deals", headers=client.admin).json()["items"]
    assert len(deals) == 1 and deals[0]["lowest_cents"] == 2000
    detail = client.get(f"/v1/spu/{deals[0]['id']}", headers=client.admin).json()
    assert [q["total_cents"] for q in detail["quotes"]] == [2000, 45]


def test_kkam_rankable_and_quarantined_rows(client, monkeypatch):
    monkeypatch.setattr(settings, "kkam_url", URL)
    monkeypatch.setattr(settings, "collector_enabled", True)
    records = parse(
        item("腾讯视频会员 单月直充", Gid=1, StockCount=0, State=2),
        item("腾讯视频会员 单月直充", Gid=2, SalePrice=1),  # same-spec outlier
        item("腾讯视频会员 单月 卡密", Gid=3, SalePrice=10),
        item(Gid=4, WarrantyTime=24, WarrantyUnit="小时"),
        item("腾讯视频超级会员 连续包月", Gid=5),
        item("腾讯视频超级会员 月卡 自付首月限新", Gid=6),
        *(
            item("腾讯视频超级会员 月卡 " + word, Gid=i)
            for i, word in enumerate(("共享号", "成品号", "凭据"), 7)
        ),
    )
    assert all(
        offer["source_url"] is None for _, offer in records if offer["credential"]
    )
    with engine.begin() as db:
        sync(db)
        source = db.execute(select(sources).where(sources.c.key == "kkam")).one()
        ingest(db, source, records, 1800000000)
        rows = {r.merchant_key: r for r in db.execute(select(quotes))}
        assert len(rows) == 6
        assert "below_median" in rows["kkam:2"].risk_flags
        assert "short_warranty" in rows["kkam:4"].risk_flags
        assert "nonstandard" in rows["kkam:5"].risk_flags
        assert "bait" in rows["kkam:6"].risk_flags
        assert sorted(q.total_cents for q in rankable(rows.values(), 1800000000)) == [
            1000,
            2500,
        ]
        assert db.scalar(select(spu_daily_stats.c.lowest_cents)) == 1000
        rejected = db.execute(
            select(raw_offers).where(raw_offers.c.normalize_status == "rejected")
        ).all()
        assert len(rejected) == 3
        assert all(
            r.raw_id is None
            and r.raw_payload["title"] == r.raw_title
            and r.raw_payload["rule_risk_level"] == "red"
            and "source_url" not in r.raw_payload
            for r in rejected
        )
