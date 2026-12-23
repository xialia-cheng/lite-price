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
            # Switching from HTML / a legacy card endpoint to a per-host
            # collector must not count its old, still-fresh quote twice.
            s.key.not_in(MIGRATED_HTML_KEYS),
            s.last_error.is_distinct_from("probe_unavailable"),
            (s.enabled == 1)
            | (
                s.key.not_in(("acg_faka", "dujiao_next"))
                & ~s.key.startswith("new_api_", autoescape=True)
                & ~s.key.startswith("sub2api_", autoescape=True)
            ),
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
                # KR won anchors only where the user approved the regional
                # official price as benchmark (ChatGPT/Netflix); other KRW
                # references (e.g. Apple Music KR) stay non-anchor.
                (p.currency == "KRW")
                & p.product_key.in_(
                    ("chatgpt-go", "chatgpt-plus", "netflix-standard", "netflix-premium")
                )
                & (p.fx_date > cutoff)
                & (p.fx_date <= t),
            ),
        )
    )
