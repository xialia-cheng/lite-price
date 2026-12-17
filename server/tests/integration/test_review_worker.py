"""Exercise the scheduler, a real SQLite cache and the unmodified public contract."""

import asyncio
import json

import httpx
import pytest
from apscheduler.schedulers.blocking import BlockingScheduler
from pydantic import SecretStr
from sqlalchemy import insert, select, update

from app import life_deals, worker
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
)
from app.core.security import now
from app.normalize import ai_review
from app.normalize import review_worker as job
from app.normalize.pipeline import ingest

BASE = "https://review.example/v1"
KEY = "synthetic-review-key"


@pytest.fixture
def configured(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_review_enabled", True)
    monkeypatch.setattr(settings, "ai_api_base", BASE)
    monkeypatch.setattr(settings, "ai_api_key", SecretStr(KEY))
    monkeypatch.setattr(settings, "ai_model", "mock")
    monkeypatch.setattr(settings, "ai_review_batch_size", 20)
    with transaction() as db:
        db.execute(
            update(sources)
            .where(sources.c.key.in_(["xianbao", "kkam", "steam"]))
            .values(enabled=1)
        )
    return client


def source(db, key):
    return db.execute(select(sources).where(sources.c.key == key)).one()


def raw(db, title, currency="CNY", key="kkam"):
    db.execute(
        insert(raw_offers).values(
            source_id=source(db, key).id,
            raw_title=title,
            raw_price_cents=314,
            raw_payload={"currency": currency, "private": "never-export-this"},
            normalize_status="unmatched",
            payload_hash="raw-hash",
            fetched_at=now(),
        )
    )


def headlines(db, *titles):
    t = now()
    items = [
        (
            "life",
            {
                "id": f"xianbao:{i}",
                "title": title,
                "source_url": f"https://new.xianbao.fun/haodan/{i}.html",
                "published_at": t - 10,
            },
        )
        for i, title in enumerate(titles, 1)
    ]
    life_deals.replace_snapshot(db, source(db, "xianbao"), items, t)


def decision(item):
    reject = item["title"] == "广告" or item["source_type"] == "life_deal"
    return {
        "id": item["id"],
        "verdict": "reject" if reject else "accept",
        "suggested_spu_key": None if reject else "chatgpt-plus",
        "category": None if reject else "subscription",
        "reason": "advertisement" if reject else "ok",
    }


def inputs(req):
    return json.loads(json.loads(req.content)["messages"][-1]["content"])["items"]


def answer(req):
    payload = json.dumps({"items": [decision(x) for x in reversed(inputs(req))]})
    return httpx.Response(200, json={"choices": [{"message": {"content": payload}}]})


def test_schedule_and_no_key(configured, monkeypatch):
    def scheduled():
        scheduler = BlockingScheduler()
        worker.register_jobs(scheduler)
        return [
            j
            for j in scheduler.get_jobs()
            if j.func in (job.review_pending, worker.shadow_pending)
        ]

    monkeypatch.setattr(settings, "ai_shadow_enabled", False)
    [legacy] = scheduled()
    assert legacy.func is job.review_pending
    assert legacy.max_instances == 1 and legacy.coalesce
    monkeypatch.setattr(settings, "ai_shadow_enabled", True)
    [scheduled_job] = scheduled()
    assert scheduled_job.func is worker.shadow_pending
    monkeypatch.setattr(
        job, "_tick", lambda _: pytest.fail("Legacy writer during shadow")
    )
    job.review_pending()
    assert scheduled_job.max_instances == 1 and scheduled_job.coalesce
    monkeypatch.setattr(settings, "ai_api_key", SecretStr(""))
    assert not scheduled()
    job.review_pending(transport=httpx.MockTransport(lambda _: pytest.fail("No key")))
    monkeypatch.setattr(settings, "ai_api_key", SecretStr(KEY))
    monkeypatch.setattr(settings, "ai_review_enabled", False)
    assert not scheduled()


def test_review_cache_risk_etag_and_no_promotion(configured, caplog):
    with transaction() as db:
        raw(db, "Ｃhat GPT Plus")
        raw(db, "chatgptplus")
        raw(db, "chatgptplus", currency="USD")
        raw(db, "chatgptplus", key="steam")
        raw(db, "共享号")
        raw(db, "成 品 号")
        raw(db, "裸账号")
        raw(db, "卖号")
        raw(db, "广告")
        raw(db, "电话 138 1234 5678")
        raw(db, "联系 private@example.com")
        raw(db, "访问 https://secret.example")
        headlines(db, "CHAT GPT PLUS", "共享号")
        # An explicit T1 offer and official anchor must never enter this lane.
        steam = source(db, "steam")
        ingest(
            db,
            steam,
            [
                (
                    "quote",
                    {
                        "title": "official game",
                        "product_key": "steam-1091500",
                        "price_cents": 999,
                    },
                ),
                (
                    "official",
                    {
                        "product_key": "official",
                        "region": "CN",
                        "channel": "official",
                        "price_minor": 1300,
                        "currency": "CNY",
                    },
                ),
            ],
            now(),
        )
        offers = db.execute(select(quotes)).all()
        anchors = db.execute(select(official_prices)).all()
        assert offers and anchors

    def latest(**extra):
        return configured.get("/v1/life-deals", headers={**configured.admin, **extra})

    first = latest()
    assert len(first.json()["items"]) == 1
    requested = []

    def send(req):
        # If HTTP ran inside a write transaction this step would deadlock.
        worker.heartbeat()
        requested.append(inputs(req))
        return answer(req)

    transport = httpx.MockTransport(send)
    job.review_pending(transport=transport)
    assert len(requested) == 1
    batch = requested[0]
    assert len(batch) == 5
    assert {r["title"] for r in batch} == {"chatgptplus", "广告"}
    assert all(set(r) == {"id", "title", "currency", "source_type"} for r in batch)
    assert {(r["source_type"], r["currency"]) for r in batch} == {
        ("life_deal", "XXX"),
        ("kawang", "CNY"),
        ("kawang", "USD"),
        ("open_data", "CNY"),
    }
    second = latest(**{"If-None-Match": first.headers["etag"]})
    assert second.status_code == 200 and second.json() == {"items": []}
    with transaction() as db:
        assert db.execute(select(quotes)).all() == offers
        assert db.execute(select(official_prices)).all() == anchors
        cache = db.execute(select(ai_review_cache)).all()
        assert len(cache) == 5
        suggested = next(
            r
            for r in cache
            if r.content_hash
            == ai_review.content_hash("chat GPT plus", "kawang", "CNY")
        )
        assert (suggested.suggested_spu_key, suggested.category) == (
            "chatgpt-plus",
            "subscription",
        )
        rejected = set(
            db.scalars(
                select(raw_offers.c.raw_title).where(
                    raw_offers.c.normalize_status == "rejected"
                )
            )
        )
        assert rejected == {"成 品 号", "裸账号", "共享号", "卖号", "广告"}
        assert all(
            row.spu_id is None
            for row in db.execute(
                select(raw_offers).where(raw_offers.c.normalize_status == "unmatched")
            )
        )
        headlines(db, "Chat gpt PLUS")
        raw(db, "广 告")
    # Snapshot replacement and a fresh unmatched row reuse the cache immediately.
    assert latest().json()["items"] == []
    job.review_pending(transport=transport)
    assert len(requested) == 1
    with transaction(False) as db:
        assert (
            db.scalar(
                select(raw_offers.c.normalize_status).where(
                    raw_offers.c.raw_title == "广 告"
                )
            )
            == "rejected"
        )
        audit = list(
            db.scalars(
                select(audit_log.c.detail).where(audit_log.c.action == "ai_review")
            )
        )
        assert len(audit) == 2
        assert json.loads(audit[0])["verdicts"] == {"accept": 3, "reject": 2}
        for forbidden in [
            BASE,
            KEY,
            "chatgptplus",
            "never-export-this",
            "private@example.com",
        ]:
            assert forbidden not in "".join(audit) + caplog.text


def test_fresh_accept_cannot_override_variant_or_price_rules(configured):
    with transaction() as db:
        raw(db, "ChatGPT Pro 月卡")
        raw(db, "ChatGPT Plus 租用")
        raw(db, "ChatGPT Plus 月卡")
        raw(db, "ChatGPT Plus 直充")
        db.execute(
            update(raw_offers)
            .where(raw_offers.c.raw_title == "ChatGPT Plus 月卡")
            .values(raw_price_cents=99, raw_payload={"fee_cents": 50})
        )
        db.execute(
            update(raw_offers)
            .where(raw_offers.c.raw_title == "ChatGPT Plus 直充")
            .values(raw_payload={"shipping_cents": -1})
        )

    job.review_pending(transport=httpx.MockTransport(answer))
    job.review_pending(transport=httpx.MockTransport(lambda _: pytest.fail("requeued")))
    with transaction(False) as db:
        assert list(db.scalars(select(ai_review_cache.c.verdict))) == ["accept"] * 4
        assert (
            list(db.scalars(select(raw_offers.c.normalize_status))) == ["rejected"] * 4
        )
        assert not db.execute(select(quotes)).first()
        assert not db.execute(select(price_history)).first()
        [event] = db.scalars(
            select(audit_log.c.detail).where(audit_log.c.action == "ai_review")
        )
        detail = json.loads(event)
        assert detail["rule_rejected"] == detail["rejected_raw"] == 4
        assert not detail["promoted"]
        assert "ChatGPT" not in event and "never-export-this" not in event


def test_rule_gate_checks_current_identity_and_currency(configured):
    with transaction() as db:
        raw(db, "ChatGPT Pro 月卡")
        raw(db, "ChatGPT Plus 月卡", currency="USD")
        db.execute(update(raw_offers).values(raw_price_cents=10))

    def respond(request):
        with transaction() as db:
            db.execute(
                update(raw_offers)
                .where(raw_offers.c.raw_title == "ChatGPT Pro 月卡")
                .values(raw_title="replacement")
            )
        return answer(request)

    job.review_pending(transport=httpx.MockTransport(respond))
    with transaction(False) as db:
        assert (
            list(db.scalars(select(raw_offers.c.normalize_status))) == ["unmatched"] * 2
        )
        event = db.scalar(
            select(audit_log.c.detail).where(audit_log.c.action == "ai_review")
        )
        assert json.loads(event)["rule_rejected"] == 0
        assert not db.execute(select(quotes)).first()


@pytest.mark.parametrize("failure", ["timeout", "throttle", "malformed"])
def test_rules_survive_outage_and_retry(configured, monkeypatch, caplog, failure):
    t = now()
    calls = []

    def fail(req):
        calls.append(1)
        if failure == "timeout":
            raise httpx.ReadTimeout(BASE + KEY)
        if failure == "throttle":
            return httpx.Response(429, text=KEY)
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "not JSON"}}]}
        )

    with transaction() as db:
        raw(db, "pending")
        headlines(db, "免费早餐")
    monkeypatch.setattr(job, "now", lambda: t)
    for _ in range(2):
        job.review_pending(transport=httpx.MockTransport(fail))
    assert calls == [1]
    with transaction(False) as db:
        assert len(life_deals.latest(db, t)) == 1
        assert db.execute(select(raw_offers)).one().normalize_status == "unmatched"
        assert not db.execute(select(ai_review_cache)).all()
        audit = db.scalar(
            select(audit_log.c.detail).where(audit_log.c.action == "ai_review")
        )
        assert json.loads(audit)["fallback"]
        assert BASE not in audit + caplog.text and KEY not in audit + caplog.text
    monkeypatch.setattr(job, "now", lambda: t + 301)
    job.review_pending(transport=httpx.MockTransport(answer))
    with transaction(False) as db:
        assert len(db.execute(select(ai_review_cache)).all()) == 2


def test_cursor_and_batches(configured, monkeypatch):
    monkeypatch.setattr(job, "PAGE", 2)
    monkeypatch.setattr(settings, "ai_review_batch_size", 1)
    with transaction() as db:
        for title in ["A", "a", "B", "C", "D", "D"]:
            raw(db, title)
    batches = []

    def send(req):
        batches.append([r["title"] for r in inputs(req)])
        return answer(req)

    for _ in range(9):
        job.review_pending(transport=httpx.MockTransport(send))
    assert batches == [["a"], ["b"], ["c"], ["d"]]


def test_stale_reply_cannot_overwrite_concurrent_match(configured):
    with transaction() as db:
        raw(db, "广告")

    def send(req):
        with transaction() as db:
            db.execute(update(raw_offers).values(normalize_status="matched", spu_id=1))
        return answer(req)

    job.review_pending(transport=httpx.MockTransport(send))
    with transaction(False) as db:
        assert db.execute(select(raw_offers)).one().normalize_status == "matched"


def test_failed_batch_rotates_and_disable_preserves_reject(configured, monkeypatch):
    t = now()
    monkeypatch.setattr(settings, "ai_review_batch_size", 1)
    monkeypatch.setattr(job, "now", lambda: t)
    with transaction() as db:
        headlines(db, "优惠")
        raw(db, "another")
    requested = []

    def reply(req):
        requested.append(inputs(req)[0]["title"])
        if len(requested) == 1:
            return httpx.Response(200, json={})
        return answer(req)

    transport = httpx.MockTransport(reply)
    job.review_pending(transport=transport)
    t += 301
    job.review_pending(transport=transport)
    job.review_pending(transport=transport)
    assert requested == ["优惠", "another", "优惠"]
    monkeypatch.setattr(settings, "ai_review_enabled", False)
    with transaction(False) as db:
        assert not life_deals.latest(db, t)


def test_partial_batch_retries_only_unresolved_ids_next_tick(configured, monkeypatch):
    monkeypatch.setattr(settings, "ai_review_batch_size", 2)
    with transaction() as db:
        for title in ["a", "b", "c", "d", "e"]:
            raw(db, title)
    batches = []

    def respond(req):
        rows = inputs(req)
        batches.append([r["title"] for r in rows])
        if len(batches) == 1:
            payload = json.dumps({"items": [decision(rows[0]), {"id": rows[1]["id"]}]})
            return httpx.Response(
                200, json={"choices": [{"message": {"content": payload}}]}
            )
        return answer(req)

    transport = httpx.MockTransport(respond)
    job.review_pending(transport=transport)
    assert batches == [["a", "b"], ["c", "d"], ["e"]]
    with transaction(False) as db:
        assert not job.meta(db, job.COOLDOWN, 0)
        assert len(db.execute(select(ai_review_cache)).all()) == 4
        event = json.loads(
            db.scalar(
                select(audit_log.c.detail).where(audit_log.c.action == "ai_review")
            )
        )
        assert event["unresolved"] == 1 and not event["fallback"]
    job.review_pending(transport=transport)
    assert len(batches) == 4 and batches[-1] == ["b"]


def test_tick_batch_cap_and_total_deadline(configured, monkeypatch):
    monkeypatch.setattr(settings, "ai_review_batch_size", 1)
    monkeypatch.setattr(settings, "ai_review_timeout_s", 15)
    with transaction() as db:
        for n in range(9):
            raw(db, f"offer{n}")
    elapsed = 0
    monkeypatch.setattr(job, "monotonic", lambda: elapsed)
    budgets = []

    def send(req):
        nonlocal elapsed
        budgets.append(req.extensions["timeout"]["read"])
        if len(budgets) == 5:
            elapsed += job.TICK_BUDGET_S - 3
        elif len(budgets) == 6:
            elapsed += 3
        return answer(req)

    transport = httpx.MockTransport(send)
    job.review_pending(transport=transport)
    assert budgets == [15] * 4
    job.review_pending(transport=transport)
    assert budgets == [15] * 5 + [3]
    with transaction(False) as db:
        assert not job.meta(db, job.COOLDOWN, 0)
        assert len(db.execute(select(ai_review_cache)).all()) == 6


def test_long_review_timeout_is_not_cut_to_45_seconds(configured, monkeypatch):
    monkeypatch.setattr(settings, "ai_review_timeout_s", 90.0)
    monkeypatch.setattr(settings, "ai_review_batch_size", 1)
    elapsed = 0.0
    monkeypatch.setattr(job, "monotonic", lambda: elapsed)
    with transaction() as db:
        raw(db, "first")
        raw(db, "second")
    budgets = []

    def send(req):
        nonlocal elapsed
        budgets.append(req.extensions["timeout"]["read"])
        elapsed += 90.0
        return answer(req)

    job.review_pending(transport=httpx.MockTransport(send))
    assert budgets == [90.0]  # the next batch must wait for the next tick


def test_later_batch_failure_keeps_commits_and_cools_down(configured, monkeypatch):
    monkeypatch.setattr(settings, "ai_review_batch_size", 1)
    with transaction() as db:
        for title in ("a", "b", "c"):
            raw(db, title)
    calls = []

    def send(req):
        calls.append(inputs(req)[0]["title"])
        return answer(req) if len(calls) == 1 else httpx.Response(429)

    transport = httpx.MockTransport(send)
    job.review_pending(transport=transport)
    job.review_pending(transport=transport)
    assert calls == ["a", "b"]
    with transaction(False) as db:
        [hit] = db.execute(select(ai_review_cache))
        assert hit.content_hash == ai_review.content_hash("a", "kawang", "CNY")
        assert int(job.meta(db, job.COOLDOWN, 0)) > now()


def test_review_cancellation_is_not_a_provider_failure(configured):
    with transaction() as db:
        raw(db, "pending")

    async def cancel(req):
        raise asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        job.review_pending(transport=httpx.MockTransport(cancel))
    with transaction(False) as db:
        assert not job.meta(db, job.COOLDOWN, 0)
        assert not db.execute(select(ai_review_cache)).all()


@pytest.mark.parametrize("size", [1, 2, 5, 20])
def test_raw_offers_keep_capacity_under_headline_burst(configured, monkeypatch, size):
    monkeypatch.setattr(settings, "ai_review_batch_size", size)
    with transaction() as db:
        headlines(db, *(f"外卖优惠{i}" for i in range(40)))
        for i in range(250):
            raw(db, f"测试会员{i}月卡")
    batches = []

    def send(req):
        batches.append(inputs(req))
        return answer(req)

    job.review_pending(transport=httpx.MockTransport(send))
    assert len(batches) == job.MAX_BATCHES
    assert all(len(batch) == size for batch in batches)
    submitted = [item for batch in batches for item in batch]
    assert len({item["id"] for item in submitted}) == len(submitted)
    assert (
        sum(item["source_type"] == "kawang" for item in submitted)
        >= len(submitted) // 2
    )
    assert any(item["source_type"] == "life_deal" for item in submitted)
