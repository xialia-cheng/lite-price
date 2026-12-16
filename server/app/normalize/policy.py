"""Shared source policy for collection, statistics and public reads."""

from sqlalchemy import case, func, or_, select

from app.catalog.registry import MIGRATED_HTML_KEYS
from app.core.schema import official_prices, sources
from app.pricing import kernel


def collection_source(db, observed):
    """Honor a downgrade during the HTTP request; never promote its snapshot."""
    if kernel.trusted(observed):
        current = db.execute(select(sources).where(sources.c.id == observed.id)).one()
        if not kernel.trusted(current):
            return current
    return observed


def market_rows(table):
    """A source downgrade applies immediately. An upgrade requires a fresh quote."""
    q = table.c
    s = sources.c
    # T1..T5 are ordered strings; SQLite's two-argument max is scalar.
    tier = func.max(q.trust_tier, s.trust_tier)
    price_type = case((s.price_type == "reference", "reference"), else_=q.price_type)
    trusted = tier.in_(kernel.RANK_TIERS) & price_type.in_(kernel.RANK_PRICE_TYPES)
    return (
        select(
            *(
                case((trusted, c)).label("source_url") if c.name == "source_url" else c
                for c in q
                if c.name not in ("trust_tier", "price_type")
            ),
            tier.label("trust_tier"),
            price_type.label("price_type"),
            s.attribution,
        )
        .select_from(table.join(sources))
        .where(
            # Do not double-count the previous HTML listing after its ACG switch.
            s.key.not_in(MIGRATED_HTML_KEYS),
            (s.key != "acg_faka") | (s.enabled == 1),
        )
    )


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
