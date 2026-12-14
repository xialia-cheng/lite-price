"""Shared source policy for collection, statistics and public reads."""

from sqlalchemy import case, func, or_, select

from app.core.schema import official_prices, sources
from app.pricing import kernel


def market_rows(table):
    """A source downgrade applies immediately. An upgrade requires a fresh quote."""
    q = table.c
    s = sources.c
    return select(
        *(c for c in q if c.name not in ("trust_tier", "price_type")),
        # T1..T5 are ordered strings; SQLite's two-argument max is scalar.
        func.max(q.trust_tier, s.trust_tier).label("trust_tier"),
        case(
            (s.price_type == "reference", "reference"),
            else_=q.price_type,
        ).label("price_type"),
        s.attribution,
    ).select_from(table.join(sources))


def anchors(t):
    """Trusted official prices only, with separate observation and FX clocks."""
    p = official_prices.c
    cutoff = t - kernel.TTL_SECONDS["official"]
    return (
        select(p.price_cny_cents)
        .join(sources)
        .where(
            sources.c.trust_tier.in_(kernel.RANK_TIERS),
            sources.c.price_type == "official",
            p.checked_at > cutoff,
            p.checked_at <= t,
            p.price_cny_cents.is_not(None),
            or_(
                p.currency == "CNY",
                (p.currency == "USD") & (p.fx_date > cutoff) & (p.fx_date <= t),
            ),
        )
    )
