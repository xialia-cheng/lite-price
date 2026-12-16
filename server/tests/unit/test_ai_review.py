"""Offline checks for the worker's optional, untrusted classifier boundary."""

import asyncio
import json
import logging
import socket

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import Settings, settings
from app.normalize.ai_review import (
    content_hash,
    normalize_title,
    review_batch,
    safe_title,
)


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
