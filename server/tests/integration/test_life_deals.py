"""Offline consumers of synthetic snapshots matching the published feed formats."""

from itertools import pairwise
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from app import life_deals, worker
from app.catalog.registry import sync
from app.collectors import adapters, jobs
from app.core.config import settings
from app.core.db import engine, transaction
from app.core.schema import collector_runs, quotes, raw_offers, sources
from app.core.schema import life_deals as headlines

FIXTURES = Path("tests/fixtures/life_deals")
NOW = 1797354440
PATH = "/v1/life-deals"


@pytest.fixture
def clock(monkeypatch):
    tick = [0.0]
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(settings, "xianbao_url", life_deals.API + "meta")
    monkeypatch.setattr(settings, "v2ex_free_url", life_deals.ATOM)
    monkeypatch.setattr(
        settings, "collector_params", {"xianbao": {"q": "", "page": "5"}}
    )
    monkeypatch.setattr(jobs, "now", lambda: NOW + int(tick[0]))
    monkeypatch.setattr(worker, "now", jobs.now)
    monkeypatch.setattr("app.catalog.routes.now", jobs.now)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    adapter = adapters.Adapter

    def sleep(delay):
        tick[0] += delay

    monkeypatch.setattr(
        adapters,
        "Adapter",
        lambda client, **kw: adapter(client, lambda: tick[0], sleep, **kw),
    )
    return tick


def content(name):
    return httpx.Response(200, content=(FIXTURES / name).read_bytes())


def test_round_snapshot_risk_etag_and_daily_limit(client, clock, monkeypatch):
    requests = []
    queries = []

    def reply(req):
        requests.append((clock[0], req.url.path))
        assert req.method == "GET"
        assert "authorization" not in req.headers and "cookie" not in req.headers
        if req.url.path == "/api/v1/meta":
            assert not req.url.query
            return httpx.Response(
                200, json={"code": 0, "data": {"abilities": {"search": {}, "feed": {}}}}
            )
        if req.url.path == "/api/v1/feed":
            assert dict(req.url.params) == {"cate": "haodan", "limit": "20"}
            return content("feed.json")
        if req.url.path == "/api/v1/search":
            queries.append(req.url.params["q"])
            assert dict(req.url.params) == {
                "q": queries[-1],
                "page": "1",
                "limit": "20",
            }
            return content("search.json")
        if str(req.url) == life_deals.ATOM:
            return content("free.xml")
        pytest.fail("unapproved endpoint")

    assert client.get(PATH).status_code == 401
    assert client.get(PATH, headers=client.admin).json() == {"items": []}
    transport = httpx.MockTransport(reply)
    jobs.run("xianbao", transport)
    assert requests == [
        (0.0, "/api/v1/meta"),
        (5.0, "/api/v1/feed"),
        *((10.0 + 5 * i, "/api/v1/search") for i in range(11)),
    ]
    assert set(queries) == {
        "优惠券",
        "外卖",
        "话费",
        "充值",
        "网盘",
        "视频会员",
        "云盘",
        "会员",
        "VPS",
        "京东",
        "淘宝",
    }
    monkeypatch.setattr(settings, "xianbao_url", life_deals.RSS)
    jobs.run("xianbao", transport)  # switching to RSS cannot bypass the same-day lease
    jobs.run("v2ex_free", transport)
    jobs.run("v2ex_free", transport)
    assert len(requests) == 14
    assert (
        client.post(
            "/v1/admin/collectors/xianbao/run", headers=client.admin
        ).status_code
        == 409
    )

    response = client.get(PATH, headers=client.admin)
    assert response.status_code == 200
    assert response.json()["items"] == [
        {
            "id": "xianbao:37",
            "source": "线报酷",
            "title": "咖啡优惠券",
            "source_url": "https://new.xianbao.fun/weibo/37.html",
            "published_at": 1797354430,
        },
        {
            "id": "v2ex_free:18",
            "source": "V2EX",
            "title": "免费赠送 书籍",
            "source_url": "https://www.v2ex.com/t/18",
            "published_at": 1797354420,
        },
        {
            "id": "xianbao:18",
            "source": "线报酷",
            "title": "早餐优惠 满减",
            "source_url": "https://new.xianbao.fun/haodan/18.html",
            "published_at": 1797354399,
        },
    ]
    headers = dict(client.admin, **{"If-None-Match": response.headers["etag"]})
    assert client.get(PATH, headers=headers).status_code == 304
    with engine.connect() as db:
        assert db.scalar(select(func.count()).select_from(quotes)) == 0
        assert db.scalar(select(func.count()).select_from(raw_offers)) == 0
        assert db.scalar(select(func.count()).select_from(headlines)) == 3
        source = db.execute(select(sources).where(sources.c.key == "xianbao")).one()
        assert (source.health, source.trust_tier, source.price_type) == (
            "healthy",
            "T4",
            "reference",
        )
        run = db.execute(
            select(collector_runs).where(collector_runs.c.source_id == source.id)
        ).one()
        assert (run.fetched_count, run.matched_count, run.status) == (4, 2, "partial")
        assert run.quality["freshness"] == {"fresh": 2, "total": 4, "unchanged": False}

    # Failed requests must not erase a still-fresh snapshot, renew it or loop.
    clock[0] += life_deals.DAY
    failures = []

    def fail(req):
        failures.append(req.url.path)
        return httpx.Response(404)

    for _ in range(2):
        jobs.run("xianbao", httpx.MockTransport(fail))
    assert failures == ["/feed.php"]
    assert client.get(PATH, headers=headers).status_code == 304
    clock[0] += life_deals.DAY
    assert client.get(PATH, headers=headers).json() == {"items": []}
    worker.cleanup()
    with engine.connect() as db:
        assert not db.execute(select(headlines)).all()


def test_rss_mode_and_disable(client, clock, monkeypatch):
    monkeypatch.setattr(settings, "xianbao_url", life_deals.RSS)

    def respond(req):
        assert str(req.url) == life_deals.RSS
        return content("rss.xml")

    jobs.run("xianbao", httpx.MockTransport(respond))
    result = client.get(PATH, headers=client.admin).json()
    assert [r["id"] for r in result["items"]] == ["xianbao:72"]
    monkeypatch.setattr(settings, "xianbao_url", "")
    with transaction() as db:
        sync(db)
    assert client.get(PATH, headers=client.admin).json() == {"items": []}


@pytest.mark.parametrize(
    "key,path", [("xianbao", life_deals.API + "meta"), ("v2ex_free", life_deals.ATOM)]
)
def test_limited_retries(clock, key, path):
    seen = []

    def limited(request):
        seen.append(clock[0])
        return httpx.Response(
            429 if len(seen) == 1 else 503, headers={"Retry-After": "6"}
        )

    with (
        httpx.Client(transport=httpx.MockTransport(limited)) as http,
        pytest.raises(httpx.HTTPStatusError),
    ):
        adapters.collect(key, [path], http)
    assert len(seen) == 4
    assert all(
        y - x >= d for (x, y), d in zip(pairwise(seen), (6, 20, 60), strict=True)
    )


@pytest.mark.parametrize(
    "key,url",
    [
        ("xianbao", life_deals.API + "shenghuo"),
        ("xianbao", life_deals.RSS + "?user=1"),
        ("v2ex_free", "https://www.v2ex.com/feed/all.xml"),
        ("v2ex_free", "https://127.0.0.1/feed/free.xml"),
    ],
)
def test_unapproved_endpoints_not_fetched(key, url):
    with (
        httpx.Client(
            transport=httpx.MockTransport(lambda _: pytest.fail("network"))
        ) as http,
        pytest.raises(ValueError, match="public feed URL"),
    ):
        adapters.collect(key, [url], http)


@pytest.mark.parametrize(
    "title",
    [
        "成 品 号",
        "共享会员",
        "拼车",
        "邮箱 test@example.invalid",
        "电话 131 0000 1234",
        "https://external.invalid",
        "&lt;img src=x&gt;",
        "<script>alert()</script>",
        "优惠\u202e",
        " ",
    ],
)
def test_risky_titles_omitted(title):
    assert (
        life_deals._headline(
            "xianbao",
            dict(
                title=title,
                url="https://new.xianbao.fun/weibo/123.html",
                published_at=NOW,
            ),
        )
        is None
    )


def test_no_entity_expansion():
    data = b'<!DOCTYPE rss [ <!ENTITY test "expanded"> ]><rss><channel>&test;</channel></rss>'
    with pytest.raises(ValueError, match="declarations"):
        list(life_deals._xml_rows("xianbao", data))


def test_full_feed_retry_budget_and_empty_search(clock):
    seen = []

    def respond(req):
        seen.append(clock[0])
        if len(seen) % 4:
            return httpx.Response(429 if len(seen) % 2 else 503)
        if req.url.path == "/api/v1/meta":
            return httpx.Response(
                200, json={"code": 0, "data": {"abilities": {"feed": {}, "search": {}}}}
            )
        if req.url.path == "/api/v1/feed":
            return content("feed.json")
        assert req.url.path == "/api/v1/search" and req.url.params["q"]
        if req.url.params["q"] == "淘宝":
            return content("search.json")
        return httpx.Response(200, json={"code": 0, "data": {"items": []}})

    with httpx.Client(transport=httpx.MockTransport(respond)) as http:
        rows = adapters.collect("xianbao", [life_deals.API + "meta"], http)
    assert any(row["id"] == "xianbao:37" for _, row in rows)
    assert len(seen) == 48
    assert all(b - a >= 5 - 1e-8 for a, b in pairwise(seen))
