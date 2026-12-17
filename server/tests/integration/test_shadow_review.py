"""Exercise the real migration and SQLite state machine with only mock inference."""

import json
from secrets import token_hex

import httpx
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from pydantic import SecretStr
from sqlalchemy import func, insert, inspect, select, update
from sqlalchemy.exc import IntegrityError

from alembic import command
from app import worker
from app.catalog.registry import set_meta
from app.collectors.jobs import market_quotes
from app.core.config import settings
from app.core.db import engine, transaction
from app.core.schema import (
    ai_review_cache,
    audit_log,
    official_prices,
    price_history,
    quotes,
    raw_offers,
    sources,
)
from app.core.schema import ai_shadow_reviews as ledger
from app.core.security import now
from app.normalize.pipeline import ingest, rankable
from app.normalize.shadow_worker import shadow_pending, stamp


@pytest.fixture
def enabled(client, monkeypatch):
    for key, value in {
        "ai_review_enabled": True,
        "ai_shadow_enabled": True,
        "ai_api_base": "https://review.example/v1",
        "ai_api_key": SecretStr(token_hex(32)),
        "ai_model": "mock",
        "ai_review_batch_size": 8,
    }.items():
        monkeypatch.setattr(settings, key, value)
    with transaction() as db:
        db.execute(update(sources).where(sources.c.key == "kkam").values(enabled=1))


def _source(db):
    return db.execute(select(sources).filter_by(key="kkam")).one()


def _offer(i=1, **changes):
    return "quote", {
        "title": "爱奇艺黄金会员月卡",
        "product_key": "iqiyi",
        "raw_id": str(i),
        "source_url": f"https://vip.kkam.cn/?id={i}",
        "merchant_key": f"kkam:{i}",
        "delivery": "direct",
        "stock_status": "in_stock",
        "price_cents": 1200,
    } | changes


def _reply(request, reason="ok"):
    task = json.loads(request.content)
    batch = json.loads(task["messages"][1]["content"])["items"]
    assert task["response_format"]["json_schema"]["strict"] is True
    result = {
        "items": [
            {
                "id": sample["id"],
                "decision": {
                    "suggested_risk_level": "green",
                    "suggested_tier": "tier1",
                    "risk_notices": [],
                    "delivery": "direct",
                    "confidence": 0.95,
                    "reasoning": reason,
                },
            }
            for sample in batch
        ]
    }
    return httpx.Response(
        200, json={"choices": [{"message": {"content": json.dumps(result)}}]}
    )


def _snapshot(db):
    return [
        db.execute(select(table)).all()
        for table in (
            raw_offers,
            quotes,
            price_history,
            official_prices,
            ai_review_cache,
        )
    ]


def test_shadow_only_scoped_masked_and_idempotent(enabled, caplog):
    hidden = token_hex(8)
    t = now()
    with transaction() as db:
        feed = _source(db)
        ingest(
            db,
            feed,
            [
                _offer(),
                _offer(2, delivery="unknown", warranty_days=2),
                _offer(3, title="未识别月卡 密码:" + hidden, product_key=None),
                _offer(4, title="共享号 账号:" + hidden),
            ],
            t,
        )
        saved = _snapshot(db)
        assert hidden not in str(saved)
        rejected = db.execute(
            select(raw_offers).filter_by(normalize_status="rejected")
        ).one()
        assert (
            "共享号" in rejected.raw_title and rejected.raw_payload["redaction_applied"]
        )
        assert rejected.raw_payload["rule_risk_level"] == "red"
        assert (
            rejected.raw_id is None
            and len(rejected.raw_payload["sku_fingerprint"]) == 64
        )
    seen = []

    def send(request):
        seen.append(request.content.decode())
        return _reply(request, reason=hidden)

    shadow_pending(transport=httpx.MockTransport(send))
    shadow_pending(transport=httpx.MockTransport(send))
    assert len(seen) == 1
    batch = json.loads(json.loads(seen[0])["messages"][1]["content"])["items"]
    assert {r["scope"] for r in batch} == {"unmatched", "delivery_unknown"}
    assert len(batch) == 2 and all(r.keys() == {"id", "scope", "title"} for r in batch)
    assert (
        hidden not in str(batch)
        and "[REDACTED]" in str(batch)
        and "https:" not in str(batch)
    )
    with transaction(False) as db:
        observations = db.execute(select(ledger)).all()
        assert len(observations) == 2
        assert all(
            r.rule_vetoed and r.veto_reason == "rule_downgrade" for r in observations
        )
        q = next(r for r in observations if r.input_scope == "delivery_unknown")
        assert (q.rule_risk_level, q.rule_tier) == ("orange", "tier3")
        ticks = list(
            db.scalars(
                select(audit_log.c.detail).where(audit_log.c.action == "ai_shadow_tick")
            )
        )
        assert [json.loads(d)["status"] for d in ticks] == ["ok", "idle"]
        assert all(json.loads(d)["mock"] for d in ticks)
        assert hidden not in str(observations) + str(ticks) + caplog.text
        assert _snapshot(db) == saved


def test_shadow_never_commits_stale_or_failed_results(enabled, caplog):
    secret = token_hex(8)
    with transaction() as db:
        ingest(db, _source(db), [_offer(delivery="unknown")], now())

    def stale(request):
        with transaction() as db:
            db.execute(update(quotes).values(delivery="direct"))
        return _reply(request)

    def failure(request):
        raise httpx.ReadTimeout(secret)

    for handler in (
        failure,
        lambda request: httpx.Response(429),
        lambda request: httpx.Response(200, text=secret),
        stale,
    ):
        shadow_pending(transport=httpx.MockTransport(handler))
    with transaction(False) as db:
        assert not db.execute(select(ledger)).all()
        ticks = list(
            db.scalars(select(audit_log.c.detail).filter_by(action="ai_shadow_tick"))
        )
        assert len(ticks) == 4 and all(
            json.loads(d)["status"] == "incomplete" for d in ticks
        )
        assert secret not in str(ticks) + caplog.text


def test_latest_reviewed_provenance_and_lifecycle(enabled):
    t = now()
    with transaction() as db:
        feed = _source(db)
        ingest(db, feed, [_offer(1), _offer(2), _offer(3)], t - 30)
        db.execute(
            update(quotes)
            .where(quotes.c.merchant_key == "kkam:1")
            .values(risk_flags=["bait", "ai_reviewed", "shared"])
        )
        db.execute(
            update(quotes)
            .where(quotes.c.merchant_key == "kkam:2")
            .values(ai_reviewed=1)
        )
        # A title contradiction does not publish a new quote. Both old
        # reviewed observations must expire, but the explicit one must not.
        ingest(db, feed, [_offer(i, title="共享号") for i in (1, 2, 3)], t)
        a, b, c = db.execute(select(quotes).order_by(quotes.c.id)).all()
        assert a.ttl_expires_at == b.ttl_expires_at == t
        assert a.source_url is b.source_url is None
        assert c.ttl_expires_at > t and c.source_url
        for age in (3, 89, 91):
            db.execute(
                insert(ledger).values(
                    source_id=feed.id,
                    input_scope="unmatched",
                    rule_risk_level="yellow",
                    rule_tier="tier2",
                    raw_response_json="{}",
                    created_at=stamp(t - 86400 * age),
                )
            )
    worker.cleanup()
    with transaction(False) as db:
        assert db.scalar(select(func.count()).select_from(ledger)) == 2


def test_migration_preserves_preexisting_rows_and_constraints(client):
    config = Config("alembic.ini")
    assert ScriptDirectory.from_config(config).get_heads() == ["0007"]
    with transaction() as db:
        ingest(db, _source(db), [_offer()], now())
        db.execute(update(quotes).values(risk_flags=["nonstandard", "ai_reviewed"]))
        saved = db.execute(select(quotes)).one()
    command.downgrade(config, "0006")
    assert "ai_shadow_reviews" not in inspect(engine).get_table_names()
    with engine.connect() as db:
        assert (
            db.exec_driver_sql("SELECT total_cents FROM quotes").scalar_one()
            == saved.total_cents
        )
        assert not db.exec_driver_sql("pragma foreign_key_check").all()
        old = db.exec_driver_sql(
            "select sql from sqlite_master where name='quotes'"
        ).scalar_one()
        assert "stock_status IN" in old and "ai_reviewed" not in old
    command.upgrade(config, "head")
    command.check(config)
    with transaction(False) as db:
        quote = db.execute(select(quotes)).one()
        assert quote.id == saved.id and quote.total_cents == saved.total_cents
        assert quote.ai_reviewed == 1 and (quote.risk_level, quote.tier) == (
            "yellow",
            "tier2",
        )
        assert not db.exec_driver_sql("pragma foreign_key_check").all()


def test_fx_provenance_keeps_original_minor_units_and_no_double_conversion(client):
    t = now()
    with transaction() as db:
        set_meta(db, "usd_cny_rate", "7.125")
        set_meta(db, "usd_cny_date", t - 2 * 86400)
        record = _offer()[1]
        record.pop("price_cents")
        market = [("market", record | {"currency": "USD", "price_minor": 200})]
        ingest(db, _source(db), list(market_quotes(db, market, t)), t)
        quote = db.execute(select(quotes)).one()
        assert (quote.raw_currency, quote.price_cents) == ("USD", 1425)
        meta = json.loads(quote.fx_meta_json)
        assert (
            meta["minor_digits"] == 2
            and meta["rate"] == "7.125"
            and meta["carried_forward"]
        )
        assert db.scalar(select(raw_offers.c.raw_payload))["raw_amount_minor"] == 200


def test_database_guards_colors_downgrades_and_tier3_links(client):
    with transaction() as db:
        feed = _source(db)
        ingest(db, feed, [_offer()], now())
        with pytest.raises(IntegrityError):
            db.execute(update(quotes).values(tier="tier3", risk_level="red"))
        for level, tier in (
            ("green", "tier1"),
            ("orange", "tier3"),
            ("yellow", "tier3"),
        ):
            with pytest.raises(IntegrityError):
                db.execute(
                    insert(ledger).values(
                        source_id=feed.id,
                        input_scope="unmatched",
                        rule_risk_level="red",
                        rule_tier="tier3",
                        ai_suggested_tier=tier,
                        ai_suggested_risk_level=level,
                        raw_response_json="{}",
                        created_at=stamp(now()),
                    )
                )


def test_real_t1_anchor_can_explain_deviation_without_unlocking_a_link(client):
    t = now()
    with transaction() as db:
        src = db.execute(select(sources).filter_by(key="official_chatgpt")).one()
        assert src.trust_tier == "T1"
        db.execute(
            insert(official_prices).values(
                source_id=src.id,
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
        ingest(db, _source(db), [_offer(delivery="unknown")], t)
        q = db.execute(select(quotes)).one()
        assert q.risk_level == "orange" and q.tier == "tier3" and not q.source_url
        assert q.price_anomaly_pct == -76.0 and q.price_anchor_source == "official_t1"


def test_unusable_evidence_pages_do_not_starve_older_records(enabled, monkeypatch):
    monkeypatch.setattr(settings, "ai_review_batch_size", 2)
    t = now()
    with transaction() as db:
        feed = _source(db)
        ingest(
            db,
            feed,
            [
                _offer(delivery="unknown"),
                _offer(2, title="未识别月卡", product_key=None),
            ],
            t,
        )
        # A page of newly retained offers with incomplete evidence.
        ingest(db, feed, [_offer(i, delivery="unknown") for i in range(10, 14)], t)
        db.execute(
            update(raw_offers)
            .where(raw_offers.c.raw_id.in_(["10", "11", "12", "13"]))
            .values(raw_payload={})
        )
        for i in range(4):
            db.execute(
                insert(raw_offers).values(
                    source_id=feed.id,
                    raw_title="[REDACTED]",
                    raw_payload={},
                    truncated=1,
                    payload_hash=str(i),
                    fetched_at=t,
                    normalize_status="unmatched",
                )
            )
    shadow_pending(transport=httpx.MockTransport(lambda _: pytest.fail("no evidence")))
    shadow_pending(transport=httpx.MockTransport(_reply))
    with transaction(False) as db:
        ticks = [
            json.loads(d)
            for d in db.scalars(
                select(audit_log.c.detail).filter_by(action="ai_shadow_tick")
            )
        ]
        assert ticks[0]["status"] == "incomplete" and ticks[0]["unavailable"] == 8
        assert ticks[1]["valid"] == 2
        assert set(db.scalars(select(ledger.c.input_scope))) == {
            "unmatched",
            "delivery_unknown",
        }


def test_private_contact_is_not_a_risk_but_cannot_hide_one(enabled):
    marker = token_hex(8)
    title = f"爱奇艺黄金会员月卡 直充 微信号：{marker}"
    with transaction() as db:
        ingest(
            db,
            _source(db),
            [
                _offer(1, title=title),
                _offer(2, title=title + " 共\u200b享号"),
            ],
            now(),
        )
        assert marker not in str(_snapshot(db))
        safe = db.execute(select(quotes)).one()
        assert safe.redaction_applied and safe.spec_match == "exact"
        assert safe.risk_level == "green" and "nonstandard" not in safe.risk_flags
        denied = db.execute(
            select(raw_offers).filter_by(normalize_status="rejected")
        ).one()
        assert denied.raw_payload["rule_risk_level"] == "red"
        assert "account_ownership" in denied.raw_payload["risk_notices"]


def test_existing_review_configuration_needs_explicit_opt_in(enabled, monkeypatch):
    monkeypatch.setattr(settings, "ai_shadow_enabled", False)
    assert settings.review_configured() and not settings.shadow_configured()
    with transaction() as db:
        ingest(db, _source(db), [_offer(1, delivery="unknown")], now())
    shadow_pending(transport=httpx.MockTransport(lambda _: pytest.fail("No opt-in")))
    with transaction(False) as db:
        assert not db.scalar(select(func.count()).select_from(ledger))
        assert not db.scalar(
            select(func.count())
            .select_from(audit_log)
            .filter_by(action="ai_shadow_tick")
        )


def test_bound_membership_restrictions_cannot_enter_green(enabled):
    with transaction() as db:
        feed = _source(db)
        ingest(
            db,
            feed,
            [
                _offer(
                    1, product_key="bilibili", title="哔哩哔哩大会员1个月【新用户】"
                ),
                _offer(2, title="爱奇艺黄金会员1个月-限移动手机号"),
                _offer(
                    3,
                    product_key="tencent-video",
                    title="腾讯视频会员1个月-限移动手机号",
                ),
                _offer(4, title="创维酷开影视会员1个月-爱奇艺VIP"),
                _offer(5, product_key="youku", title="创维酷开影视会员1个月-优酷VIP"),
                _offer(
                    6,
                    product_key="tencent-video",
                    title="【账号直充】腾讯视频SVIP会员『1个月』",
                ),
                _offer(
                    7,
                    product_key="bilibili",
                    title="哔哩哔哩大会员1个月【新老用户均可】",
                ),
            ],
            now(),
        )
        rows = {q.merchant_key: q for q in db.execute(select(quotes))}
        assert len(rows) == 7
        assert rows["kkam:7"].risk_level == "green"
        for i in range(1, 7):
            row = rows[f"kkam:{i}"]
            assert row.risk_level == "yellow" and row.tier == "tier2"
            assert row.source_url and json.loads(row.risk_notices_json)
            assert "nonstandard" in row.risk_flags and not rankable([row], now())
        assert len(rankable(rows.values(), now())) == 1


def test_conditional_green_reobservation_reuses_exact_row_and_revokes_low(enabled):
    from app.core.schema import spu_daily_stats

    with transaction() as db:
        source = _source(db)
        t = now()
        ingest(db, source, [_offer()], t)
        first = db.execute(select(quotes)).one()
        assert first.risk_level == "green" and rankable([first], t)
        assert db.scalar(select(spu_daily_stats.c.lowest_cents)) == first.total_cents
        ingest(db, source, [_offer(title="爱奇艺黄金会员月卡 限移动手机号")], t + 1)
        latest = db.execute(select(quotes)).one()
        assert (latest.id, latest.spec_fingerprint, latest.baseline_cents) == (
            first.id,
            first.spec_fingerprint,
            first.baseline_cents,
        )
        assert latest.risk_level == "yellow" and not rankable([latest], t + 1)
        assert not db.scalar(select(spu_daily_stats.c.lowest_cents))
