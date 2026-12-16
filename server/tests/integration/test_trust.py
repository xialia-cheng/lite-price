"""Synthetic observations only. The public endpoints exercise the same policy as ingest."""

from datetime import datetime

import pytest
from sqlalchemy import insert, select, update

from app.catalog import query
from app.catalog.registry import PRODUCTS
from app.collectors.adapters import relay_prices
from app.core.db import engine
from app.core.schema import (
    official_prices,
    price_history,
    quotes,
    relay_quotes,
    sources,
    spu_daily_stats,
)
from app.core.security import now
from app.normalize.pipeline import ZONE, ingest
from app.pricing.kernel import TTL_SECONDS


@pytest.fixture
def feeds(client, monkeypatch):
    # Independent publishers for the same whitelisted product. The last one
    # demonstrates that reference prices stay ineligible even from a T2 feed.
    modes = [
        ("T1", "official"),
        ("T2", "guest_display"),
        ("T3", "official"),
        ("T4", "reference"),
        ("T5", "guest_display"),
        ("T2", "reference"),
    ]
    result = []
    with engine.begin() as db:
        for idx, (tier, kind) in enumerate(modes):
            key = f"mock{idx}"
            result.append(
                db.execute(
                    insert(sources)
                    .values(
                        key=key,
                        type="open_data",
                        name=key,
                        base_url="https://example.invalid",
                        health="healthy",
                        schedule_tier="A",
                        enabled=1,
                        trust_tier=tier,
                        price_type=kind,
                    )
                    .returning(*sources.c)
                ).one()
            )
    product = next(p for p in PRODUCTS if p["id"] == 1)
    monkeypatch.setitem(
        product,
        "bindings",
        [
            *product["bindings"],
            *[{"source": src.key, "product_key": product["key"]} for src in result],
        ],
    )
    return result


def offer(price, merchant, **extra):
    return "quote", {
        "title": "ChatGPT Plus 月卡",
        "product_key": "chatgpt-plus",
        "price_cents": price,
        "source_url": "https://example.invalid/buy",
        "merchant_key": merchant,
        "stock_status": "in_stock",
        "duration_days": 30,
        **extra,
    }


def official(price, product="chatgpt-plus", channel="official"):
    return "official", {
        "product_key": product,
        "channel": channel,
        "region": "CN",
        "currency": "CNY",
        "price_minor": price,
    }


def get(client, path):
    result = client.get("/v1/" + path, headers=client.admin)
    assert result.status_code == 200, result.text
    return result.json()


def test_mixed_tiers_and_expires(client, feeds):
    t = now()
    with engine.begin() as db:
        for src, price in zip(feeds, (10000, 9000, 1, 2, 3, 4), strict=True):
            # An external payload cannot promote itself.
            ingest(db, src, [offer(price, src.key, trust_tier="T1")], t)
        assert set(
            db.scalars(
                select(quotes.c.source_id).where(quotes.c.source_url.is_not(None))
            )
        ) == {feeds[0].id, feeds[1].id}
        assert db.scalars(
            select(price_history.c.total_cents).order_by(price_history.c.id)
        ).all() == [10000, 9000]
        day = db.execute(select(spu_daily_stats)).one()
        assert (
            day.lowest_cents,
            day.avg_cents,
            day.median_cents,
            day.channel_count,
        ) == (9000, 9500, 9500, 2)

    detail = get(client, "spu/1")
    assert detail["deal"]["channel_count"] == 2
    assert detail["deal"]["historical_low_cents"] == 9000
    assert get(client, "deals")["items"][0]["lowest_cents"] == 9000
    assert get(client, "deals?budget_max_cents=10")["items"] == []
    assert get(client, "spu/1/history")["points"][0]["avg_cents"] == 9500
    assert len(detail["quotes"]) == len(feeds)
    assert [r["total_cents"] for r in detail["quotes"]] == [9000, 10000, 1, 2, 3, 4]
    by_source = {r["source_name"]: r for r in detail["quotes"]}
    for src in feeds:
        row = by_source[src.name]
        assert (row["trust_tier"], row["price_type"]) == (
            src.trust_tier,
            src.price_type,
        )
        if src in feeds[2:]:
            assert row["degraded"] and "reference" in row["risk_flags"]
            assert row["source_url"] is None
        else:
            assert row["source_url"]
    assert (
        client.post(
            "/v1/favorites",
            headers=client.admin,
            json={"target_type": "spu", "target_id": "1", "target_price_cents": None},
        ).status_code
        == 200
    )
    assert get(client, "favorites/changes")["items"][0]["current_cents"] == 9000
    with engine.begin() as db:
        db.execute(
            update(sources).where(sources.c.id == feeds[1].id).values(trust_tier="T5")
        )
        db.execute(
            update(quotes)
            .where(quotes.c.source_id == feeds[0].id)
            .values(ttl_expires_at=t)
        )
    assert get(client, "deals")["items"] == []
    assert get(client, "favorites/changes")["items"][0]["current_cents"] is None
    after = get(client, "spu/1")["quotes"]
    assert {r["source_name"] for r in after if r["source_url"]} == {feeds[0].name}


@pytest.mark.parametrize("policy", [{"trust_tier": "T3"}, {"price_type": "reference"}])
def test_downgrade_in_flight_cannot_store_purchase_link(feeds, policy):
    observed = feeds[0]
    with engine.begin() as db:
        db.execute(update(sources).where(sources.c.id == observed.id).values(**policy))
        ingest(db, observed, [offer(999, "shop")], now())
        row = db.execute(select(quotes)).one()
        assert row.source_url is None
        assert not db.execute(select(price_history)).first()


def test_detail_uses_deal_eligibility_total_and_stable_ties(client, feeds):
    t = now()
    cases = [
        ("sold", 1, {"stock_status": "out_of_stock"}),
        ("promo", 2, {"sponsored": True}),
        ("variant", 3, {"spec_match": "variant"}),
        ("expired", 4, {"source_timestamp": t - TTL_SECONDS["open_data"]}),
        ("outlier", 5, {"is_outlier": True}),
        ("bait", 6, {"is_bait": True}),
        ("fee", 9000, {"fee_cents": 900, "shipping_cents": 200}),
        ("unknown", 10000, {"delivery": "unknown"}),
        ("first", 10000, {}),
        ("second", 10000, {}),
    ]
    records = [
        offer(price, name, merchant_name=name, **{"delivery": "direct", **options})
        for name, price, options in cases
    ]
    with engine.begin() as db:
        ingest(db, feeds[0], records, t)
    detail = get(client, "spu/1")
    rows = detail["quotes"]
    deal = get(client, "deals")["items"][0]
    assert (
        rows[0]["total_cents"]
        == detail["deal"]["lowest_cents"]
        == deal["lowest_cents"]
        == 10000
    )
    assert [r["merchant_name"] for r in rows[:4]] == [
        "first",
        "second",
        "unknown",
        "fee",
    ]
    assert rows[2]["degraded"] is False
    assert [r["total_cents"] for r in rows[4:]] == list(range(1, 7))

    # Old links must disappear immediately, before the next daily collection.
    with engine.begin() as db:
        db.execute(
            update(sources)
            .where(sources.c.id == feeds[0].id)
            .values(price_type="reference")
        )
        p = query.product(db, 1)
        assert all(q.source_url is None for q in query.offers(db, p, t))
    assert all(q["source_url"] is None for q in get(client, "spu/1")["quotes"])


@pytest.mark.parametrize("reverse", [True, False])
def test_order_independent_guards(feeds, reverse):
    t = now()
    records = [
        offer(2999, "floor"),
        offer(7000, "seven"),
        offer(9900, "first"),
        offer(10100, "second"),
        offer(100, "self", title="ChatGPT Plus 月卡 自 付"),
        offer(100, "intro", coupon_note="首月限新"),
        offer(100000, "sponsored", sponsored=True),
        offer(3000, "other-spec", delivery="卡密"),
    ]
    if reverse:
        records.reverse()
    with engine.begin() as db:
        ingest(db, feeds[0], [official(10000)], t)
        ingest(db, feeds[1], records, t)
        rows = {q.merchant_key: q for q in db.execute(select(quotes))}
        assert "below_anchor" in rows["floor"].risk_flags
        assert "below_median" in rows["seven"].risk_flags
        assert rows["floor"].is_outlier and rows["seven"].is_outlier
        assert not rows["other-spec"].is_outlier
        assert {"bait", "self_pay"} <= set(rows["self"].risk_flags)
        assert {"bait", "first_month"} <= set(rows["intro"].risk_flags)
        assert sorted(db.scalars(select(price_history.c.total_cents))) == [
            3000,
            9900,
            10100,
        ]
        assert db.scalar(select(spu_daily_stats.c.channel_count)) == 3


def test_late_anchor_rechecks_current_observation_across_midnight(feeds):
    midnight = int(datetime(2026, 12, 14, tzinfo=ZONE).timestamp())
    with engine.begin() as db:
        ingest(db, feeds[1], [offer(1500, "shop")], midnight - 60)
        assert db.scalar(select(spu_daily_stats.c.lowest_cents)) == 1500
        ingest(db, feeds[3], [official(10000)], midnight)
        assert not db.scalar(select(quotes.c.is_outlier))
        ingest(db, feeds[0], [official(10000)], midnight + 60)
        assert db.scalar(select(quotes.c.is_outlier))
        assert not query.history_rows(db, 1)
        # Same body fetched again must not bypass the new guard.
        ingest(db, feeds[1], [offer(1500, "shop")], midnight + 120, unchanged=True)
        assert not query.history_rows(db, 1)
        # A revoked baseline must not permanently quarantine the legitimate price.
        ingest(db, feeds[1], [offer(9000, "shop")], midnight + 180)
        assert not db.scalar(select(quotes.c.is_outlier))
        assert db.scalar(select(spu_daily_stats.c.lowest_cents)) == 9000


def test_relay_trust_and_official_discount(client, feeds):
    t = now()
    with engine.begin() as db:
        for n, src in enumerate(feeds):
            data = list(
                relay_prices(
                    {"price": 2 if n < 2 else 0.25},
                    {"data": [{"model_name": "gpt-4o", "model_ratio": 2}]},
                )
            )
            if n == 0 or n >= 2:
                data.append(official(1000 if n == 0 else 1, "gpt-4o", "api"))
            ingest(db, src, data, t)
        assert db.scalars(
            select(relay_quotes.c.rankable).order_by(relay_quotes.c.id)
        ).all() == [1, 1, 0, 0, 0, 0]
        # Even a stale denominator or legacy rankable bit cannot override policy.
        db.execute(update(relay_quotes).values(rankable=True))

    ranking = get(client, "relay/models/gpt-4o")
    assert ranking["official_input_cents"] == 1000
    assert [s["trust_tier"] for s in ranking["sites"]] == ["T1", "T2"]
    assert len(get(client, "relay/sites?view=lowest")["items"]) == 2
    assert get(client, f"relay/sites/{feeds[3].id}")["site"]["trust_tier"] == "T4"
    rates = client.post(
        "/v1/relay/calc",
        headers=client.admin,
        json={"recharge_price": 2, "group_ratio": 1, "model_key": "gpt-4o"},
    ).json()["rates"]
    assert len(rates) == 2 and all(r["official_discount"] == 0.8 for r in rates)
    with engine.begin() as db:
        db.execute(
            update(official_prices)
            .where(official_prices.c.source_id == feeds[0].id)
            .values(currency="USD", fx_date=t - TTL_SECONDS["official"])
        )
        assert query.official(db, "gpt-4o", t) is None


def test_unknown_delivery_cannot_split_peer_median(feeds):
    from app.normalize.pipeline import digest

    t = now()
    with engine.begin() as db:
        ingest(db, feeds[0], [offer(10000, "a"), offer(10000, "b")], t)
        # Reproduce a pre-0003 quote keyed with a literal "unknown".
        spec = next(p["spec"] for p in PRODUCTS if p["id"] == 1)
        db.execute(
            update(quotes)
            .where(quotes.c.merchant_key == "a")
            .values(spec_fingerprint=digest([spec, "exact", "unknown"]))
        )
        ingest(db, feeds[0], [offer(5500, "c", delivery="unknown")], t)
        assert "below_median" in db.scalar(
            select(quotes.c.risk_flags).where(quotes.c.merchant_key == "c")
        )
        ingest(db, feeds[0], [offer(10000, "a", delivery="unknown")], t)
        assert len(db.execute(select(quotes)).all()) == 3
        day = db.execute(select(spu_daily_stats)).one()
        assert (day.lowest_cents, day.channel_count) == (10000, 2)


def test_late_anchor_preserves_later_valid_quote_on_same_day(feeds):
    midnight = int(datetime(2026, 12, 14, tzinfo=ZONE).timestamp())
    with engine.begin() as db:
        ingest(db, feeds[1], [offer(1500, "shop", delivery="x")], midnight - 3600)
        ingest(db, feeds[0], [offer(9000, "other", delivery="y")], midnight - 600)
        ingest(db, feeds[0], [official(10000)], midnight + 60)
        day = db.execute(
            select(spu_daily_stats).where(spu_daily_stats.c.date == "2026-12-13")
        ).one()
        assert (day.lowest_cents, day.avg_cents, day.channel_count) == (9000, 9000, 1)


def test_unknown_delivery_degrades_guest_display_but_not_healthy_official(
    client, feeds
):
    t = now()
    with engine.begin() as db:
        ingest(
            db,
            feeds[0],
            [
                offer(
                    10000,
                    "official_unknown",
                    merchant_name="official_unknown",
                    delivery="unknown",
                )
            ],
            t,
        )
        ingest(
            db,
            feeds[1],
            [
                offer(
                    10500,
                    "guest_unknown",
                    merchant_name="guest_unknown",
                    delivery="unknown",
                )
            ],
            t,
        )
    by_merchant = {r["merchant_name"]: r for r in get(client, "spu/1")["quotes"]}
    assert by_merchant["official_unknown"]["degraded"] is False
    assert by_merchant["guest_unknown"]["degraded"] is True


@pytest.mark.parametrize(
    "url",
    [
        None,
        "",
        "http://example.invalid/buy",
        "HTTPS://example.invalid/buy",
        "https:///missing",
        "https://@example.invalid",
        "https://u:p@example.invalid",
        "https://:443/path",
        "https://example.invalid:65536",
        "https://example.invalid:bad",
        "https://example.invalid/a b",
        "https://bad_host.invalid/",
        "https://[broken",
        "https://[v1.example]/",
        "https://[v1.foo.bar:xyz]/",
        "https://example.invalid/%gg",
        "https://example.invalid/\x99",
        "https://example.invalid\\shop",
        "https://example.invalid#f#g",
    ],
)
def test_malformed_purchase_links_are_not_ranked(url):
    assert not query._valid_link(url)


def test_card_summary_and_detail_use_one_linked_winner(client, feeds, monkeypatch):
    t = now()
    monkeypatch.setattr("app.catalog.routes.now", lambda: t)
    with engine.begin() as db:
        ingest(
            db,
            feeds[0],
            [
                offer(995, "hidden", source_url=None),
                offer(996, "userinfo", source_url="https://u:p@example.invalid"),
                offer(997, "blank", source_url="https:///buy"),
                offer(998, "blocked", risk_flags=["ACCOUNT"]),
                offer(999, "flag", risk_flags=["high_risk"]),
                offer(990, "sold", stock_status="out_of_stock"),
                offer(1000, "unknown", delivery="unknown", warranty_days=31),
                offer(
                    1000,
                    "best",
                    delivery="cdk",
                    warranty_days=30,
                    source_timestamp=t - 61,
                ),
                offer(1000, "tie", delivery="direct", warranty_days=29),
                offer(1001, "other", delivery="cdk", warranty_days=14),
            ],
            t,
        )
    detail = get(client, "spu/1")
    [card] = get(client, "deals")["items"]
    assert card == detail["deal"]
    assert card["lowest_cents"] == detail["quotes"][0]["total_cents"] == 1000
    assert card["median_cents"] == 1000 and card["channel_count"] == 4
    assert card["verified_at"] == t - 61 and card["warranty_days"] == 30
    assert card["delivery_type"] == "cdk" and card["quote_label"] == "官方基准"
    assert card["daily_ratio"] == detail["history"]["daily_ratio"] == 1 / 30
    assert card["has_link_offer"] and card["contains_observation"]
    assert not card["reference_only"]
    assert all(
        q["source_url"] is None
        for q in detail["quotes"]
        if 995 <= q["total_cents"] < 1000
    )
    assert get(client, "deals?budget_max_cents=999")["items"] == []
    assert all(d["id"] != 1 for d in get(client, "deals?section=high_risk")["items"])


def test_card_freshness_label_and_health_are_not_price_filters(
    client, feeds, monkeypatch
):
    t = now()
    monkeypatch.setattr("app.catalog.routes.now", lambda: t)
    src = feeds[1]
    with engine.begin() as db:
        ingest(db, src, [offer(990, "guest", delivery="unknown")], t)

    def check(label, reference):
        [card] = get(client, "deals")["items"]
        detail = get(client, "spu/1")
        assert detail["deal"] == card
        assert card["has_link_offer"] and not card["contains_observation"]
        assert card["quote_label"] == label
        assert card["reference_only"] is detail["quotes"][0]["degraded"] is reference
        assert card["daily_ratio"] == (None if reference else 1 / 30)

    check("游客参考", True)
    with engine.begin() as db:
        db.execute(update(quotes).values(delivery="direct", risk_flags=["ai_reviewed"]))
    check("AI 归并", False)
    with engine.begin() as db:
        db.execute(update(sources).where(sources.c.id == src.id).values(health="down"))
    check("AI 归并", True)
    with engine.begin() as db:
        db.execute(
            update(sources).where(sources.c.id == src.id).values(health="healthy")
        )
        db.execute(update(quotes).values(verified_at=t - 14 * 86400))
    check("AI 归并", True)
    with engine.begin() as db:
        db.execute(update(quotes).values(verified_at=t - 14 * 86400 + 1))
    check("AI 归并", False)


def test_cards_without_a_winner_never_leak_prices(client, feeds):
    with engine.begin() as db:
        ingest(db, feeds[0], [offer(900, "none", source_url=None)], now())
    assert not get(client, "deals")["items"]
    hidden = next(
        d for d in get(client, "deals?section=high_risk")["items"] if d["id"] == 1
    )
    assert (
        hidden["lowest_cents"]
        is hidden["median_cents"]
        is hidden["low_30d_cents"]
        is None
    )
    assert hidden["contains_observation"] and not hidden["has_link_offer"]
    card = get(client, "spu/1")["deal"]
    assert not card["has_link_offer"] and card["contains_observation"]
    assert card["channel_count"] == 0
    for key in (
        "lowest_cents",
        "median_cents",
        "verified_at",
        "warranty_days",
        "delivery_type",
        "quote_label",
    ):
        assert card[key] is None
    high = get(client, "spu/17")["deal"]
    assert not high["has_link_offer"] and high["contains_observation"]
    assert high["daily_ratio"] is None
    assert get(client, "spu/20")["deal"]["daily_ratio"] is None
    with engine.begin() as db:
        db.execute(update(quotes).values(stock_status="out_of_stock"))
    assert all(d["id"] != 1 for d in get(client, "deals?section=high_risk")["items"])
