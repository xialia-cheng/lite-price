"""Pure pricing. Monetary inputs are CNY cents except for relay rates."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from statistics import median
from zoneinfo import ZoneInfo

RANK_TIERS = ("T1", "T2")
RANK_PRICE_TYPES = ("official", "guest_display")

TTL_SECONDS = {
    "relay": 10800,
    "virtual": 86400,
    "open_data": 172800,
    "official": 604800,
}


def rounded(value):
    return int(Decimal(value).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def total_cents(
    price_cents: int, fee_cents: int | None = 0, shipping_cents: int | None = 0
):
    parts = (price_cents, fee_cents or 0, shipping_cents or 0)
    if min(parts) < 0:
        raise ValueError("negative price")
    return sum(parts)


def daily_cents(total: int, warranty_days: int | None):
    return (
        rounded(Decimal(total) / warranty_days)
        if warranty_days and warranty_days > 0
        else None
    )


@dataclass(frozen=True)
class Relay:
    effective_ratio: Decimal
    recharge_verified: bool
    input_cny_per_m: Decimal | None
    output_cny_per_m: Decimal | None
    cache_cny_per_m: Decimal | None
    rankable: bool

    @property
    def curated_eligible(self):
        return self.rankable and self.recharge_verified


def relay(
    recharge_price,
    group_ratio,
    model_ratio,
    completion_ratio,
    cache_ratio=None,
    *,
    mainstream=True,
    sponsored=False,
    self_operated=False,
):
    recharge, group, model, completion = [
        Decimal(str(v))
        for v in (recharge_price, group_ratio, model_ratio, completion_ratio)
    ]
    cache = Decimal(str(cache_ratio)) if cache_ratio is not None else None
    if min(recharge, group, model, completion, cache or 0) < 0:
        raise ValueError("negative ratio")
    effective = recharge * (group or 1)
    valid = model != Decimal("37.5")
    price = model * 2 * effective if valid else None
    threshold = Decimal("0.1" if mainstream else "0.05")

    def rate(v):
        return v.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

    return Relay(
        rate(effective),
        recharge != Decimal("7.3"),
        rate(price) if valid else None,
        rate(price * completion) if valid else None,
        rate(price * cache) if valid and cache is not None else None,
        valid and effective >= threshold and not sponsored and not self_operated,
    )


@dataclass(frozen=True)
class Quote:
    total_cents: int
    ttl_expires_at: int
    stock_status: str
    spec_match: str
    risk_flags: frozenset[str] = frozenset()
    sponsored: bool = False
    self_operated: bool = False
    is_outlier: bool = False
    is_standard: bool = True
    risk_level: str = "normal"
    is_bait: bool = False
    trust_tier: str = "T2"
    price_type: str = "official"
    tier: str | None = None


def trusted(row):
    return row.trust_tier in RANK_TIERS and row.price_type in RANK_PRICE_TYPES


def price_flags(total, anchor=None, peers=()):
    """Strictly below 30% of anchor or at least 30% below the peer median."""
    flags = set()
    if anchor is not None and total * 10 < anchor * 3:
        flags.add("below_anchor")
    if peers:
        mid = median(map(Decimal, peers))
        if mid > 0 and total * 10 <= mid * 7:
            flags.add("below_median")
    return flags


def filter_rankable(quotes, now, *, tier1_only=False):
    excluded = {
        "credential",
        "shared",
        "short_warranty",
        "bait",
        "nonstandard",
        "self_pay",
        "first_month",
        "below_anchor",
        "below_median",
        "outlier",
        "reference",
    }
    return [
        q
        for q in quotes
        if (not tier1_only or q.tier == "tier1")
        and trusted(q)
        and q.stock_status == "in_stock"
        and q.spec_match == "exact"
        and q.is_standard
        and q.risk_level == "normal"
        and now < q.ttl_expires_at
        and not (
            q.is_outlier
            or q.is_bait
            or q.sponsored
            or q.self_operated
            or excluded.intersection(q.risk_flags)
        )
    ]


def middle(values):
    return rounded(median(map(Decimal, values))) if values else None


def statistics(quotes, now, history=()):
    """History consists of eligible (recorded_at, total_cents) observations."""
    prices = [q.total_cents for q in filter_rankable(quotes, now)]
    today = datetime.fromtimestamp(now, ZoneInfo("Asia/Shanghai"))
    start = (today - timedelta(days=29)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    daily = {}
    observations = [(price, t) for t, price in history if t <= now]
    for price, t in observations:
        if t >= start.timestamp():
            day = datetime.fromtimestamp(t, today.tzinfo).date()
            daily[day] = min(price, daily.get(day, price))
    low, at = min(observations, default=(None, None))
    return {
        "lowest_cents": min(prices, default=None),
        "channel_count": len(prices),
        "median_cents": middle(prices),
        "insufficient": len(prices) < 3,
        "usual_cents": middle(daily.values()),
        "low_30d_cents": min(daily.values(), default=None),
        "historical_low_cents": low,
        "historical_low_at": at,
    }
