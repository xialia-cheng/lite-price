"""Only observations explicitly classified at collection time can establish history."""

from types import SimpleNamespace

import pytest
from sqlalchemy import delete, insert, select, update

from app.catalog.registry import meta, set_meta
from app.core.config import settings
from app.core.db import transaction
from app.core.schema import official_prices, quotes, sources, spu_daily_stats
from app.core.security import now
from app.normalize.pipeline import ingest, snapshot
from app.normalize.risk_tiers import tier1_deviation
from app.normalize.tier_history import (
    cleanup_anomalies,
    qualified_anomalies,
    qualified_history,
    record,
)


def test_green_snapshot_never_seeds_from_legacy_daily_low(client, monkeypatch):
    t = now()
    with transaction() as db:
        src = db.execute(select(sources).filter_by(key="kkam")).one()
        offer = {
            "title": "爱奇艺黄金会员月卡",
            "product_key": "iqiyi",
            "raw_id": "snapshot",
            "merchant_key": "demo:snapshot",
            "source_url": "https://example.com/p",
            "delivery": "direct",
            "stock_status": "in_stock",
            "price_cents": 1200,
        }
        ingest(db, src, [("quote", offer)], t)
        q = db.execute(select(quotes)).one()
        sid = q.spu_id
        assert q.tier == "tier1" and not qualified_history(db, [sid])
        c = spu_daily_stats.c
        db.execute(
            update(spu_daily_stats).where(c.spu_id == sid).values(lowest_cents=1)
        )
        monkeypatch.setattr(settings, "enable_tier1_whitelist", True)
        assert not qualified_history(db, [sid])
        snapshot(db, sid, t)
        [point] = qualified_history(db, [sid])[sid]
        assert (point.lowest_cents, point.median_cents, point.channel_count) == (
            1200,
            1200,
            1,
        )
        assert db.scalar(select(c.lowest_cents).where(c.spu_id == sid)) == 1
        # A later revision to this seller's tier cannot manufacture a historic
        # cheap observation or turn a legacy row into tier-qualified evidence.
        db.execute(
            update(quotes)
            .where(quotes.c.id == q.id)
            .values(tier="tier2", risk_level="yellow", total_cents=1)
        )
        snapshot(db, sid, t, revoked=[1200])
        assert not qualified_history(db, [sid])
        assert db.scalar(select(c.lowest_cents).where(c.spu_id == sid)) == 1


def test_bulk_dated_history_no_carry_between_spus_or_days(client):
    with transaction() as db:
        record(db, 1, "2026-12-10", [600, 200])
        record(db, 1, "2026-12-10", [500, 700])
        record(db, 1, "2026-12-11", [400])
        record(db, 2, "2026-12-10", [50])
        record(db, 3, "2026-12-10", [250])
        points = qualified_history(db, [1, 3], before="2026-12-11")
        assert set(points) == {1, 3}
        assert points[1][0].lowest_cents == 200
        assert points[1][0].median_cents == points[1][0].avg_cents == 600
        assert points[3][0].lowest_cents == 250


def w(source_id, cents=10000, **fields):
    return SimpleNamespace(
        **(
            {
                "source_id": source_id,
                "tier": "tier1",
                "risk_level": "green",
                "trust_tier": "T2",
                "price_type": "guest_display",
                "spec_fingerprint": "same",
                "total_cents": cents,
                "verified_at": 900000,
                "ttl_expires_at": 950000,
                "ai_reviewed": 0,
            }
            | fields
        )
    )


def evidence(*sources_, price=6000):
    return tier1_deviation(
        w(1, price), sources_, now=910000, group=lambda r: r.spec_fingerprint
    )


@pytest.mark.parametrize(
    "rejected",
    [
        {"tier": "tier2", "risk_level": "yellow"},
        {"tier": "tier1", "risk_level": "orange"},
        {"verified_at": 910000 - 7 * 86400},
        {"verified_at": 910001},
        {"spec_fingerprint": "different"},
        {"ai_reviewed": 1},
    ],
)
def test_insufficient_tier1_sources_never_imply_anomaly(rejected):
    assert evidence(w(2), w(3), w(3), w(1), w(4, **rejected)) is None
    assert evidence(w(2), w(3), w(4, ttl_expires_at=909999)) == {
        "anchor": 10000,
        "basis": "tier1_median_7d",
    }


def test_qualified_official_evidence_does_not_require_a_peer_quorum():
    official = w(2, trust_tier="T1", price_type="official")
    assert evidence(official, price=2999) == {"anchor": 10000, "basis": "official_t1"}
    assert evidence(official, price=3000) is None


def test_legacy_quarantine_without_green_evidence_has_no_numeric_anomaly(
    client, monkeypatch
):
    monkeypatch.setattr(settings, "enable_tier1_whitelist", True)
    t = now()
    with transaction() as db:
        src = db.execute(select(sources).filter_by(key="kkam")).one()
        other = db.execute(select(sources).filter_by(key="aiprice")).one()
        db.execute(
            insert(official_prices).values(
                source_id=other.id,
                product_key="iqiyi",
                region="CN",
                currency="CNY",
                channel="official",
                price_minor=5000,
                price_cny_cents=5000,
                is_estimated=0,
                checked_at=t,
            )
        )
        offer = {
            "title": "爱奇艺黄金会员月卡",
            "product_key": "iqiyi",
            "raw_id": "sample",
            "merchant_key": "sample",
            "delivery": "unknown",
            "stock_status": "in_stock",
            "price_cents": 1100,
            "source_url": "https://example.com/p",
        }
        ingest(db, src, [("quote", offer)], t)
        q = db.execute(select(quotes)).one()
        assert q.is_outlier and "below_anchor" in q.risk_flags
        assert q.price_anchor_source is None and q.price_anomaly_pct is None
        assert "price_channel_anomaly" not in q.risk_notices_json
        assert q.source_url is None


def test_expired_7d_witnesses_revoke_only_qualified_low(client, monkeypatch):
    monkeypatch.setattr(settings, "enable_tier1_whitelist", True)
    t = now()
    with transaction() as db:

        def source(key):
            return db.execute(select(sources).filter_by(key=key)).one()

        row = {
            "title": "爱奇艺黄金会员月卡",
            "raw_id": "offer",
            "product_key": "iqiyi",
            "merchant_key": "sample",
            "price_cents": 6000,
            "delivery": "direct",
            "stock_status": "in_stock",
            "source_url": "https://example.com/p",
        }
        feed = source("kkam")
        ingest(db, feed, [("quote", row)], t)
        current = db.execute(select(quotes)).one()
        sid = current.spu_id
        assert qualified_history(db, [sid])[sid][0].lowest_cents == 6000
        for key in ("cccsup", "dayu", "wyhao68"):
            sample = dict(current._mapping)
            sample.pop("id")
            sample.update(
                source_id=source(key).id,
                merchant_key=key,
                price_cents=10000,
                total_cents=10000,
                baseline_cents=10000,
                verified_at=t - 3 * 86400,
                ttl_expires_at=t - 86400,
            )
            db.execute(insert(quotes).values(**sample))
        ingest(db, feed, [("quote", row)], t)
        actual = db.execute(select(quotes).where(quotes.c.id == current.id)).one()
        assert actual.tier == "tier2" and actual.price_anomaly_pct == -40
        assert actual.price_anchor_source == "tier1_median_7d"
        assert qualified_anomalies(db, [actual]) == {
            actual.id: ("tier1_median_7d", -40)
        }
        assert not actual.is_outlier and actual.risk_flags == current.risk_flags
        assert not qualified_history(db, [sid])
        assert (
            db.scalar(select(spu_daily_stats.c.lowest_cents).filter_by(spu_id=sid))
            == 6000
        )


@pytest.mark.parametrize(
    "case,qualified",
    [
        ("valid", True),
        ("stale_fx", False),
        ("no_fx_rate", False),
        ("no_conversion_proof", False),
        ("wrong_converted_amount", False),
        ("t2", False),
        ("wrong_region", False),
        ("api", False),
        ("stale_observation", False),
    ],
)
def test_actual_usd_official_price_can_establish_tier1_basis(
    client, monkeypatch, case, qualified
):
    t = now()
    monkeypatch.setattr(settings, "enable_tier1_whitelist", True)
    with transaction() as db:
        official = db.execute(select(sources).filter_by(key="official_claude")).one()
        db.execute(update(sources).where(sources.c.id == official.id).values(enabled=1))
        set_meta(db, "usd_cny_rate", "7.12345678")
        set_meta(db, "usd_cny_date", t - 100)
        ingest(
            db,
            official,
            [
                (
                    "official",
                    {
                        "product_key": "claude-pro",
                        "region": "US",
                        "currency": "USD",
                        "channel": "official",
                        "price_minor": 1999,
                    },
                )
            ],
            t - 50,
        )
        price = db.execute(select(official_prices)).one()
        assert price.is_estimated == 1 and price.price_cny_cents == 14240
        if case == "t2":
            db.execute(
                update(sources).filter_by(id=official.id).values(trust_tier="T2")
            )
        elif changes := {
            "stale_fx": {"fx_date": t - 8 * 86400},
            "no_fx_rate": {"fx_rate": None},
            "no_conversion_proof": {"is_estimated": 0},
            "wrong_converted_amount": {"price_cny_cents": 15000},
            "wrong_region": {"region": "KR"},
            "api": {"channel": "api"},
            "stale_observation": {"checked_at": t - 8 * 86400},
        }.get(case):
            db.execute(
                update(official_prices)
                .where(official_prices.c.id == price.id)
                .values(**changes)
            )
        src = db.execute(select(sources).filter_by(key="kkam")).one()
        offer = {
            "title": "Claude Pro 月卡",
            "product_key": "claude-pro",
            "raw_id": "demo",
            "merchant_key": "demo",
            "delivery": "unknown",
            "stock_status": "in_stock",
            "price_cents": 3500,
            "source_url": "https://example.com/p",
        }
        ingest(db, src, [("quote", offer)], t)
        q = db.execute(select(quotes)).one()
        evidence = qualified_anomalies(db, [q])
        if not qualified:
            assert not evidence and q.price_anchor_source is None
            return
        assert evidence == {q.id: ("official_t1", -75.42)}
        assert q.tier == "tier3" and q.source_url is None
        # A prior evidence record can't qualify the same id after a recollect,
        # even if the public percentage and basis were left unchanged.
        moved = db.execute(
            update(quotes)
            .where(quotes.c.id == q.id)
            .values(verified_at=t + 1)
            .returning(quotes)
        ).one()
        assert not qualified_anomalies(db, [moved])
        key = f"tier1_anomaly:v1:{q.id}"
        assert meta(db, key)
        db.execute(delete(quotes).where(quotes.c.id == q.id))
        set_meta(db, "tier1_daily:v1:unrelated", "history")
        cleanup_anomalies(db)
        assert meta(db, key) is None
        assert meta(db, "tier1_daily:v1:unrelated") == "history"


def test_same_price_and_basis_alone_are_not_proof_from_legacy_row(client):
    with transaction() as db:
        src = db.execute(select(sources).filter_by(key="kkam")).one()
        ingest(
            db,
            src,
            [
                (
                    "quote",
                    {
                        "title": "爱奇艺黄金会员月卡",
                        "product_key": "iqiyi",
                        "raw_id": "demo",
                        "merchant_key": "demo",
                        "delivery": "unknown",
                        "stock_status": "in_stock",
                        "price_cents": 3500,
                        "source_url": "https://example.com/p",
                    },
                )
            ],
            now(),
        )
        changed = db.execute(
            update(quotes)
            .values(price_anomaly_pct=-40, price_anchor_source="tier1_median_7d")
            .returning(quotes)
        ).one()
        assert not qualified_anomalies(db, [changed])
