"""Synthetic search responses only. No fixture asserts a live host's template."""

import json
from itertools import pairwise
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from app.catalog import registry
from app.catalog.registry import (
    HTML_CARD_HOSTS,
    HTML_CARD_KEYS,
    endpoints,
    meta,
    sync,
    validate_url,
)
from app.collectors import adapters, jobs
from app.collectors.membership import PublicListingsUnavailable
from app.core.config import settings
from app.core.db import engine
from app.core.schema import collector_runs, quotes, raw_offers, sources
from app.normalize.policy import market_rows

FILES = Path("tests/fixtures/html_cards")
CLASSIC, KAMI = "classic.example.org", "kami.example.org"


@pytest.fixture(autouse=True)
def synthetic_html_hosts(monkeypatch):
    for host in (CLASSIC, KAMI):
        key = "card_" + host.replace(".", "_")
        monkeypatch.setitem(HTML_CARD_HOSTS, key, host)
        monkeypatch.setitem(HTML_CARD_KEYS, host, key)
    guest_sources = registry.GUEST_SOURCES | frozenset(HTML_CARD_HOSTS)
    for module in (registry, jobs, adapters):
        monkeypatch.setattr(module, "GUEST_SOURCES", guest_sources)
    monkeypatch.setattr(jobs, "DAILY_SOURCES", jobs.DAILY_SOURCES | guest_sources)


SPEC = {
    "template": "dujiao_classic",
    "currency": "CNY",
    "path": "/goods/search",
    "keyword": "q",
}
EMPTY = "<p>暂无搜索结果</p>"


@pytest.fixture
def searches(monkeypatch):
    config = {CLASSIC: SPEC, KAMI: dict(SPEC, template="kami_web", keyword="keyword")}
    monkeypatch.setattr(settings, "card_html_searches", json.dumps(config))
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    init = adapters.Adapter.__init__
    sleeps = []

    def fake_clock(self, client, **kwargs):
        init(self, client, lambda: sum(sleeps), sleeps.append, **kwargs)

    monkeypatch.setattr(adapters.Adapter, "__init__", fake_clock)
    return config, sleeps


@pytest.mark.parametrize("host", [CLASSIC, KAMI])
def test_site_round_and_visible_guest_prices(client, searches, host):
    config, sleeps = searches
    key = HTML_CARD_KEYS[host]
    spec = config[host]
    template = spec["template"]
    requests = []

    def respond(request):
        assert request.method == "GET"
        assert not {"authorization", "cookie", "sign"}.intersection(request.headers)
        assert request.url.host == host and request.url.path == spec["path"]
        keyword = request.url.params[spec["keyword"]]
        assert keyword and dict(request.url.params) == {
            spec["keyword"]: keyword,
            "page": "1",
        }
        requests.append((keyword, sum(sleeps)))
        if keyword == "爱奇艺":
            page = (FILES / f"{template}.html").read_text()
        elif keyword == "GPT":
            slug = "/buy/24" if host == CLASSIC else "/products/gpt-enterprise"
            page = f'<a href="{slug}">ChatGPT Enterprise 月付 直充 库存8 ¥186</a>'
        else:
            page = EMPTY
        return httpx.Response(200, text=page, headers={"set-cookie": "ignore=me"})

    jobs.run(key, httpx.MockTransport(respond))
    assert tuple(word for word, _ in requests) == adapters.HTML_CARD_KEYWORDS
    assert all(b - a >= 5 - 1e-9 for (_, a), (_, b) in pairwise(requests))
    jobs.run(key, httpx.MockTransport(lambda _: pytest.fail("duplicate round")))
    with engine.connect() as db:
        assert meta(db, "last_round:" + host)
        source = db.execute(select(sources).where(sources.c.key == key)).one()
        assert (source.type, source.trust_tier, source.price_type, source.health) == (
            "kawang",
            "T2",
            "guest_display",
            "healthy",
        )
        run = db.execute(select(collector_runs)).one()
        assert (run.fetched_count, run.matched_count) == (3, 2)
        normal, short = db.execute(
            market_rows(quotes).order_by(quotes.c.spec_match)
        ).all()
        assert (normal.total_cents, normal.stock_status, normal.spec_match) == (
            1886,
            "in_stock",
            "exact",
        )
        assert normal.source_url == f"https://{host}" + (
            "/buy/187" if host == CLASSIC else "/products/iqiyi-month"
        )
        assert normal.delivery == ("direct" if host == CLASSIC else "cdk")
        assert (
            short.spec_match == "nonstandard" and short.stock_status == "out_of_stock"
        )
        rows = db.execute(select(raw_offers)).all()
        assert len(rows) == 3 and "not-public" not in str(rows)
        spare = next(r for r in rows if r.normalize_status == "unmatched")
        assert spare.raw_title == "ChatGPT Enterprise 月付 直充"
    deals = client.get("/v1/deals", headers=client.admin).json()["items"]
    assert len(deals) == 1 and deals[0]["lowest_cents"] == 1886


def test_config_is_opt_in_and_host_scoped(client, monkeypatch):
    assert len(HTML_CARD_HOSTS) == 2
    assert HTML_CARD_HOSTS.keys() <= registry.GUEST_SOURCES
    assert HTML_CARD_HOSTS.keys() <= jobs.DAILY_SOURCES
    assert not (HTML_CARD_HOSTS.keys() & endpoints().keys())
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(
        settings, "card_html_searches", json.dumps(dict.fromkeys(HTML_CARD_KEYS, SPEC))
    )
    assert len({jobs.round_key(k) for k in HTML_CARD_HOSTS}) == 2
    for key, host in HTML_CARD_HOSTS.items():
        assert endpoints()[key] == ["https://" + host + SPEC["path"]]
    key = HTML_CARD_KEYS[KAMI]
    for bad in (
        {"keyword": ""},
        {"keyword": "token"},
        {"currency": "USD"},
        {"path": "/"},
        {"path": "/orders/search"},
        {"path": "//evil.example/search"},
        {"path": "/search?keyword="},
        {"template": "other"},
    ):
        monkeypatch.setattr(
            settings,
            "card_html_searches",
            json.dumps({CLASSIC: SPEC, KAMI: SPEC | bad}),
        )
        invalid = set()
        urls = endpoints(invalid=invalid)
        assert not urls[key] and invalid == {key}
        assert urls[HTML_CARD_KEYS[CLASSIC]]
    with engine.begin() as db:
        sync(db)
        assert (
            db.scalar(select(sources.c.health).where(sources.c.key == key))
            == "degraded"
        )
    for bad in ("{", "null", "[]"):
        monkeypatch.setattr(settings, "card_html_searches", bad)
        assert not endpoints()[key]


def test_bad_html_degrades_one_site(client, searches):
    jobs.run(
        HTML_CARD_KEYS[CLASSIC],
        httpx.MockTransport(lambda _: httpx.Response(200, text="<html>SPA</html>")),
    )

    def respond(request):
        page = (
            (FILES / "kami_web.html").read_text()
            if request.url.params["keyword"] == "爱奇艺"
            else EMPTY
        )
        return httpx.Response(200, text=page)

    jobs.run(HTML_CARD_KEYS[KAMI], httpx.MockTransport(respond))
    with engine.connect() as db:
        health = dict(db.execute(select(sources.c.key, sources.c.health)).all())
        assert health[HTML_CARD_KEYS[CLASSIC]] == "degraded"
        assert health[HTML_CARD_KEYS[KAMI]] == "healthy"


def test_confirmed_search_only(searches):
    key = HTML_CARD_KEYS[CLASSIC]
    url = endpoints()[key][0]
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: pytest.fail("unsafe request"))
    ) as client:
        reader = adapters.Adapter(client, guest=True)
        for keyword in (None, "", " ", "unlisted"):
            with pytest.raises(ValueError):
                reader.read(url, card_keyword=keyword)
        for other in (
            url + "?q=",
            url + "/all",
            url.replace(CLASSIC, KAMI),
            url + "#bad",
        ):
            with pytest.raises(ValueError):
                adapters.collect(key, [other], client)
        with pytest.raises(ValueError):
            reader.read(url, card_keyword="GPT", params={"limit": 0})
        with pytest.raises(ValueError):
            validate_url("otter", url)


@pytest.mark.parametrize(
    "page",
    [
        "<title>验证码</title>",
        '<a href="/buy/2">爱奇艺黄金会员 ¥1</a>',
        '<a href="/buy/3">ChatGPT Plus 月卡 ¥150</a>' * 51,
    ],
)
def test_invalid_or_unfiltered_response_stops_immediately(searches, page):
    key = HTML_CARD_KEYS[CLASSIC]
    calls = []

    def respond(request):
        calls.append(request)
        return httpx.Response(200, text=page)

    with (
        httpx.Client(transport=httpx.MockTransport(respond)) as client,
        pytest.raises(PublicListingsUnavailable),
    ):
        adapters.collect(key, endpoints()[key], client)
    assert len(calls) == 1


def test_html_worst_case_fits_budget(searches, monkeypatch):
    key = HTML_CARD_KEYS[CLASSIC]
    _, sleeps = searches
    monkeypatch.setattr(adapters.random, "random", lambda: 0)
    sent = []

    def respond(request):
        sent.append(request)
        status = (429, 500, 503, 200)[(len(sent) - 1) % 4]
        page = (
            (FILES / "dujiao_classic.html").read_text()
            if request.url.params["q"] == "爱奇艺"
            else EMPTY
        )
        return httpx.Response(status, text=page)

    quality = {}
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        assert adapters.collect(key, endpoints()[key], client, quality=quality)
    assert len(sent) == 48
    assert quality["skipped_keywords"] == len(adapters.HTML_CARD_KEYWORDS) - 12
    assert sleeps[:3] == [5, 20, 60]
