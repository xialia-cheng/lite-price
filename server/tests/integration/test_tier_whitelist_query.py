"""API behavior across the rollout boundary; all test prices are synthetic."""

import json

import pytest
from sqlalchemy import insert, select, update

from app.core.config import settings
from app.core.db import transaction
from app.core.schema import quotes, sources
from app.core.security import now


@pytest.fixture
def market(client, monkeypatch):
    t = now()
    monkeypatch.setattr("app.catalog.routes.now", lambda: t)
    url = "https://catalog.example"
    with transaction() as db:
        ids = {}
        for src, trust, kind in (
            ("T1", "T1", "official"),
            ("T2", "T2", "guest_display"),
            ("T2_official", "T2", "official"),
        ):
            ids[src] = db.scalar(
                insert(sources)
                .values(
                    key="store_" + src,
                    name=trust,
                    type="open_data",
                    health="healthy",
                    enabled=1,
                    schedule_tier="A",
                    base_url=url,
                    trust_tier=trust,
                    price_type=kind,
                )
                .returning(sources.c.id)
            )

    def put(
        name,
        cents,
        *,
        tier="tier1",
        trust="T2",
        delivery="direct",
        age=0,
        notices=(),
        flags=(),
        outlier=False,
        **overrides,
    ):
        color = {"tier1": "green", "tier2": "yellow", "tier3": "orange"}[tier]
        values = {
            "spu_id": 1,
            "source_id": ids[trust],
            "merchant_key": name,
            "merchant_name": name,
            "spec_fingerprint": "exact",
            "delivery": delivery,
            "price_cents": cents,
            "total_cents": cents,
            "stock_status": "in_stock",
            "spec_match": "exact",
            "risk_flags": list(flags),
            "source_url": None if tier == "tier3" else url + "/buy",
            "collected_at": t - age,
            "verified_at": t - age,
            "ttl_expires_at": t + 1000,
            "updated_at": t,
            "tier": tier,
            "risk_level": color,
            "risk_notices_json": json.dumps(notices),
            "is_outlier": outlier,
            "trust_tier": trust.split("_")[0],
            "price_type": "guest_display" if trust == "T2" else "official",
        }
        with transaction() as db:
            db.execute(insert(quotes).values(values | overrides))

    def get(path):
        res = client.get("/v1/" + path, headers=client.admin)
        assert res.status_code == 200, res.text
        return res

    return get, put


def test_off_is_legacy_even_if_reference_params_sent(market, monkeypatch):
    monkeypatch.setattr(settings, "enable_tier1_whitelist", False)
    get, put = market
    put("cheap-yellow", 80, tier="tier2")
    put("green", 100)
    put("orange", 20, tier="tier3", notices=["duration_spec"])
    for url in ("deals", "spu/1", "search?q=cheap-yellow"):
        params = (
            "?" if "?" not in url else "&"
        ) + "include_tier2=true&include_tier3=true"
        raw = get(url)
        expanded = get(url + params)
        assert (expanded.content, expanded.headers["etag"]) == (
            raw.content,
            raw.headers["etag"],
        )
    detail = get("spu/1").json()
    assert detail["deal"]["lowest_cents"] == 80
    assert detail["deal"]["risk_level"] == "normal"
    assert "front_chips" not in detail["deal"]
    assert all(
        not {
            "tier",
            "risk_level",
            "risk_notices",
            "front_chips",
            "price_anomaly_pct",
            "price_anchor_source",
        }
        & q.keys()
        for q in detail["quotes"]
    )
    assert all(
        "reference" not in q["risk_flags"] and "credential" not in q["risk_flags"]
        for q in detail["quotes"]
    )


def test_exact_price_precedes_official_direct_and_newer_tiebreakers(
    market, monkeypatch
):
    monkeypatch.setattr(settings, "enable_tier1_whitelist", True)
    get, put = market
    put("cheaper", 999)
    put("older", 1000, age=20)
    put("newer-a", 1000)
    put("newer-b", 1000)
    put("t2-official-direct", 1000, trust="T2_official")
    put("official-cdk", 1000, trust="T1", delivery="cdk", age=60)
    put("official-direct", 1000, trust="T1")
    put("guest-cdk", 1000, delivery="cdk")
    put("yellow-bait-price", 1, tier="tier2")
    put("orange-bait-price", 0, tier="tier3")
    detail = get("spu/1").json()
    assert [q["merchant_name"] for q in detail["quotes"]] == [
        "cheaper",
        "official-direct",
        "official-cdk",
        "t2-official-direct",
        "newer-b",
        "newer-a",
        "older",
        "guest-cdk",
    ]
    assert detail["quotes"][1]["front_chips"] == [
        "official",
        "direct",
    ]  # 3 candidates incl. verified_shop
    assert detail["quotes"][2]["front_chips"] == ["official", "cdk"]
    assert detail["quotes"][0]["front_chips"] == ["direct"]
    for url in ("deals", "deals?include_tier2=true&include_tier3=true"):
        [deal] = get(url).json()["items"]
        assert (deal["lowest_cents"], deal["median_cents"], deal["channel_count"]) == (
            999,
            1000,
            8,
        )
        assert deal["front_chips"] == ["direct"] and deal["risk_level"] == "normal"
    assert not get("search?q=bait-price").json()["items"]
    # Same merchant identity observed by two sources: low orange must
    # neither duplicate the entity nor outrank its genuine green evidence.
    put(
        "market-a-observation",
        2,
        tier="tier3",
        notices=["fund_source"],
        merchant_key="market-dual",
        trust="T1",
    )
    put("market-green", 801, merchant_key="market-dual")
    put("market-z-recent", 100, tier="tier3", notices=["fund_source"])
    put("market-a-older", 1, tier="tier3", age=20, notices=["fund_source"])
    items = get("search?q=market&include_tier3=true").json()["items"]
    assert [(r["key"], r["name"]) for r in items] == [
        ("market-dual", "market-green"),
        ("market-z-recent", "market-z-recent"),
        ("market-a-older", "market-a-older"),
    ]


def test_opt_in_risk_groups_and_serialized_flags_never_write_back(market, monkeypatch):
    monkeypatch.setattr(settings, "enable_tier1_whitelist", True)
    get, put = market
    put("yellow", 90, tier="tier2", notices=["after_sales_delivery"])
    put("older", 1, tier="tier3", age=40, notices=["fund_source"])
    put("recent-a", 12, tier="tier3", notices=["fund_source"])
    put("recent-b", 900, tier="tier3", notices=["fund_source"])
    put(
        "duration",
        2,
        tier="tier3",
        notices=["duration_spec", "price_channel_anomaly"],
        flags=["below_median", "below_anchor"],
        outlier=True,
        price_anomaly_pct=-80,
        price_anchor_source="official_t1",
    )
    assert get("deals").json()["items"] == []
    assert get("spu/1").json()["quotes"] == []
    assert get("search?q=yellow").json()["items"] == []
    assert [
        q["merchant_name"] for q in get("spu/1?include_tier2=true").json()["quotes"]
    ] == ["yellow"]
    detail = get("spu/1?include_tier3=true&include_tier2=true").json()
    assert [q["merchant_name"] for q in detail["quotes"]] == [
        "yellow",
        "recent-b",
        "recent-a",
        "older",
        "duration",
    ]
    assert detail["quotes"][0]["risk_flags"] == ["reference"]
    assert all(
        q["source_url"] is None
        and "credential" in q["risk_flags"]
        and q["risk_level"] == "orange"
        for q in detail["quotes"][1:]
    )
    assert set(detail["quotes"][-1]["risk_flags"]) == {
        "credential",
        "below_median",
        "below_anchor",
        "outlier",
    }
    # Bare 0007 amounts (possibly inferred using a single or non-green peer)
    # have no safely attested evidence; do not publish them after opt-in.
    assert detail["quotes"][-1].get("price_anchor_source") is None
    assert detail["quotes"][-1].get("price_anomaly_pct") is None
    assert detail["quotes"][-1]["risk_notices"] == [
        "duration_spec",
        "price_channel_anomaly",
    ]
    assert (
        detail["deal"]["lowest_cents"] is None
        and detail["deal"]["median_cents"] is None
    )
    [reference] = get("deals?include_tier2=true&include_tier3=true").json()["items"]
    assert reference["lowest_cents"] is None and reference["channel_count"] == 0
    assert [
        r["key"] for r in get("search?q=yellow&include_tier2=true").json()["items"]
    ] == ["yellow"]
    with transaction(False) as db:
        rows = db.execute(select(quotes).where(quotes.c.tier == "tier3")).all()
        assert len(rows) == 4
        assert all(
            q.source_url is None
            and q.risk_level == "orange"
            and "credential" not in q.risk_flags
            for q in rows
        )
        assert not db.scalar(
            select(quotes.c.risk_flags).where(quotes.c.tier == "tier2")
        )


def test_changes_never_falls_back_to_yellow_or_unlinked_green(
    market, client, monkeypatch
):
    monkeypatch.setattr(settings, "enable_tier1_whitelist", True)
    get, put = market
    put("green", 100)
    put("missing-link", 10, source_url=None)
    put("yellow", 8, tier="tier2")
    res = client.post(
        "/v1/favorites",
        headers=client.admin,
        json={"target_type": "spu", "target_id": "1", "target_price_cents": None},
    )
    assert res.status_code == 200
    [change] = get("favorites/changes").json()["items"]
    assert change["current_cents"] == 100 and change["previous_cents"] is None
    with transaction() as db:
        db.execute(
            update(quotes)
            .where(quotes.c.merchant_key == "green")
            .values(tier="tier2", risk_level="yellow")
        )
    [change] = get("favorites/changes").json()["items"]
    assert change["current_cents"] is None
