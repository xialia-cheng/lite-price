"""All quotes, dates and runs below belong to the isolated test database."""

import json
from datetime import UTC, datetime
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import insert, select

from app.catalog.registry import meta
from app.collectors import adapters, catalogs, jobs
from app.core.config import settings
from app.core.db import transaction
from app.core.schema import collector_runs, official_prices, raw_offers, sources
from app.normalize import unmatched_report
from app.normalize.policy import anchors
from app.pricing import fx

DAY = 86400
FRIDAY = int(datetime(2026, 12, 11, tzinfo=UTC).timestamp())


def _snapshot(rates, date="2026-12-11"):
    [(_, row)] = catalogs.frankfurter({"base": "USD", "date": date, "rates": rates})
    return row


def _src(db, key):
    return db.execute(select(sources).where(sources.c.key == key)).one()


@pytest.mark.parametrize("prices_first", [True, False])
def test_dated_cross_backfills_and_never_becomes_an_anchor(
    client, monkeypatch, prices_first
):
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    monkeypatch.setattr(jobs, "now", lambda: FRIDAY + 2 * DAY)
    seen = []

    def reply(request):
        seen.append(request.url.host)
        if request.url.host == "api.frankfurter.dev":
            assert dict(request.url.params) == {"base": "USD", "symbols": "CNY,KRW"}
            return httpx.Response(
                200,
                json={
                    "base": "USD",
                    "date": "2026-12-11",
                    "rates": {"CNY": 7, "KRW": 1400},
                },
            )
        assert request.headers["Accept-Language"].startswith("ko-KR")
        return httpx.Response(
            200,
            text="<li>개인 신규 구독자는 1개월 무료 이용 후 월 29,000원의 요금 결제.</li>",
        )

    feed = ["official_apple_music_kr", "frankfurter"]
    for key in feed if prices_first else reversed(feed):
        jobs.run(key, httpx.MockTransport(reply))
    assert len(seen) == 2
    with transaction(False) as db:
        row = db.execute(select(official_prices)).one()
        assert (row.currency, row.region, row.price_minor) == ("KRW", "KR", 29000)
        assert (row.fx_date, row.fx_rate, row.price_cny_cents) == (
            FRIDAY,
            Decimal("0.005"),
            14500,
        )
        assert meta(db, "krw_cny_date") == str(FRIDAY)
        assert db.scalar(anchors(FRIDAY + 2 * DAY)) is None
        market = [("market", {"currency": "KRW", "price_minor": 29000})]
        assert not list(jobs.market_quotes(db, market, FRIDAY + 2 * DAY))
        assert list(db.scalars(select(collector_runs.c.status))) == ["ok", "ok"]


def test_publication_gap_keeps_original_clocks_and_never_combines_days(client):
    with transaction() as db:
        src = _src(db, "frankfurter")
        first = _snapshot({"CNY": 7, "KRW": 1400})
        fx.save_rate(db, src, first, FRIDAY)
        monday = FRIDAY + 3 * DAY
        fx.save_rate(db, src, _snapshot({}, "2026-12-14"), monday)
        assert fx.latest(db, monday) == (Decimal(7), FRIDAY)
        assert fx.latest(db, monday, "KRW") == (Decimal("0.005"), FRIDAY)
        # A new USD quote cannot silently redate a missing won rate.
        fx.save_rate(db, src, _snapshot({"CNY": 7.1}, "2026-12-14"), monday)
        assert fx.latest(db, monday) == (Decimal("7.1"), monday)
        assert fx.latest(db, monday, "KRW") == (Decimal("0.005"), FRIDAY)
        assert fx.latest(db, FRIDAY + 7 * DAY, "KRW") == (None, None)
        assert fx.latest(db, FRIDAY + 7 * DAY) == (Decimal("7.1"), monday)
        assert fx.latest(db, monday - 1) == (None, None)
        with pytest.raises(ValueError):
            fx.save_rate(db, src, first, monday)  # never rewind to an older print
        with pytest.raises(ValueError):
            fx.save_rate(db, src, _snapshot({}, "2026-12-21"), FRIDAY + 10 * DAY)


def test_missing_or_untrusted_fx_never_invents_conversion(client):
    with transaction() as db:
        src = _src(db, "frankfurter")
        with pytest.raises(ValueError):
            fx.save_rate(db, src, _snapshot({}), FRIDAY)
        with pytest.raises(ValueError):
            _snapshot({"CNY": 7, "KRW": 0})
        db.execute(
            sources.update().where(sources.c.id == src.id).values(trust_tier="T4")
        )
        fx.save_rate(db, src, _snapshot({"CNY": 7, "KRW": 1400}), FRIDAY)
        assert meta(db, "reference_krw_cny_rate") == "0.005"
        assert (
            fx.convert(db, {"currency": "KRW", "price_minor": 29000}, FRIDAY)[
                "price_cny_cents"
            ]
            is None
        )


def test_unmatched_uses_latest_committed_state_per_source_and_key(client):
    with transaction() as db:
        source = _src(db, "kkam")
        other = _src(db, "aiprice")

        def snapshot(src, stamp, state, rows):
            db.execute(
                insert(collector_runs).values(
                    source_id=src.id,
                    started_at=stamp - 1,
                    finished_at=stamp,
                    status=state,
                    fetched_count=len(rows),
                    matched_count=0,
                )
            )
            for sku, title, status in rows:
                db.execute(
                    insert(raw_offers).values(
                        source_id=src.id,
                        raw_id=sku,
                        raw_title=title,
                        raw_payload={
                            "source_url": "https://secret.invalid/?token=private",
                            "delivery": "unknown",
                        },
                        payload_hash="private",
                        fetched_at=stamp,
                        normalize_status=status,
                    )
                )

        snapshot(
            source,
            10,
            "ok",
            [
                ("A", "Claude Pro", "unmatched"),
                ("B", "Cursor Pro", "unmatched"),
                ("C", "ChatGPT Plus", "unmatched"),
                (None, "Grok Plus", "unmatched"),
            ],
        )
        snapshot(
            source,
            20,
            "partial",
            [
                ("Ａ", "Claude Pro 月卡 直充", "unmatched"),
                ("B", "Cursor Pro 月卡", "matched"),
                ("C", "ChatGPT Plus 成品号", "rejected"),
                (None, "ＧＲＯＫ   Plus", "unmatched"),
                (None, "Grok Plus", "unmatched"),
            ],
        )
        snapshot(
            source,
            30,
            "failed",
            [("A", "Claude Pro", "matched"), ("D", "Other", "unmatched")],
        )
        snapshot(other, 20, "ok", [("A", "Claude Pro 月卡 卡密", "unmatched")])
    current = unmatched_report.persist_summary()
    assert current == unmatched_report.load_summary()
    assert current["unmatched_groups"] == unmatched_report.report()
    assert current["by_source_type"] == {"kawang": 2, "open_data": 1}
    assert current["delivery_gaps"]["total"] == 3
    assert current["delivery_gaps"]["recoverable"] == 2
    assert current["unmatched_groups"]["缺时长"]["count"] == 1
    assert current["unmatched_groups"]["其他"]["count"] == 2
    assert all(
        word not in json.dumps(current)
        for word in ("secret", "private", "https:", "token")
    )


def test_worker_marks_reused_holiday_snapshot_without_redating(client, monkeypatch):
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    monkeypatch.setattr(jobs, "now", lambda: FRIDAY + 3 * DAY)
    with transaction() as db:
        src = _src(db, "frankfurter")
        fx.save_rate(db, src, _snapshot({"CNY": 7, "KRW": 1400}), FRIDAY)
    payload = {"date": "2026-12-14", "base": "USD", "rates": {}}
    jobs.run(
        "frankfurter", httpx.MockTransport(lambda _: httpx.Response(200, json=payload))
    )
    with transaction(False) as db:
        run = db.execute(select(collector_runs)).one()
        assert run.status == "ok"
        stats = run.quality["freshness"]
        assert stats["fx_cache_reused"] is True
        assert stats["usd_cny_date"] == stats["krw_cny_date"] == FRIDAY
