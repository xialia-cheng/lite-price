"""Public KKAM form searches. All requests are offline and all waits use a fake clock."""

from itertools import pairwise
from pathlib import Path
from random import Random
from urllib.parse import parse_qsl

import httpx
import pytest

from app.catalog.registry import endpoints
from app.collectors import adapters
from app.collectors.membership import PublicListingsUnavailable
from app.core.config import settings

URL = "https://vip.kkam.cn/inside/getGoods"
MIRROR = "https://tysqu.com/inside/getGoods"
GOODS = Path("tests/fixtures/batch3/kkam_goods.json")
NULL_PAGE = {"cutPage": {"AllCount": 0}, "goodsList": None}


@pytest.fixture
def clock(monkeypatch):
    now = [0]

    def advance(seconds):
        now[0] += seconds

    reader = adapters.Adapter
    monkeypatch.setattr(reader, "last", {})
    monkeypatch.setattr(
        adapters,
        "Adapter",
        lambda client, **kw: reader(client, lambda: now[0], advance, **kw),
    )
    return now


def test_keywords_first_page_only_and_dedup(clock, monkeypatch):
    monkeypatch.setattr(settings, "collector_params", {"kkam": {"NowPage": "528"}})
    seen = []

    def send(request):
        assert request.method == "POST"
        assert (
            "authorization" not in request.headers and "cookie" not in request.headers
        )
        assert str(request.url) == URL
        assert request.headers["content-type"] == "application/x-www-form-urlencoded"
        page, size, word = parse_qsl(request.content.decode(), keep_blank_values=True)
        assert page == ("NowPage", "1") and size == ("EveryPage", "20")
        assert word[0] == "keyWord"
        seen.append((clock[0], word[1]))
        if word[1] == "GPT":
            return httpx.Response(200, json=NULL_PAGE)
        if word[1] in {"腾讯视频", "优酷"}:
            return httpx.Response(200, content=GOODS.read_bytes())
        return httpx.Response(
            200, json={"goodsList": []}, headers={"Set-Cookie": "session=test"}
        )

    quality = {}
    with httpx.Client(
        transport=httpx.MockTransport(send),
        auth=("test", "key"),
        headers={"Authorization": "unused"},
        params={"test": "do-not-forward"},
    ) as client:
        records = adapters.collect(
            "kkam", ["https://vip.kkam.cn/"], client, quality=quality
        )
    assert [t for t, _ in seen] == list(range(0, 80, 5))
    assert {word for _, word in seen} == {
        "GPT",
        "Claude",
        "Cursor",
        "Gemini",
        "Perplexity",
        "百度网盘",
        "夸克",
        "阿里云盘",
        "迅雷",
        "WPS",
        "Notion",
        "Microsoft",
        "哔哩哔哩",
        "爱奇艺",
        "腾讯视频",
        "优酷",
    }
    assert [(row["merchant_key"], row["price_cents"]) for _, row in records] == [
        ("kkam:101", 13995),
        ("kkam:102", 2350),
    ]
    assert quality["fetched"] == 3
    assert {"term": "腾讯音乐", "count": 1} in quality["unmatched_top"]


@pytest.mark.parametrize("page", [{"data": {"goodsList": []}}, NULL_PAGE])
def test_all_empty_only_fails_after_final_keyword(clock, page):
    seen = []

    def send(request):
        seen.append(request)
        return httpx.Response(200, json=page)

    with (
        httpx.Client(transport=httpx.MockTransport(send)) as client,
        pytest.raises(PublicListingsUnavailable, match="no_matching_products"),
    ):
        adapters.collect("kkam", [URL], client)
    assert len(seen) == 16


@pytest.mark.parametrize("page", [{"cutPage": {"AllCount": 0}}, {"goodsList": {}}])
def test_invalid_page_is_not_an_empty_search(clock, page):
    def send(request):
        return httpx.Response(200, json=page)

    with (
        httpx.Client(transport=httpx.MockTransport(send)) as client,
        pytest.raises(PublicListingsUnavailable, match="json_no_list"),
    ):
        adapters.collect("kkam", [URL], client)


def test_unmatched_terms_are_bounded_and_redacted(clock):
    def send(request):
        return httpx.Response(
            200,
            json={
                "goodsList": [
                    {
                        "Gid": 123,
                        "Name": "腾讯音乐 VIP 月卡 private@example.org",
                        "SalePrice": 10,
                    }
                ]
            },
        )

    quality = {}
    with (
        httpx.Client(transport=httpx.MockTransport(send)) as client,
        pytest.raises(PublicListingsUnavailable, match="no_matching_products"),
    ):
        adapters.collect("kkam", [URL], client, quality=quality)
    assert quality["fetched"] == 1
    assert 0 < len(quality["unmatched_top"]) <= 10
    assert {"term": "腾讯音乐", "count": 1} in quality["unmatched_top"]
    assert "private" not in str(quality)


@pytest.mark.parametrize("status", [302, 307, 403, 429])
def test_stop_on_redirect_or_block_even_after_matching(clock, status):
    seen = []

    def send(request):
        seen.append(request)
        if len(seen) == 1:
            return httpx.Response(200, content=GOODS.read_bytes())
        return httpx.Response(status, headers={"location": "https://other.invalid/"})

    with (
        httpx.Client(
            transport=httpx.MockTransport(send), follow_redirects=True
        ) as client,
        pytest.raises(httpx.HTTPStatusError) as caught,
    ):
        adapters.collect("kkam", [URL], client)
    assert caught.value.response.status_code == status
    assert [str(r.url) for r in seen] == [URL, URL]


def test_query_and_retry_budget(clock, monkeypatch):
    # Seed 0 exercises a 4.999999999999996s subtraction on the fake clock.
    monkeypatch.setattr(adapters, "random", Random(0))
    seen = []

    def send(request):
        seen.append(clock[0])
        if len(seen) % 2:
            return httpx.Response(503)
        return httpx.Response(200, json={"goodsList": []})

    with (
        httpx.Client(transport=httpx.MockTransport(send)) as client,
        pytest.raises(ValueError, match="budget"),
    ):
        adapters.collect("kkam", [URL], client)
    assert len(seen) == 25
    assert all(b - a >= 5 - 1e-9 for a, b in pairwise(seen))


def test_adapter_hard_limit_for_forms(clock):
    seen = []

    def send(request):
        seen.append(request)
        return httpx.Response(200, json={})

    with httpx.Client(transport=httpx.MockTransport(send)) as client:
        reader = adapters.Adapter(client, guest=True)
        for _ in range(50):
            reader.read(URL, form={"NowPage": "1", "EveryPage": "20", "keyWord": "GPT"})
        with pytest.raises(ValueError, match="budget"):
            reader.read(URL, form={"NowPage": "1", "EveryPage": "20", "keyWord": "GPT"})
    assert len(seen) == 50


def test_standby_and_endpoint_restrictions(clock, monkeypatch):
    monkeypatch.setattr(settings, "kkam_url", URL)
    monkeypatch.setattr(settings, "kkam_tysqu_url", MIRROR)
    assert endpoints()["kkam"] == [URL]
    assert endpoints()["kkam_tysqu"] == []
    monkeypatch.setattr(settings, "kkam_url", "")
    assert endpoints()["kkam_tysqu"] == [MIRROR]

    def send(request):
        assert request.method == "POST" and str(request.url) == MIRROR
        return httpx.Response(200, content=GOODS.read_bytes())

    with httpx.Client(transport=httpx.MockTransport(send)) as client:
        for unsafe in ("http://vip.kkam.cn", URL + "?key=1", URL + "/order", MIRROR):
            with pytest.raises(ValueError, match="URL"):
                adapters.collect("kkam", [unsafe], client)
        reader = adapters.Adapter(client, guest=True)
        first = {"NowPage": "1", "EveryPage": "20", "keyWord": "GPT"}
        for invalid in (
            {"NowPage": "2"},
            {"EveryPage": "21"},
            {"keyWord": ""},
            {"order": "1"},
        ):
            with pytest.raises(ValueError, match="public KKAM"):
                reader.read(URL, form=first | invalid)
        assert len(adapters.collect("kkam_tysqu", [MIRROR], client)) == 2
