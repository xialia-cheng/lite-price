"""A dated USD/CNY reference. Never substitute a relay recharge ratio for FX."""

from decimal import Decimal

from sqlalchemy import select, update

from app.catalog.registry import meta, set_meta
from app.core.schema import official_prices, sources
from app.pricing.kernel import TTL_SECONDS, rounded, trusted


def latest(db, t):
    date = int(meta(db, "usd_cny_date", 0))
    rate = meta(db, "usd_cny_rate")
    if rate and t - TTL_SECONDS["official"] < date <= t:
        return Decimal(rate), date
    return None, None


def convert(db, row, t, *, fx=None):
    cents, rate, date = None, None, None
    if row["currency"] == "CNY":
        cents = row["price_minor"]
    elif row["currency"] == "USD":
        rate, date = latest(db, t) if fx is None else fx
        if rate is not None:
            # Do not lose sub-cent model input prices by rounding the USD leg.
            per_m = row.get("input_per_m")
            minor = (
                Decimal(str(per_m)) * 100 if per_m is not None else row["price_minor"]
            )
            cents = rounded(minor * rate)
    return {
        "price_cny_cents": cents,
        "fx_rate": rate,
        "fx_date": date,
        "is_estimated": rate is not None,
    }


def save_rate(db, observed, row, t):
    date, rate = row["date"], row["rate"]
    if not rate.is_finite() or rate <= 0 or not t - TTL_SECONDS["official"] < date <= t:
        raise ValueError("Invalid or stale exchange rate")
    # An operator may have downgraded the feed while the HTTP request was in flight.
    current = db.execute(select(sources).where(sources.c.id == observed.id)).one()
    if not all(
        trusted(src) and src.price_type == "official" for src in (observed, current)
    ):
        set_meta(db, "reference_usd_cny_rate", rate)
        set_meta(db, "reference_usd_cny_date", date)
        return
    if date < int(meta(db, "usd_cny_date", 0)):
        raise ValueError("Exchange rate date regressed")
    set_meta(db, "usd_cny_rate", rate)
    set_meta(db, "usd_cny_date", date)
    # A USD catalog may have arrived before the first exchange rate of the day.
    c = official_prices.c
    prices = (
        db.execute(select(official_prices).where(c.currency == "USD")).mappings().all()
    )
    for price in prices:
        db.execute(
            update(official_prices)
            .where(c.id == price["id"])
            .values(**convert(db, price, t, fx=(rate, date)))
        )
