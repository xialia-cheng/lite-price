"""Synthetic anonymous catalog pages, including per-host daily and HTTP limits."""

from itertools import pairwise

import httpx
import pytest
from sqlalchemy import select

from app.catalog.registry import (
    AI_CARD_URLS,
    CARD_PATHS,
    endpoints,
    meta,
    validate_card_url,
)
from app.collectors import adapters, card_catalogs, jobs
from app.collectors.membership import PublicListingsUnavailable
from app.core.config import Settings, settings
from app.core.db import engine
from app.core.schema import collector_runs, quotes, raw_offers, sources
from app.normalize.pipeline import match

HOST = "cards.example.org"
BASE = "https://" + HOST


def configure(monkeypatch, key):
    url = BASE + CARD_PATHS[key]
    monkeypatch.setattr(settings, key + "_url", url)
    monkeypatch.setattr(settings, key + "_currency", "CNY")
    return url


def page(key):
    if key == "dujiao_next":
        sku = {
            "id": 11,
            "price_amount": "18.855",
            "is_active": True,
            "spec_values": {"zh-CN": "月卡 直充", "en-US": "One month"},
            "stock_status": "low_stock",
            "member_price_amount": "0.01",
        }
        product = {
            "id": 1,
            "title": {"zh-CN": "爱奇艺黄金会员"},
            "slug": "iqiyi",
            "purchase_type": "guest",
            "min_purchase_quantity": 1,
            "price_amount": "1",
            "stock_status": "in_stock",
            "skus": [
                sku,
                dict(sku, id=12, spec_values={"时长": "7天"}, is_sold_out=True),
                dict(sku, id=13, is_active=False),
                dict(sku, id=14, spec_values={"zh-CN": "共享账号月卡"}),
                dict(sku, id=15, currency="USD"),
            ],
        }
        return {
            "status_code": 0,
            "data": [
                product,
                dict(product, id=2, purchase_type="member"),
                dict(product, id=3, min_purchase_quantity=2),
                dict(product, id=4, slug="../checkout"),
                dict(product, id=5, purchase_type=""),
            ],
        }
    product = {
        "id": 1,
        "name": "爱奇艺黄金会员 月卡",
        "status": 1,
        "price": 18.855,
        "delivery_way": 0,
        "user_price": "0.01",
        "stock_state": 4,
        "inventory_hidden": 1,
        "stock": "***",
        "owner": {"username": "not-persisted"},
        "url": "https://other.example/",
    }
    return {
        "code": 200,
        "total": 1234,
        "data": [
            product,
            dict(product, id=2, name="爱奇艺黄金会员 7天", stock_state=0),
            dict(product, id=3, name="爱奇艺黄金会员 共享账号月卡"),
            dict(product, id=4, hide=1),
            dict(product, id=5, login_required=True),
            dict(product, id=6, currency="USD"),
            dict(product, id=7, status=0),
        ],
    }


@pytest.mark.parametrize("key", CARD_PATHS)
def test_anonymous_keyword_round(client, monkeypatch, key):
    url = configure(monkeypatch, key)
    assert endpoints()[key] == [url]
    assert key in jobs.DAILY_SOURCES
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(
        settings, "collector_params", {key: {"limit": "0", "page": "2"}}
    )
    monkeypatch.setattr(adapters.Adapter, "last", {})
    sleeps, sent, terms = [], [], []
    init = adapters.Adapter.__init__

    def fake_clock(self, client, **opts):
        init(self, client, lambda: sum(sleeps), sleeps.append, **opts)

    def send(request):
        sent.append(sum(sleeps))
        assert request.method == "GET" and not request.content
        assert not {"cookie", "authorization", "sign"}.intersection(request.headers)
        assert str(request.url).split("?")[0] == url
        params = dict(request.url.params)
        keyword, size = (
            ("search", "page_size") if key == "dujiao_next" else ("keywords", "limit")
        )
        terms.append(params.pop(keyword))
        assert params == {"page": "1", size: "20"}
        payload = page(key)
        if len(sent) == 1:
            payload["data"] = []
        return httpx.Response(200, json=payload, headers={"set-cookie": "demo=1"})

    monkeypatch.setattr(adapters.Adapter, "__init__", fake_clock)
    jobs.run(key, httpx.MockTransport(send))
    expected = (
        adapters.XMANG_KEYWORDS if key == "dujiao_next" else adapters.AI_CARD_KEYWORDS
    )
    assert tuple(terms) == expected and all(terms)
    assert len(sent) <= 50 and all(b - a >= 5 - 1e-9 for a, b in pairwise(sent))
    # Even a second protocol configured on the same site shares the persisted quota.
    other = next(k for k in CARD_PATHS if k != key)
    configure(monkeypatch, other)
    for retry in (key, other):
        jobs.run(retry, httpx.MockTransport(lambda _: pytest.fail("second round")))
    with engine.connect() as db:
        assert meta(db, "last_round:" + HOST)
        source = db.execute(select(sources).where(sources.c.key == key)).one()
        assert (source.type, source.trust_tier, source.price_type) == (
            "kawang",
            "T2",
            "guest_display",
        )
        run = db.execute(select(collector_runs)).one()
        assert (run.fetched_count, run.matched_count) == (3, 2)
        assert run.quality["freshness"]["matched"] == 2
        normal, short = db.execute(select(quotes).order_by(quotes.c.spec_match)).all()
        assert normal.total_cents == 1886 and normal.stock_status == "in_stock"
        assert normal.source_url == BASE + (
            "/products/iqiyi" if key == "dujiao_next" else "/item/1"
        )
        assert normal.delivery == ("direct" if key == "dujiao_next" else "unknown")
        assert normal.spec_match == "exact" and short.spec_match == "nonstandard"
        assert short.stock_status == "out_of_stock"
        raw = db.execute(select(raw_offers)).all()
        assert len(raw) == 3 and "not-persisted" not in str(raw)
        rejected = next(r for r in raw if r.normalize_status == "rejected")
        assert (
            rejected.raw_id is None
            and rejected.raw_payload["title"] == rejected.raw_title
            and rejected.raw_payload["rule_risk_level"] == "red"
            and "source_url" not in rejected.raw_payload
        )


@pytest.mark.parametrize("key", CARD_PATHS)
def test_opt_in_and_transport_guards(monkeypatch, key):
    assert Settings.model_fields[key + "_url"].default == ""
    assert Settings.model_fields[key + "_currency"].default == ""
    url = configure(monkeypatch, key)
    for bad in (
        "http://cards.example.org",
        "https://a:b@cards.example.org",
        "https://vip.kkam.cn",
        "https://localhost",
        "https://127.0.0.1",
        "https://host.internal",
        BASE + ":123",
        BASE + "/other",
    ):
        candidate = bad + CARD_PATHS[key]
        monkeypatch.setattr(settings, key + "_url", candidate)
        with pytest.raises(ValueError):
            validate_card_url(key, candidate)
    configure(monkeypatch, key)
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: pytest.fail("unsafe request"))
    ) as client:
        reader = adapters.Adapter(client, guest=True)
        for kwargs in (
            {},
            {"params": {"limit": 0}},
            {"card_keyword": ""},
            {"card_keyword": " "},
            {"card_keyword": "爱奇艺", "params": {"page": 2}},
        ):
            with pytest.raises(ValueError):
                reader.read(url, **kwargs)
        for suffix in ("/", "?page=2", "#f"):
            with pytest.raises(ValueError):
                adapters.collect(key, [url + suffix], client)
        monkeypatch.setattr(settings, key + "_currency", "")
        with pytest.raises(ValueError):
            adapters.collect(key, [url], client)


@pytest.mark.parametrize(
    ("code", "budget", "delays"),
    [
        (403, 50, []),
        (404, 50, []),
        (302, 50, []),
        (429, 50, [5, 20, 60]),
        (503, 50, [5, 20, 60]),
        (429, 2, [5, 20]),
    ],
)
def test_card_retry_limits(monkeypatch, code, budget, delays):
    url = configure(monkeypatch, "acg_faka")
    monkeypatch.setattr(adapters.Adapter, "last", {})
    monkeypatch.setattr(adapters.random, "random", lambda: 0)
    sleeps, requests = [], []

    def respond(r):
        requests.append(r)
        return httpx.Response(code, headers={"location": BASE + "/other"})

    with httpx.Client(
        transport=httpx.MockTransport(respond), follow_redirects=True
    ) as client:
        reader = adapters.Adapter(
            client, lambda: sum(sleeps), sleeps.append, guest=True
        )
        reader.remaining = budget
        with pytest.raises(httpx.HTTPStatusError if budget == 50 else ValueError):
            reader.read(url, card_keyword="GPT")
        assert sleeps == delays
        assert len(requests) == min(budget, len(delays) + 1)
        assert reader.remaining == budget - len(requests)


@pytest.mark.parametrize("key", CARD_PATHS)
def test_public_only_and_explicit_bindings(key):
    for product in (
        "baidu-svip",
        "quark-vip",
        "aliyun-vip",
        "xunlei-vip",
        "wps-pro",
        "bilibili",
        "iqiyi",
        "tencent-video",
        "youku",
        "chatgpt-plus",
    ):
        assert match(key, {"title": "sample", "product_key": product})["key"] == product
    assert (
        match(key, {"title": "sample", "product_key": "domain-com-registration"})
        is None
    )
    for payload in (
        None,
        {},
        {"code": 403, "data": []},
        dict(page(key), data=[{}] * 21),
        dict(page(key), currency="USD"),
    ):
        with pytest.raises(PublicListingsUnavailable):
            list(card_catalogs.entries(key, payload))


@pytest.mark.parametrize(
    "key",
    ["dujiao_next_shop_txyxt_dpdns_org", "dujiao_next_payforgpt_com"],
)
def test_dujiao_candidate_refuses_unrelated_results(monkeypatch, key):
    monkeypatch.setattr(adapters.Adapter, "last", {})
    quality = {}
    payload = page("dujiao_next")
    # Product descriptions can match upstream search. An unrelated title
    # cannot be used as a verified offer for the requested product.
    payload["data"][0]["description"] = {"zh-CN": "详情中提到 GPT"}
    sent = []

    def reply(request):
        sent.append(request)
        assert request.url.params["page"] == "1"
        assert request.url.params["page_size"] == "20"
        return httpx.Response(200, json=payload)

    # Every keyword returns the same unrelated catalog: each batch is
    # discarded and the round still fails, just without aborting early.
    with (
        httpx.Client(transport=httpx.MockTransport(reply)) as client,
        pytest.raises(PublicListingsUnavailable) as exc,
    ):
        adapters.collect(key, [AI_CARD_URLS[key]], client, quality=quality)
    assert exc.value.code == "no_matching_products"
    assert len(sent) == len(adapters.AI_CARD_KEYWORDS)
    assert quality["unfiltered_keyword_indexes"] == list(
        range(1, len(adapters.AI_CARD_KEYWORDS) + 1)
    )


def test_unfiltered_keyword_batch_is_isolated(monkeypatch):
    # Upstream search also matches descriptions: the GPT batch mixes a
    # matching title with an unrelated one and is discarded whole, while
    # the verified Claude batch still lands.
    monkeypatch.setattr(adapters.Adapter, "last", {})
    quality = {}

    def product(pid, title):
        return {
            "id": pid,
            "title": {"zh-CN": title},
            "slug": f"p{pid}",
            "purchase_type": "guest",
            "min_purchase_quantity": 1,
            "price_amount": "100",
            "stock_status": "in_stock",
            "skus": [
                {
                    "id": 11,
                    "price_amount": "100",
                    "is_active": True,
                    "spec_values": {"zh-CN": "月卡 直充"},
                    "stock_status": "in_stock",
                }
            ],
        }

    def reply(request):
        term = request.url.params["search"]
        rows = {
            "GPT": [product(1, "GPT Plus 月卡"), product(2, "爱奇艺黄金会员")],
            "Claude": [product(3, "Claude Pro 月卡")],
        }.get(term, [])
        return httpx.Response(200, json={"status_code": 0, "data": rows})

    key = "dujiao_next_payforgpt_com"
    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        records = adapters.collect(
            key, [AI_CARD_URLS[key]], client, quality=quality
        )
    assert quality["unfiltered_keyword_indexes"] == [1]
    assert quality["fetched"] == 1
    assert {row["raw_id"] for _, row in records} == {"3:11"}


def test_kelie_distinguishes_fetched_candidates_and_spu_matches(client, monkeypatch):
    key = "acg_faka_123456787kelie_top"
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    payload = {
        "code": 200,
        "data": [
            {
                "id": i,
                "name": name,
                "status": 1,
                "price": "140.00",
                "stock_state": 4,
            }
            for i, name in enumerate(
                [
                    "ChatGPT Plus 月卡 直充",
                    "GPT 入门资料",
                    "GPT 配置指南",
                    "GPT 付费说明",
                    "GPT 操作演示",
                ],
                1,
            )
        ],
    }

    def reply(request):
        assert request.url.params["keywords"] == "GPT"
        return httpx.Response(200, json=payload)

    jobs.run(key, httpx.MockTransport(reply))
    with engine.connect() as db:
        run = db.execute(select(collector_runs)).one()
        assert (run.status, run.fetched_count, run.matched_count) == ("partial", 5, 1)
        assert run.quality["freshness"]["normalization_candidates"] == 5
        assert (
            run.quality["freshness"]["fresh"],
            run.quality["freshness"]["total"],
        ) == (1, 1)
