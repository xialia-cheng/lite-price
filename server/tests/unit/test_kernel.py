from dataclasses import replace
from decimal import Decimal

import pytest

from app.pricing.kernel import (
    TTL_SECONDS,
    Quote,
    daily_cents,
    filter_rankable,
    relay,
    statistics,
    total_cents,
)


def test_money():
    assert total_cents(100, 5, 10) == 115
    assert total_cents(100, None) == 100
    assert daily_cents(101, 2) == 51
    assert daily_cents(30, None) is daily_cents(30, 0) is None
    with pytest.raises(ValueError):
        total_cents(-1)
    assert TTL_SECONDS == {
        "relay": 10800,
        "virtual": 86400,
        "open_data": 172800,
        "official": 604800,
    }


def test_rates():
    r = relay(2, 0, 3, 4, 0.5)
    assert (
        r.effective_ratio,
        r.input_cny_per_m,
        r.output_cny_per_m,
        r.cache_cny_per_m,
    ) == (2, 12, 48, 6)
    assert relay(1, 0.12345, 1, 1).effective_ratio == Decimal(".1235")
    bad = relay(2, 1, 37.5, 1)
    assert not bad.rankable and bad.input_cny_per_m is None
    r = relay(7.3, 1, 1, 1)
    assert not r.curated_eligible and not r.recharge_verified
    for mainstream, t in [(True, 0.1), (False, 0.05)]:
        assert relay(t, 1, 1, 1, mainstream=mainstream).rankable
        assert not relay(t - 0.00001, 1, 1, 1, mainstream=mainstream).rankable
    for k in ["self_operated", "sponsored"]:
        assert not relay(1, 1, 1, 1, **{k: True}).rankable


def test_stats():
    now = 1800000000
    q = Quote(100, now + 1, "in_stock", "exact")
    excluded = [
        replace(q, **{k: True})
        for k in ("is_bait", "is_outlier", "sponsored", "self_operated")
    ]
    excluded += [
        replace(q, risk_flags={flag})
        for flag in ("credential", "short_warranty", "shared", "bait", "nonstandard")
    ]
    excluded += [
        replace(q, stock_status="unknown"),
        replace(q, stock_status="out_of_stock"),
        replace(q, spec_match="variant"),
        replace(q, is_standard=False),
        replace(q, ttl_expires_at=now),
        replace(q, risk_level="high"),
    ]
    assert not filter_rankable(excluded, now)
    assert statistics([], now)["lowest_cents"] is None
    old = now - 30 * 86400
    s = statistics(
        [q, replace(q, total_cents=103), *excluded],
        now,
        [(old, 1), (now - 86400, 10), (now, 15), (now, 100)],
    )
    assert s == {
        "lowest_cents": 100,
        "channel_count": 2,
        "median_cents": 102,
        "insufficient": True,
        "usual_cents": 13,
        "low_30d_cents": 10,
        "historical_low_cents": 1,
        "historical_low_at": old,
    }
    assert not statistics([q] * 3, now)["insufficient"]


def test_trust_and_guard_boundaries():
    from app.pricing.kernel import price_flags

    quote = Quote(100, 1, "in_stock", "exact")
    other = [
        replace(quote, trust_tier=tier, total_cents=1)
        for tier in ("T3", "T4", "T5", "T6")
    ]
    other.append(replace(quote, trust_tier="T1", price_type="reference"))
    guest = replace(quote, price_type="guest_display")
    t1 = replace(quote, trust_tier="T1")
    assert filter_rankable([*other, t1, guest], 0) == [t1, guest]
    assert not price_flags(3000, 10000)
    assert price_flags(2999, 10000) == {"below_anchor"}
    assert price_flags(7000, peers=[9900, 10100]) == {"below_median"}
    assert not price_flags(7001, peers=[10000, 10001])
    assert not price_flags(0, peers=[0])
