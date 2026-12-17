"""Dated CNY references. Never use a recharge ratio, guessed rate or price."""

from decimal import Decimal, InvalidOperation

from sqlalchemy import select, update

from app.core.schema import official_prices, sources
from app.pricing.kernel import TTL_SECONDS, rounded, trusted

# Major -> smallest quoted denomination. In particular KRW has no cent leg.
MINOR_DIGITS = {"CNY": 2, "USD": 2, "KRW": 0}


def to_minor(amount: Decimal, currency: str) -> int:
    minor = amount.scaleb(MINOR_DIGITS[currency])
    if not minor.is_finite() or minor < 0 or minor != minor.to_integral_value():
        raise ValueError("Invalid minor units")
    return int(minor)


def to_cny_minor(minor, currency, rate):
    """rate is CNY per *major* unit. Round only the final CNY cent."""
    amount = Decimal(str(minor))
    if currency == "KRW" and amount != amount.to_integral_value():
        raise ValueError("Fractional won")
    return rounded(amount.scaleb(2 - MINOR_DIGITS[currency]) * rate)


def latest(db, t, currency="USD"):
    # Registry imports the first-party parsers, which share to_minor().
    from app.catalog.registry import meta

    if currency not in ("USD", "KRW"):
        return None, None
    prefix = currency.lower() + "_cny_"
    try:
        date = int(meta(db, prefix + "date", 0))
        rate = Decimal(meta(db, prefix + "rate", "0"))
    except (InvalidOperation, ValueError):
        return None, None
    # Frankfurter publishes working days only. Keep the original observation
    # date through weekends/holidays and never extend the seven-day TTL.
    if rate.is_finite() and rate > 0 and t - TTL_SECONDS["official"] < date <= t:
        return rate, date
    return None, None


def convert(db, row, t, *, fx=None):
    cents, rate, date = None, None, None
    currency = row["currency"]
    if currency == "CNY":
        cents = row["price_minor"]
    elif currency in ("USD", "KRW"):
        rate, date = latest(db, t, currency) if fx is None else fx
        if rate is not None:
            # Do not lose sub-cent model input prices by rounding the USD leg.
            per_m = row.get("input_per_m") if currency == "USD" else None
            minor = (
                Decimal(str(per_m)) * 100 if per_m is not None else row["price_minor"]
            )
            cents = to_cny_minor(minor, currency, rate)
    return {
        "price_cny_cents": cents,
        "fx_rate": rate,
        "fx_date": date,
        "is_estimated": rate is not None,
    }


def save_rate(db, observed, row, t):
    """Write a same-date USD cross; an omitted leg never refreshes its clock."""
    from app.catalog.registry import meta, set_meta

    date = row["date"]
    if not t - TTL_SECONDS["official"] < date <= t:
        raise ValueError("Invalid or stale exchange rate")
    current = db.execute(select(sources).where(sources.c.id == observed.id)).one()
    # An operator may have downgraded the feed while the HTTP request was in flight.
    verified = all(
        trusted(src) and src.price_type == "official" for src in (observed, current)
    )
    rates = {"USD": row["rate"], "KRW": row.get("krw_rate")}
    if rates["USD"] is None:
        # A publication gap is not a zero rate. Only a live, trusted snapshot
        # can bridge it. Do not rewrite dates or backfill an invented cross.
        if not verified or latest(db, t)[0] is None:
            raise ValueError("Missing exchange rate")
        return
    for currency, rate in rates.items():
        if rate is None:
            continue
        if not rate.is_finite() or rate <= 0:
            raise ValueError("Invalid exchange rate")
        prefix = ("" if verified else "reference_") + currency.lower() + "_cny_"
        if date < int(meta(db, prefix + "date", 0)):
            raise ValueError("Exchange rate date regressed")
        set_meta(db, prefix + "rate", rate)
        set_meta(db, prefix + "date", date)
        if not verified:
            continue
        # A catalog may have arrived before the first exchange rate of the day.
        c = official_prices.c
        prices = db.execute(select(official_prices).where(c.currency == currency))
        for price in prices.mappings().all():
            db.execute(
                update(official_prices)
                .where(c.id == price["id"])
                .values(**convert(db, price, t, fx=(rate, date)))
            )
