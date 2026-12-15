"""Curated subscription snapshots, never inputs to price ranking or relay calculations."""

import json
from datetime import date
from functools import cache
from typing import Literal

from pydantic import BaseModel, Field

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
