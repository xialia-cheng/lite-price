import httpx
import pytest
from pydantic import SecretStr

from app.collectors import adapters
from app.collectors.membership import PublicListingsUnavailable
from app.core.config import settings

URL = "https://vip.cccsup.com/front/goods/goods_list"


def test_signature_uses_rounding_and_suffix():
    assert adapters._diy_signature("demo-key", 1800000000.5) == (
        "938022213d81ee81145c0debd647d9791800000001"
    )
    assert adapters._diy_signature("demo-key", 1800000000.499).endswith("1800000000")
    with pytest.raises(PublicListingsUnavailable, match="diy_clock_invalid"):
        adapters._diy_signature("demo-key", 500)


@pytest.mark.parametrize(
    ("url", "keyword", "params"),
    [
        (URL, None, {}),
        (URL, "", None),
        (URL, "unknown", None),
        (URL, "爱奇艺", {"page": 2}),
        (URL + "?keyword=", "爱奇艺", None),
        ("https://not-a-shop.invalid/front/goods/goods_list", "爱奇艺", None),
    ],
)
def test_diy_cannot_send_unbounded_or_offsite_request(url, keyword, params):
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: pytest.fail("network"))
    ) as client:
        reader = adapters.Adapter(client, guest=True)
        with pytest.raises(ValueError, match="public DIY keyword"):
            reader.read(url, diy_keyword=keyword, params=params)


@pytest.mark.parametrize("codes", [(429, 503, 200), (400,), (404,), (403,)])
def test_diy_retries_only_rate_limit_or_transient_status(monkeypatch, codes):
    monkeypatch.setattr(settings, "cccsup_sign_key", SecretStr("demo-key"))
    monkeypatch.setattr(adapters.Adapter, "last", {})
    monkeypatch.setattr(adapters.random, "random", lambda: 0)
    tick = [1800000000.0]
    monkeypatch.setattr(adapters, "_diy_time", lambda: tick[0])
    calls = []

    def handler(request):
        code = codes[len(calls)]
        calls.append((tick[0], request.headers["sign"]))
        return httpx.Response(
            code, json={}, headers={"Retry-After": "8"} if code == 429 else {}
        )

    def sleep(delay):
        tick[0] += delay

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        reader = adapters.Adapter(
            client, clock=lambda: tick[0], sleep=sleep, guest=True
        )
        if len(codes) == 1:
            with pytest.raises(httpx.HTTPStatusError):
                reader.read(URL, diy_keyword="爱奇艺")
        else:
            assert reader.read(URL, diy_keyword="爱奇艺") == {}
        assert reader.remaining == 50 - len(codes)
    assert len(calls) == len(codes)
    assert all(sign.endswith(str(int(t))) for t, sign in calls)
    if len(codes) > 1:
        assert [t for t, _ in calls] == [1800000000.0, 1800000008.0, 1800000028.0]


def test_diy_budget_is_shared_across_keywords_and_retries(monkeypatch):
    monkeypatch.setattr(settings, "cccsup_sign_key", SecretStr("demo-key"))
    monkeypatch.setattr(adapters.Adapter, "last", {})
    calls, tick = [], [0.0]

    def handler(request):
        calls.append(request.url.params["keyword"])
        return httpx.Response(429)

    def sleep(delay):
        tick[0] += delay

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        reader = adapters.Adapter(
            client, clock=lambda: tick[0], sleep=sleep, guest=True
        )
        reader.remaining = 2
        with pytest.raises(ValueError, match="Request budget exhausted"):
            reader.read(URL, diy_keyword="百度网盘")
        with pytest.raises(ValueError, match="Request budget exhausted"):
            reader.read(URL, diy_keyword="爱奇艺")
    assert calls == ["百度网盘"] * 2
