"""Regional reference amounts are never used to manufacture a ranking or FX rate."""

import pytest
from sqlalchemy import insert, select

from app.catalog import routes
from app.catalog.registry import set_meta
from app.core.db import transaction
from app.core.schema import official_prices, sources
from app.pricing.kernel import TTL_SECONDS

DAY = 86400
AT = 1782086400
REF = "/v1/benchmarks/reference"
OLD = "/v1/benchmarks"


def _add(db, source="official_apple_music_kr", **overrides):
    sid = db.scalar(select(sources.c.id).where(sources.c.key == source))
    values = {
        "product_key": "apple-music",
        "source_id": sid,
        "channel": "official",
        "currency": "KRW",
        "region": "KR",
        "price_minor": 29000,  # zero decimal places
        "price_cny_cents": 99999,  # intentionally obsolete cached calculation
        "checked_at": AT - DAY,
        "is_estimated": True,
    }
    db.execute(insert(official_prices).values(**(values | overrides)))


def test_reference_dual_region_uses_minor_units_and_keeps_legacy_contract(
    client, monkeypatch
):
    monkeypatch.setattr(routes, "now", lambda: AT)
    assert client.get(REF).status_code == 401
    legacy = client.get(OLD, headers=client.admin)
    assert legacy.status_code == 200
    assert isinstance(legacy.json(), list)
    assert all(
        (item["region"], item["currency"], item["period"]) == ("US", "USD", "month")
        for item in legacy.json()
    )
    assert all(
        item["region"] == "US" for item in client.get(REF, headers=client.admin).json()
    )
    with transaction() as db:
        _add(db, price_minor=31000, checked_at=AT - 2 * DAY)
        _add(db)
        # Never label token pricing, low-trust aggregates or the wrong
        # storefront as a Korean monthly membership.
        _add(db, channel="api", checked_at=AT, price_minor=100)
        _add(db, source="aiprice", checked_at=AT, price_minor=100)
        _add(db, source="official_apple_music_us", checked_at=AT, price_minor=100)
        _add(db, region="US", checked_at=AT, price_minor=100)
        _add(db, currency="CNY", checked_at=AT, price_minor=100)
        for code, rate in (("usd", "7"), ("krw", "0.005")):
            set_meta(db, code + "_cny_rate", rate)
            set_meta(db, code + "_cny_date", AT - DAY)
    response = client.get(REF, headers=client.admin)
    assert response.status_code == 200
    legacy_after = client.get(OLD, headers=client.admin)
    assert legacy_after.json() == legacy.json()
    assert legacy_after.headers["ETag"] == legacy.headers["ETag"]
    us = next(
        i for i in response.json() if i["key"] == "apple-music" and i["region"] == "US"
    )
    [kr] = [i for i in response.json() if i["region"] == "KR"]
    assert (us["currency"], us["original_amount"], us["cny_equivalent"]) == (
        "USD",
        11.99,
        83.93,
    )
    assert (us["tax_basis"], us["badge_label"]) == ("pre_tax", "官方参考 · 美区 (税前)")
    assert (kr["currency"], kr["original_amount"], kr["cny_equivalent"]) == (
        "KRW",
        29000,
        145,
    )
    assert (kr["tax_basis"], kr["badge_label"]) == (
        "fx_included",
        "官方参考 · 韩区 (含汇)",
    )
    assert (kr["fx_rate"], kr["fx_date"]) == (0.005, AT - DAY)
    assert kr["source_url"] == "https://www.apple.com/kr/apple-music/"
    assert response.headers["Cache-Control"] == "private, no-cache"
    assert (
        client.get(
            REF, headers={**client.admin, "If-None-Match": response.headers["ETag"]}
        ).status_code
        == 304
    )


@pytest.mark.parametrize("fx_date", [None, AT - TTL_SECONDS["official"], AT + DAY])
def test_won_without_current_dated_fx_keeps_only_native_price(
    client, monkeypatch, fx_date
):
    monkeypatch.setattr(routes, "now", lambda: AT)
    with transaction() as db:
        _add(db)
        set_meta(db, "krw_cny_rate", "0.005")
        set_meta(db, "usd_cny_date", AT)  # a new USD clock does not refresh KRW
        if fx_date is not None:
            set_meta(db, "krw_cny_date", fx_date)
    res = client.get(REF, headers=client.admin)
    assert res.status_code == 200
    [kr] = [i for i in res.json() if i["region"] == "KR"]
    assert kr["original_amount"] == 29000
    assert (kr["cny_equivalent"], kr["fx_rate"], kr["fx_date"]) == (None, None, None)
