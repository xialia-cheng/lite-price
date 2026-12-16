"""Accepted AI classifications, SQLite provenance, and real authenticated read routes."""

import json

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import insert, select, update

from app.catalog.registry import PRODUCTS
from app.collectors import catalogs
from app.core.config import settings
from app.core.db import transaction
from app.core.schema import (
    ai_review_cache,
    audit_log,
    official_prices,
    price_history,
    quotes,
    raw_offers,
    sources,
    spu,
)
from app.core.security import now
from app.normalize import ai_review, review_quotes, review_worker
from app.normalize.pipeline import digest, ingest
from app.pricing.kernel import TTL_SECONDS

TITLE = "ChatGPT Plus 单月直充"


@pytest.fixture
def enabled(client, monkeypatch):
    for key, value in {
        "ai_review_enabled": True,
        "ai_api_base": "https://review.example/v1",
        "ai_api_key": SecretStr("offline-only"),
        "ai_model": "test",
    }.items():
        monkeypatch.setattr(settings, key, value)
    with transaction() as db:
        db.execute(
            update(sources)
            .where(sources.c.key.in_(["dayu", "kkam", "steam", "kbb_xmang"]))
            .values(enabled=1, health="healthy")
        )
    return client


def feed(db, key="dayu"):
    return db.execute(select(sources).where(sources.c.key == key)).one()


def item(i, price=1000, **kwargs):
    return "quote", {
        "title": TITLE,
        "raw_id": str(i),
        "merchant_key": f"dayu:{i}",
        "source_url": f"https://vip.dayu22.cn/goods?id={i}",
        "stock_status": "in_stock",
        "delivery": "direct",
        "price_cents": price,
    } | kwargs


def accept(
    db, title=TITLE, key="chatgpt-plus", category="subscription", currency="CNY"
):
    db.execute(
        insert(ai_review_cache).values(
            content_hash=ai_review.content_hash(title, "kawang", currency),
            verdict="accept",
            category=category,
            suggested_spu_key=key,
            reason="ok",
            reviewed_at=now(),
        )
    )


def cached():
    review_worker.review_pending(
        transport=httpx.MockTransport(lambda _: pytest.fail("cache miss"))
    )


def test_cached_public_quotes_keep_evidence_and_use_current_terms(enabled):
    t = now() - 60
    with transaction() as db:
        accept(db)
        accept(db, currency="USD")  # separate cache; not a CNY quote
        source = feed(db)
        ingest(
            db,
            source,
            [
                item(1, 100, shipping_cents=8, fee_cents=2),
                item(2, 99, fee_cents=20),
                item(3, 300, stock_status="unknown"),
                item(4, source_url="https://bad.invalid/item"),
                item(5, source_url=None),
                item(6, stock_status="out_of_stock"),
                item(7, duration_days=7),
                item(8, risk_flags=["nonstandard"]),
                item(9, sponsored=True),
                item(10, source_url="https://vip.dayu22.cn/?token=private"),
                item(11, source_timestamp=t - TTL_SECONDS["open_data"]),
                item(12, warranty_days=1),
                item(13, product_key="claude-pro"),
                item(14, currency="USD"),
                item(15, credential=True),
            ],
            t,
        )
    cached()
    cached()
    deals = enabled.get("/v1/deals", headers=enabled.admin).json()["items"]
    assert [(d["id"], d["lowest_cents"]) for d in deals] == [(1, 110)]
    detail = enabled.get("/v1/spu/1", headers=enabled.admin).json()
    [q] = detail["quotes"]
    assert q["trust_tier"] == "T2" and q["price_type"] == "guest_display"
    assert q["source_url"] == "https://vip.dayu22.cn/goods?id=1"
    assert q["price_cents"] == 100 and q["verified_at"] == t
    assert detail["history"]["points"][0]["min_cents"] == 110
    with transaction() as db:
        rows = db.execute(
            select(raw_offers).where(raw_offers.c.normalize_status == "matched")
        ).all()
        assert len(rows) == 1 and rows[0].raw_id == "1" and rows[0].spu_id == 1
        [event] = db.scalars(
            select(audit_log.c.detail).where(audit_log.c.action == "ai_review")
        )
        assert json.loads(event)["promoted"] == [{"raw_id": rows[0].id, "spu_id": 1}]
        assert "dayu" not in event and "ChatGPT" not in event
        assert len(db.execute(select(price_history)).all()) == 1
        assert (
            db.scalar(select(quotes.c.ttl_expires_at)) == t + TTL_SECONDS["open_data"]
        )
        ingest(
            db,
            source,
            [item(1, 100, shipping_cents=8, fee_cents=2)],
            t + 20,
            unchanged=True,
        )
    cached()
    with transaction() as db:
        assert db.execute(select(quotes)).one().verified_at == t + 20
        assert len(db.execute(select(price_history)).all()) == 1
        ingest(db, source, [item(1, stock_status="out_of_stock")], t + 40)
    cached()
    assert enabled.get("/v1/deals", headers=enabled.admin).json()["items"] == []


def test_t1_official_boundaries_and_unchanged_anchor(enabled):
    t = now()
    with transaction() as db:
        accept(db)
        ingest(
            db,
            feed(db, "steam"),
            [
                (
                    "official",
                    {
                        "product_key": "chatgpt-plus",
                        "channel": "official",
                        "price_minor": 1000,
                        "currency": "CNY",
                        "region": "CN",
                    },
                )
            ],
            t,
        )
        before = db.execute(select(official_prices)).all()
        ingest(
            db,
            feed(db),
            [
                item(1, 399),
                item(2, 400),
                item(3, 1600),
                item(4, 1601),
                item(5, 1600, fee_cents=1),
                item(6, 1590, fee_cents=2, shipping_cents=9),
                item(7, 1590, fee_cents=2, shipping_cents=8),
            ],
            t,
        )
    cached()
    with transaction(False) as db:
        assert dict(
            db.execute(select(quotes.c.merchant_key, quotes.c.total_cents)).all()
        ) == {"dayu:2": 400, "dayu:3": 1600, "dayu:7": 1600}
        assert set(
            db.scalars(
                select(raw_offers.c.raw_id).where(
                    raw_offers.c.normalize_status == "rejected"
                )
            )
        ) == {"1", "4", "5", "6"}
        [event] = db.scalars(
            select(audit_log.c.detail).where(audit_log.c.action == "ai_review")
        )
        assert json.loads(event)["rule_rejected"] == 4
        assert db.execute(select(official_prices)).all() == before


def test_peer_median_and_existing_binding_not_overwritten(enabled):
    t = now()
    with transaction() as db:
        accept(db)
        src = feed(db, "kkam")
        ingest(
            db,
            src,
            [
                item(
                    i,
                    price,
                    product_key="chatgpt-plus",
                    merchant_key=f"kkam:{i}",
                    delivery="cdk",
                )
                for i, price in enumerate((900, 1101), 1)
            ],
            t,
        )
        explicit = db.execute(select(quotes)).all()
        ingest(
            db, feed(db), [item(1, 400), item(2, 401), item(3, 1600), item(4, 1601)], t
        )
    cached()
    with transaction(False) as db:
        assert (
            db.execute(select(quotes).where(quotes.c.source_id == src.id)).all()
            == explicit
        )
        assert set(
            db.scalars(select(quotes.c.price_cents).where(quotes.c.source_id != src.id))
        ) == {401, 1600}
        assert set(
            db.scalars(
                select(raw_offers.c.raw_id).where(
                    raw_offers.c.normalize_status == "rejected"
                )
            )
        ) == {"1", "4"}


def test_untrusted_replies_and_concurrent_changes_do_not_promote(enabled):
    t = now() - 10
    with transaction() as db:
        src = feed(db)
        ingest(
            db,
            src,
            [
                item(1),
                item(2, title="ChatGPT Plus 7天卡"),
                item(3, title="ChatGPT Plus 账号直充 月卡 首月限新"),
                item(4, title="ChatGPT Plus 月卡 共享号"),
                item(5, title="ChatGPT Plus 月卡 直充"),
                item(6, title="Claude Pro 月卡"),
            ],
            t,
        )

    def respond(request):
        with transaction() as db:
            db.execute(
                update(raw_offers)
                .where(raw_offers.c.raw_id == "1")
                .values(normalize_status="matched", spu_id=1)
            )
            ingest(
                db,
                src,
                [item(5, stock_status="out_of_stock", title="ChatGPT Plus 月卡 直充")],
                t + 1,
            )
        rows = json.loads(json.loads(request.content)["messages"][-1]["content"])[
            "items"
        ]
        assert len(rows) == 4
        assert not any("共享" in r["title"] or "7天" in r["title"] for r in rows)
        results = [
            {
                "id": x["id"],
                "verdict": "accept",
                "suggested_spu_key": "chatgpt-plus",
                "category": "subscription",
                "reason": "ok",
            }
            for x in rows
        ]
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps({"items": results})}}]
            },
        )

    review_worker.review_pending(transport=httpx.MockTransport(respond))
    with transaction(False) as db:
        assert len(list(db.scalars(select(ai_review_cache.c.content_hash)))) == 4
        assert not db.execute(select(quotes)).all()


def test_promote_new_product_then_explicit_reclassification(enabled):
    title = "网易云音乐黑胶VIP 月卡"
    t = now() - 30
    with transaction() as db:
        accept(db, title, "netease-cloud-black-vip", "media")
        src = feed(db)
        ingest(db, src, [item(1, title=title)], t)
    cached()
    with transaction() as db:
        assert db.execute(select(quotes)).one().spu_id == 306
        ingest(
            db,
            src,
            [item(1, 1200, title="爱奇艺黄金会员 单月", product_key="iqiyi")],
            t + 1,
        )
    cached()
    items = enabled.get("/v1/deals", headers=enabled.admin).json()["items"]
    assert [(d["id"], d["lowest_cents"]) for d in items] == [(14, 1200)]


@pytest.mark.parametrize("block", ["tier", "reference", "spu", "expired", "explicit"])
def test_cached_accept_revalidates_live_source_spu_and_bindings(
    enabled, monkeypatch, block
):
    t = now() - 10
    with transaction() as db:
        accept(db)
        src = feed(db)
        ingest(db, src, [item(1, product_key="chatgpt-plus")], t)
        if block == "tier":
            db.execute(
                update(sources).where(sources.c.id == src.id).values(trust_tier="T3")
            )
        elif block == "reference":
            db.execute(
                update(sources)
                .where(sources.c.id == src.id)
                .values(price_type="reference")
            )
        elif block == "spu":
            db.execute(update(spu).where(spu.c.id == 1).values(risk_level="high"))
        elif block == "expired":
            monkeypatch.setattr(
                review_worker, "now", lambda: t + TTL_SECONDS["open_data"]
            )
        else:
            product = next(p for p in PRODUCTS if p["id"] == 1)
            monkeypatch.setitem(
                product,
                "bindings",
                product["bindings"]
                + [{"source": "dayu", "product_key": "chatgpt-plus"}],
            )
    cached()
    with transaction(False) as db:
        assert db.execute(select(quotes)).first() is None


def test_extended_domain_bindings_and_unique_catalog():
    assert len(PRODUCTS) >= 50
    assert (
        len({p["key"] for p in PRODUCTS})
        == len({p["id"] for p in PRODUCTS})
        == len(PRODUCTS)
    )
    assert len([p for p in PRODUCTS if p["category_key"] == "vps"]) >= 3
    pricing = {
        tld: {"registration": "11.99", "renewal": "20.00"}
        for tld in ("io", "me", "app")
    }
    rows = list(catalogs.porkbun({"status": "SUCCESS", "pricing": pricing}))
    assert len(rows) == 6 and {q["price_minor"] for _, q in rows} == {1199, 2000}


def test_same_spec_outlier_cannot_reduce_an_explicit_quote(enabled):
    t = now()
    with transaction() as db:
        accept(db)
        ingest(
            db,
            feed(db, "kkam"),
            [item(1, 1000, product_key="chatgpt-plus", merchant_key="kkam:1")],
            t,
        )
        ingest(db, feed(db), [item(2, 400)], t)
    cached()
    detail = enabled.get("/v1/spu/1", headers=enabled.admin).json()
    assert detail["deal"]["lowest_cents"] == 1000
    assert len(detail["quotes"]) == 2
    assert "below_median" in detail["quotes"][1]["risk_flags"]
    assert "outlier" in detail["quotes"][1]["risk_flags"]


def test_first_positive_batch_publishes_from_collector_evidence_only(enabled):
    title = "网易云黑胶VIP 单月"
    with transaction() as db:
        ingest(db, feed(db), [item(1, 1250, title=title)], now())

    def classify(request):
        [row] = json.loads(json.loads(request.content)["messages"][-1]["content"])[
            "items"
        ]
        assert set(row) == {"id", "currency", "source_type", "title"}
        verdict = {
            "id": row["id"],
            "verdict": "accept",
            "suggested_spu_key": "netease-cloud-black-vip",
            "category": "media",
            "reason": "ok",
        }
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps({"items": [verdict]})}}]
            },
        )

    review_worker.review_pending(transport=httpx.MockTransport(classify))
    cached()
    with transaction(False) as db:
        [q] = db.execute(select(quotes))
        assert (q.spu_id, q.total_cents, q.source_url) == (
            306,
            1250,
            "https://vip.dayu22.cn/goods?id=1",
        )
        assert db.scalar(select(raw_offers.c.normalize_status)) == "matched"


def test_partial_response_promotes_only_valid_non_bait_rows(enabled):
    with transaction() as db:
        ingest(
            db,
            feed(db),
            [
                item(1, 1300),
                item(2, 99, title="ChatGPT Plus 月卡 直充"),
                item(3, 1200, title="ChatGPT Plus 月付"),
            ],
            now(),
        )

    def respond(request):
        rows = json.loads(json.loads(request.content)["messages"][-1]["content"])[
            "items"
        ]
        assert len(rows) == 3
        results = [
            {
                "id": x["id"],
                "verdict": "accept",
                "suggested_spu_key": "chatgpt-plus",
                "category": "subscription" if "月付" not in x["title"] else "bad",
                "reason": "ok",
            }
            for x in rows
        ]
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps({"items": results})}}]
            },
        )

    review_worker.review_pending(transport=httpx.MockTransport(respond))
    with transaction(False) as db:
        assert len(db.execute(select(ai_review_cache)).all()) == 2
        [q] = db.execute(select(quotes))
        assert (q.merchant_key, q.total_cents, q.trust_tier) == ("dayu:1", 1300, "T2")
        assert (
            db.scalar(
                select(raw_offers.c.normalize_status).where(raw_offers.c.raw_id == "2")
            )
            == "rejected"
        )
        assert set(db.scalars(select(price_history.c.merchant_key))) == {"dayu:1"}
        assert not review_worker.meta(db, review_worker.COOLDOWN, 0)


def test_pool_title_blocked_and_does_not_starve_normal_quote(enabled):
    t = now() - 60
    pool_title = "号池站 1件也是代理价 ChatGPT Plus国内直连-月会员兑换码"
    normal_title = "ChatGPT Plus 单月直充"
    with transaction() as db:
        db.execute(
            update(sources)
            .where(sources.c.key.in_(["acg_faka_shihuiai_cn", "acg_faka_fk_ybkjs_top"]))
            .values(enabled=1, health="healthy")
        )
        shihuiai = feed(db, "acg_faka_shihuiai_cn")
        fk_ybkjs = feed(db, "acg_faka_fk_ybkjs_top")
        accept(db, title=pool_title)
        accept(db, title=normal_title)

        # 1) Historical pre-fix unmatched pool row with a cached accept verdict.
        pool_payload = {
            "title": pool_title,
            "price_cents": 2900,
            "stock_status": "in_stock",
            "delivery": "cdk",
            "source_url": "https://shihuiai.cn/goods?id=1",
            "merchant_key": "acg_faka_shihuiai_cn:1",
            "duration_days": 30,
            "currency": "CNY",
            "verified_at": t,
        }
        pool_raw_id = db.execute(
            insert(raw_offers).values(
                source_id=shihuiai.id,
                raw_id="1",
                raw_title=pool_title,
                raw_price_cents=2900,
                raw_payload=pool_payload,
                truncated=0,
                payload_hash=digest(pool_payload),
                fetched_at=t,
                normalize_status="unmatched",
                spu_id=None,
            )
        ).inserted_primary_key[0]
        pool_decision = db.execute(
            select(ai_review_cache).where(
                ai_review_cache.c.content_hash
                == ai_review.content_hash(pool_title, "kawang", "CNY")
            )
        ).one()
        assert review_quotes.promote(db, {pool_raw_id: pool_decision}, t) == []
        assert db.execute(select(quotes)).all() == []

        # 2) New ingest of the same pool title is rejected at staging time.
        ingest(
            db,
            shihuiai,
            [
                (
                    "quote",
                    {
                        "title": pool_title,
                        "raw_id": "99",
                        "merchant_key": "acg_faka_shihuiai_cn:99",
                        "source_url": "https://shihuiai.cn/goods?id=99",
                        "stock_status": "in_stock",
                        "delivery": "cdk",
                        "duration_days": 30,
                        "price_cents": 2900,
                    },
                )
            ],
            t,
        )
        # 3) Normal ¥150 quote from fk.ybkjs.top arrives for review promotion.
        ingest(
            db,
            fk_ybkjs,
            [
                (
                    "quote",
                    {
                        "title": normal_title,
                        "raw_id": "2",
                        "merchant_key": "acg_faka_fk_ybkjs_top:2",
                        "source_url": "https://fk.ybkjs.top/goods?id=2",
                        "stock_status": "in_stock",
                        "delivery": "direct",
                        "duration_days": 30,
                        "price_cents": 15000,
                    },
                )
            ],
            t,
        )

    cached()
    with transaction(False) as db:
        rows = db.execute(select(quotes)).all()
        assert len(rows) == 1
        assert (rows[0].spu_id, rows[0].merchant_key, rows[0].total_cents) == (
            1,
            "acg_faka_fk_ybkjs_top:2",
            15000,
        )
        statuses = dict(
            db.execute(select(raw_offers.c.raw_id, raw_offers.c.normalize_status)).all()
        )
        assert statuses["1"] == "rejected"
        assert statuses[None] == "rejected"
        assert statuses["2"] == "matched"
