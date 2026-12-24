"""Curated subscription snapshots, never inputs to price ranking or relay calculations."""

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from functools import cache
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select

from app.collectors.official import OFFICIAL_SITES
from app.core.schema import official_prices, sources
from app.pricing import fx

from .registry import DATA, PRODUCTS


class SubscriptionBenchmark(BaseModel):
    key: str
    name: str
    region: Literal["US"]
    currency: Literal["USD"]
    period: Literal["month"]
    price_cents: int = Field(gt=0, strict=True)
    checked_on: date
    source_url: str = Field(pattern=r"^https://")
    note: str


@cache
def subscriptions() -> list[SubscriptionBenchmark]:
    # Derive identity and display name from the existing SPU catalog. Lazy loading
    # keeps this optional, read-only feature out of the startup/collector path.
    files = {p.stem: p for p in (DATA / "benchmarks").glob("*.json")}
    result = []
    for product in PRODUCTS:
        path = files.get(product["key"])
        if path and product["risk_level"] == "normal":
            result.append(
                SubscriptionBenchmark(
                    key=product["key"],
                    name=product["name"],
                    **json.loads(path.read_text()),
                )
            )
    return result


class RegionalBenchmark(BaseModel):
    """A reference, not a buyable quote. Amounts are in major currency units."""

    key: str | None = None
    name: str | None = None
    region: Literal["US", "KR"] | None = None
    currency: Literal["USD", "KRW"] | None = None
    period: Literal["month"] = "month"
    tax_basis: Literal["pre_tax", "fx_included"] | None = None
    original_amount: float | None = None
    cny_equivalent: float | None = None
    fx_rate: float | None = None
    fx_date: int | None = None  # UTC Unix timestamp, the publication date of the rate.
    badge_label: str | None = None
    checked_on: date | None = None
    source_url: str | None = None


def regional_subscriptions(db, t: int) -> list[RegionalBenchmark]:
    # The legacy catalog already supplies documented US monthly snapshots.
    # Do not derive a Korean price from a US amount or create absent regions.
    monthly = {item.key: item for item in subscriptions()}
    rates = {currency: fx.latest(db, t, currency) for currency in ("USD", "KRW")}

    def row(item, region, minor, checked_on, url):
        us = region == "US"
        currency = "USD" if us else "KRW"
        rate, fx_date = rates[currency]
        # ISO minor digits are different: 29000 won is 29000, not 290.00.
        amount = Decimal(minor).scaleb(-fx.MINOR_DIGITS[currency])
        cents = fx.to_cny_minor(minor, currency, rate) if rate is not None else None
        return RegionalBenchmark(
            key=item.key,
            name=item.name,
            region=region,
            currency=currency,
            tax_basis="pre_tax" if us else "fx_included",
            original_amount=float(amount),
            cny_equivalent=float(Decimal(cents).scaleb(-2))
            if cents is not None
            else None,
            fx_rate=float(rate) if rate is not None else None,
            fx_date=fx_date,
            badge_label="官方参考 · 美区 (税前)" if us else "官方参考 · 韩区 (含汇)",
            checked_on=checked_on,
            source_url=url,
        )

    results = [
        row(item, "US", item.price_cents, item.checked_on, item.source_url)
        for item in monthly.values()
    ]
    korean_sites = {k: s for k, s in OFFICIAL_SITES.items() if s.region == "KR"}
    c, src = official_prices.c, sources.c
    prices = db.execute(
        select(c.product_key, c.price_minor, c.checked_at, src.key)
        .join(sources, c.source_id == src.id)
        .where(
            src.key.in_(korean_sites),
            src.trust_tier.in_(("T1", "T2")),
            src.price_type == "official",
            c.channel == "official",
            c.region == "KR",
            c.currency == "KRW",
            c.product_key.in_(monthly),
            c.price_minor > 0,
            c.checked_at.between(1, t),
        )
        .order_by(c.product_key, c.checked_at.desc(), c.id.desc())
    )
    seen = set()
    for product, minor, checked, source in prices:
        if product not in seen:
            seen.add(product)
            checked_on = datetime.fromtimestamp(checked, UTC).date()
            results.append(
                row(monthly[product], "KR", minor, checked_on, korean_sites[source].url)
            )
    return results
