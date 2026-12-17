"""Offline checks for the worker's optional, untrusted classifier boundary."""

import asyncio
import json
import logging
import socket

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import insert, select, update

from app.core.config import Settings, settings
from app.core.db import transaction
from app.core.schema import (
    ai_review_cache,
    price_history,
    quotes,
    raw_offers,
    sources,
    spu,
)
from app.core.security import now
from app.normalize import review_quotes
from app.normalize.ai_review import (
    content_hash,
    normalize_title,
    review_batch,
    safe_title,
)
from app.normalize.pipeline import digest, ingest


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setattr(settings, "ai_review_enabled", True)
    monkeypatch.setattr(settings, "ai_api_base", "https://review.example/v1/")
    monkeypatch.setattr(settings, "ai_api_key", SecretStr("test-only-key"))
    monkeypatch.setattr(settings, "ai_model", "test-model")


def candidate(title, source="open_data", currency="CNY"):
    return {
        "id": content_hash(title, source, currency),
        "title": title,
        "source_type": source,
        "currency": currency,
        "other": "not sent",
        "source_url": "https://site.example/item",
    }


def envelope(*items):
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": json.dumps({"items": items})}}]},
    )


def accept(row):
    return {
        "id": row["id"],
        "verdict": "accept",
        "reason": "ok",
        "suggested_spu_key": "chatgpt-plus",
        "category": "subscription",
    }


def test_defaults_and_optional_config_errors():
    enabled = {
        "ai_review_enabled": True,
        "ai_api_key": "test-only-key",
        "ai_api_base": "https://review.example/v1/",
        "ai_model": "test-model",
    }
    defaults = Settings(_env_file=None, ai_review_enabled=False)
    assert not defaults.ai_review_enabled
    assert defaults.ai_review_batch_size == 20
    assert defaults.ai_review_timeout_s == 15
    valid = Settings(_env_file=None, **enabled)
    assert valid.review_configured()
    assert "test-only-key" not in repr(valid)
    assert "review.example" not in repr(valid)
    for mistake in [
        {"ai_review_enabled": "malformed"},
        {"ai_api_key": ""},
        {"ai_model": " "},
        {"ai_review_timeout_s": "nan"},
        {"ai_review_timeout_s": "broken"},
        {"ai_review_timeout_s": 0},
        {"ai_review_timeout_s": 121},
        {"ai_review_batch_size": 0},
        {"ai_review_batch_size": 101},
        {"ai_review_batch_size": "broken"},
    ]:
        assert not Settings(_env_file=None, **(enabled | mistake)).ai_review_enabled


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "http://service.example",
        "https://localhost",
        "https://name.local",
        "https://[::1]",
        "https://[::ffff:127.0.0.1]",
        "https://[fe80::1]",
        "https://127.0.0.1",
        "https://10.0.0.1",
        "https://192.168.1.9",
        "https://169.254.169.254",
        "https://100.64.0.1",
        "https://224.0.0.1",
        "https://2130706433",
        "https://127.1",
        "https://user:secret@service.example",
        "https://service.example:bad",
        "https://service.example/v1?secret=token",
        "https://service.example/v1#frag",
        "https://service.example/../v1",
    ],
)
def test_no_network_for_invalid_config(monkeypatch, configured, bad):
    monkeypatch.setattr(settings, "ai_api_base", bad)
    assert not settings.review_configured()
    assert (
        review_batch(
            [candidate("hello")],
            transport=httpx.MockTransport(lambda req: pytest.fail("must not send")),
        )
        == {}
    )


def test_title_privacy_and_cache_identity():
    key = content_hash("Chat GPT Plus", "open_data", "CNY")
    assert len(key) == 64
    assert key == content_hash("ＣＨＡＴＧＰＴ plus", "open_data", "CNY")
    assert key != content_hash("Chat GPT Plus", "kawang", "CNY")
    assert key != content_hash("Chat GPT Plus", "open_data", "USD")
    assert safe_title("账号直充 月卡")
    assert safe_title("开源镜像加速优惠")
    for title in [
        "成品号",
        "拼 车",
        "共享账号",
        "号池站 1件也是代理价 ChatGPT Plus国内直连-月会员兑换码",
        "镜像站月卡",
        "镜像号",
        "共享池",
        "国 内 直 连",
        "付款密码：xxxx",
        "API Key=xx",
        "138 0000 0000",
        "a@b.com",
        "HTTP://site.example",
        "a" * 257,
        "Bearer mock",
        "sk-xxfakeexample",
        "Claude\u200bPro",
    ]:
        assert not safe_title(title)


def test_batched_schema_and_projection(configured, caplog):
    caplog.set_level(logging.DEBUG)
    row = candidate("Chat GPT Plus")
    headline = candidate("抽奖活动 已结束", "life_deal", "XXX")
    suggestions = [
        accept(row),
        {
            "id": headline["id"],
            "verdict": "reject",
            "reason": "expired",
            "suggested_spu_key": None,
            "category": None,
        },
    ]
    requests = []

    def mock(request):
        requests.append(request)
        return envelope(*reversed(suggestions))

    result = review_batch([row, headline], transport=httpx.MockTransport(mock))
    assert result == {
        item["id"]: {k: v for k, v in item.items() if k != "id"} for item in suggestions
    }
    [request] = requests
    assert request.method == "POST"
    assert str(request.url) == "https://review.example/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer test-only-key"
    assert "cookie" not in request.headers
    payload = json.loads(request.content)
    assert payload["model"] == "test-model"
    assert payload["response_format"]["type"] == "json_schema"
    assert payload["response_format"]["json_schema"]["strict"] is True
    projected = json.loads(payload["messages"][-1]["content"])["items"]
    assert [item["title"] for item in projected] == [
        normalize_title(x["title"]) for x in (row, headline)
    ]
    assert all(set(i) == {"title", "source_type", "currency", "id"} for i in projected)
    assert "review.example" not in caplog.text and "test-only-key" not in caplog.text


def test_isolate_invalid_or_missing_rows(configured):
    a, b = candidate("ChatGPT Plus"), candidate("Claude Pro")
    good = accept(a)
    for response in [
        envelope(good),
        envelope(good, None, 12, [], {"id": []}, {"id": b["id"]}),
        envelope(good, accept(b), accept(b)),
        envelope(accept(b), good, {"id": b["id"]}),
        envelope(good, accept(b) | {"id": "unknown"}),
        envelope(good, accept(b) | {"reason": "https://echo.invalid/"}),
        envelope(good, accept(b) | {"suggested_spu_key": "not-a-key"}),
        envelope(good, accept(b) | {"category": "media"}),
        envelope(good, accept(b) | {"verdict": "reject", "reason": "risk"}),
        envelope(good, accept(b) | {"extra": "unknown"}),
        envelope(good, accept(b) | {"category": "invented", "suggested_spu_key": None}),
        httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": '{"items":['
                            + json.dumps(good)
                            + ',{"id":"bad","id":"again"}]}'
                        }
                    }
                ]
            },
        ),
    ]:
        result = review_batch(
            [a, b], transport=httpx.MockTransport(lambda r, result=response: result)
        )
        assert result == {a["id"]: {k: v for k, v in good.items() if k != "id"}}


def test_reject_ambiguous_ids_and_invalid_envelopes(configured):
    a, b = candidate("ChatGPT Plus"), candidate("Claude Pro")
    good = accept(a)
    valid = json.dumps({"items": [good]})
    for response in [
        envelope(),
        envelope(good, good),
        envelope(good, good | {"verdict": "review", "reason": "uncertain"}),
        httpx.Response(
            200, json={"choices": [{"message": {"content": valid, "refusal": "no"}}]}
        ),
        httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": valid}, "finish_reason": "length"}]
            },
        ),
        httpx.Response(
            200,
            json={"choices": [{"message": {"content": valid[:-1] + ',"extra":1}'}}]},
        ),
        httpx.Response(
            200, json={"choices": [{"message": {"content": '{"items":[],"items":[]}'}}]}
        ),
        httpx.Response(200, text="not json"),
        httpx.Response(200, content=b"x" * (128 * 1024 + 1)),
    ]:
        assert (
            review_batch(
                [a, b], transport=httpx.MockTransport(lambda r, result=response: result)
            )
            == {}
        )


@pytest.mark.parametrize("status", [301, 401, 429, 500, "timeout", "slow"])
def test_no_retry_or_sensitive_logs(configured, status, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    attempts = []
    if status == "slow":
        monkeypatch.setattr(settings, "ai_review_timeout_s", 0.05)

    async def mock(request):
        attempts.append(request)
        if status == "timeout":
            raise httpx.ReadTimeout(f"{request.url} test-only-key")
        if status == "slow":
            await asyncio.sleep(5)
            pytest.fail("request was not cancelled")
        return httpx.Response(status, headers={"location": "https://other.example/"})

    assert review_batch([candidate("hello")], transport=httpx.MockTransport(mock)) == {}
    assert len(attempts) == 1
    assert "review.example" not in caplog.text and "test-only-key" not in caplog.text


def test_public_dns_pin_and_private_mixed_answers(configured, monkeypatch):
    sent = []
    row = candidate("ChatGPT Plus")

    class Capture(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            sent.append(request)
            return envelope(accept(row))

    ips = ["1.1.1.1", "10.0.0.1"]
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443)) for ip in ips
        ],
    )
    assert review_batch([row], transport=Capture()) == {}
    assert not sent
    ips.pop()
    assert row["id"] in review_batch([row], transport=Capture())
    [request] = sent
    assert request.url.host == "1.1.1.1"
    assert request.headers["host"] == "review.example"
    assert request.extensions["sni_hostname"] == "review.example"


def _promote_card(db, t, title, *, delivery="unknown", cents=1000, raw_id="1", days=30):
    db.execute(
        update(sources)
        .where(sources.c.key == "dayu")
        .values(enabled=1, health="healthy")
    )
    source = db.execute(select(sources).where(sources.c.key == "dayu")).one()
    row = {
        "title": title,
        "raw_id": raw_id,
        "merchant_key": f"dayu:{raw_id}",
        "source_url": f"https://vip.dayu22.cn/goods?id={raw_id}",
        "price_cents": cents,
        "stock_status": "in_stock",
        "verified_at": t,
        "delivery": delivery,
    }
    if days is not None:
        row["duration_days"] = days
    # Use genuine pending evidence (even for historical rows from before the
    # hard gate), not just the expected classifier result.
    rid = db.execute(
        insert(raw_offers).values(
            raw_title=title,
            source_id=source.id,
            raw_id=raw_id,
            raw_price_cents=cents,
            raw_payload=row,
            fetched_at=t,
            payload_hash=digest(row),
            normalize_status="unmatched",
        )
    ).inserted_primary_key[0]
    key = content_hash(title, "kawang", "CNY")
    decision = db.execute(
        select(ai_review_cache).where(ai_review_cache.c.content_hash == key)
    ).first()
    if not decision:
        db.execute(
            insert(ai_review_cache).values(
                content_hash=key,
                verdict="accept",
                reason="ok",
                suggested_spu_key="chatgpt-plus",
                category="subscription",
                reviewed_at=t,
            )
        )
        decision = db.execute(
            select(ai_review_cache).where(ai_review_cache.c.content_hash == key)
        ).one()
    return review_quotes.promote(db, {rid: decision}, t)


def test_delivery_upgrade_reuses_ai_row_and_price_guard(client):
    t = now() - 60
    title = "ChatGPT Plus 月卡"
    with transaction() as db:
        assert _promote_card(db, t, title)
        old = db.execute(select(quotes)).one()
        spec = db.scalar(select(spu.c.spec).where(spu.c.id == old.spu_id))
        assert old.delivery == "unknown" and old.spec_fingerprint == digest(
            [spec, "exact", None]
        )
        assert "ai_reviewed" in old.risk_flags
        assert not _promote_card(db, t + 1, title + " 官方直充", cents=1501)
        assert db.execute(select(quotes)).one() == old
        assert _promote_card(db, t + 2, title + " 官方直充")
        upgraded = db.execute(select(quotes)).one()
        assert (upgraded.id, upgraded.delivery, upgraded.spec_fingerprint) == (
            old.id,
            "direct",
            digest([spec, "exact", "direct"]),
        )
        assert len(db.execute(select(price_history)).all()) == 1
        assert (
            db.scalars(select(raw_offers.c.raw_payload)).all()[-1]["delivery"]
            == "unknown"
        )
    deal = client.get("/v1/deals", headers=client.admin).json()["items"][0]
    assert deal["delivery_type"] == "direct" and not deal["reference_only"]


def test_mixed_methods_stay_unknown_and_upstream_terms_win(client):
    with transaction() as db:
        t = now()
        assert _promote_card(db, t, "ChatGPT Plus 月卡 卡密+直充")
        assert _promote_card(
            db, t, "ChatGPT Plus 月卡 官方直充", delivery="cdk", raw_id="2"
        )
        assert _promote_card(
            db, t, "ChatGPT Plus 月卡 兑换码", delivery=None, raw_id="3"
        )
        assert dict(
            db.execute(select(quotes.c.merchant_key, quotes.c.delivery)).all()
        ) == {"dayu:1": "unknown", "dayu:2": "cdk", "dayu:3": "cdk"}


def test_credentials_never_promote_even_with_explicit_delivery(client):
    with transaction() as db:
        t = now()
        for i, risk in enumerate(["共享号", "成品号", "首登", "拼车", "凭据"], 1):
            for delivery in ("unknown", "direct", "cdk"):
                assert not _promote_card(
                    db,
                    t,
                    f"ChatGPT Plus 月卡 {risk} 官方直充",
                    delivery=delivery,
                    raw_id=str(i),
                )
        # Explicit catalog bindings are not a back door around the first-login gate.
        src = db.execute(select(sources).where(sources.c.key == "kkam")).one()
        ingest(
            db,
            src,
            [
                (
                    "quote",
                    {
                        "title": "ChatGPT Plus 首登 月卡",
                        "product_key": "chatgpt-plus",
                        "merchant_key": "kkam:98",
                        "raw_id": "98",
                        "delivery": "direct",
                        "price_cents": 1200,
                        "stock_status": "in_stock",
                        "source_url": "https://vip.kkam.cn/",
                    },
                )
            ],
            t,
        )
        assert not db.execute(select(quotes)).first()
        assert not db.execute(select(price_history)).first()
        assert (
            db.execute(select(raw_offers).order_by(raw_offers.c.id.desc()))
            .first()
            .normalize_status
            == "rejected"
        )


def test_explicit_month_is_not_an_assumed_default(client):
    with transaction() as db:
        t = now()
        assert _promote_card(db, t, "ChatGPT Plus 兑换码 月卡", days=None)
        assert not _promote_card(db, t, "ChatGPT Plus 兑换码", days=None, raw_id="2")
        assert not _promote_card(db, t, "ChatGPT Plus 月卡 直充", days=90, raw_id="3")
        assert "duration_days" not in db.scalar(
            select(raw_offers.c.raw_payload).order_by(raw_offers.c.id)
        )
        assert db.execute(select(quotes)).one().delivery == "cdk"


def test_explicitly_bound_half_year_is_not_a_monthly_offer(client):
    with transaction() as db:
        src = db.execute(select(sources).where(sources.c.key == "kkam")).one()
        ingest(
            db,
            src,
            [
                (
                    "quote",
                    {
                        "title": "ChatGPT Plus 半年付月卡 直充",
                        "raw_id": "96",
                        "merchant_key": "kkam:96",
                        "product_key": "chatgpt-plus",
                        "price_cents": 900,
                        "stock_status": "in_stock",
                        "delivery": "direct",
                        "duration_days": 30,
                        "source_url": "https://vip.kkam.cn/",
                    },
                )
            ],
            now(),
        )
        assert db.execute(select(quotes)).one().spec_match == "nonstandard"
        assert not db.execute(select(price_history)).first()
