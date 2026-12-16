"""Offline, anonymized candidate shops. No credentials or live store traffic."""

from itertools import pairwise

import httpx
import pytest
from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy import insert, select, update

from app import worker
from app.catalog import registry
from app.collectors import adapters, jobs
from app.collectors.membership import PublicListingsUnavailable
from app.core.config import settings
from app.core.db import engine
from app.core.schema import collector_runs, quotes, raw_offers, sources
from app.normalize.pipeline import ingest
from app.normalize.policy import market_rows

ACG = registry.AI_CARD_KEYS["aisou.pro"]
PUBLIC = registry.AI_CARD_KEYS["academicgate.org"]
IKUN = registry.AI_CARD_KEYS["ikunlove.best"]
TITLE = "ChatGPT Plus 月卡 直充"


def product(key, **extra):
    if key == ACG:
        fields = dict(
            id=7, name=TITLE, stock_state=2, status=1, price="19.995", user_price="0.50"
        )
    elif key == PUBLIC:
        fields = dict(
            id=7, name=TITLE, stock=4, price="19.995", currency="CNY", url="/products/7"
        )
    else:
        fields = dict(
            id=7,
            title=TITLE,
            stockCount=2,
            isActive=True,
            priceCents=2000,
            currencyCode="CNY",
        )
    return fields | extra


def page(key, rows):
    if key == ACG:
        return {"code": 200, "data": rows}
    if key == PUBLIC:
        return {"success": True, "products": rows}
    return {"success": True, "data": {"products": rows}}


@pytest.fixture
def sites(monkeypatch):
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    monkeypatch.setattr(adapters.random, "random", lambda: 0)
    sleeps = []
    init = adapters.Adapter.__init__

    def init_clock(self, client, **kwargs):
        init(self, client, lambda: sum(sleeps), sleeps.append, **kwargs)

    monkeypatch.setattr(adapters.Adapter, "__init__", init_clock)
    return sleeps


def test_source_identity_and_no_duplicate_legacy_route(client, sites, monkeypatch):
    assert len(registry.ACG_FAKA_HOSTS) == 30
    assert len(registry.AI_CARD_KEYS) == len(registry.AI_CARD_HOSTS) == 33
    assert not registry.HTML_CARD_KEYS.keys() & registry.AI_CARD_KEYS.keys()
    assert registry.AI_CARD_HOSTS.keys() <= jobs.DAILY_SOURCES
    assert len({jobs.round_key(k) for k in registry.AI_CARD_HOSTS}) == 33
    monkeypatch.setattr(settings, "acg_faka_url", registry.AI_CARD_URLS[ACG])
    monkeypatch.setattr(settings, "acg_faka_currency", "CNY")
    urls = registry.endpoints()
    assert urls["acg_faka"] == []
    assert jobs.round_key("acg_faka") == jobs.round_key(ACG) == "last_round:aisou.pro"
    for key, host in registry.AI_CARD_HOSTS.items():
        url = f"https://{host}{registry.AI_CARD_PATHS[key]}"
        assert urls[key] == [url]
        assert registry.validate_card_url(key, url) == host
        with pytest.raises(ValueError):
            registry.validate_url("otter", url)
        for bad in (url + "?limit=0", url + "/", url.replace(host, "evil.example.org")):
            with pytest.raises(ValueError):
                registry.validate_url(key, bad)
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: pytest.fail("unsafe request"))
    ) as c:
        reader = adapters.Adapter(c, guest=True)
        for url in registry.AI_CARD_URLS.values():
            for kw in (None, "", " ", "not-a-keyword"):
                with pytest.raises(ValueError):
                    reader.read(url, card_keyword=kw)
            with pytest.raises(ValueError):
                reader.read(url, card_keyword="GPT", params={"limit": 0})
            with pytest.raises(ValueError):
                reader.read(url + "/checkout", card_keyword="GPT")


@pytest.mark.parametrize("key", [ACG, PUBLIC, IKUN])
def test_single_probe_then_bounded_search_with_real_evidence(
    client, sites, key, monkeypatch
):
    times = []
    terms = []
    monkeypatch.setattr(
        settings, "collector_params", {key: {"limit": "0", "keywords": ""}}
    )

    def respond(r):
        assert r.method == "GET" and not r.content
        assert not {"cookie", "authorization", "sign"} & set(r.headers)
        assert str(r.url).split("?")[0] == registry.AI_CARD_URLS[key]
        kw = "keywords" if key == ACG else "search"
        term = r.url.params[kw]
        assert term and dict(r.url.params) == {kw: term, "limit": "20", "page": "1"}
        terms.append(term)
        times.append(sum(sites))
        rows = (
            []
            if term != "GPT"
            else [
                product(key),
                product(key, id=8, title="ChatGPT 共享账号", name="ChatGPT 共享账号"),
                product(key, id=9, requiresLogin=True),
                product(key, id=10, currency="USD"),
                product(key, id=11, vip_only=True),
                product(
                    key,
                    id=12,
                    title="ChatGPT a@domain.test",
                    name="ChatGPT a@domain.test",
                ),
            ]
        )
        return httpx.Response(
            200, json=page(key, rows), headers={"set-cookie": "never=forward"}
        )

    jobs.run(key, httpx.MockTransport(respond))
    assert terms == ["GPT"]
    with engine.begin() as db:
        s = db.execute(select(sources).where(sources.c.key == key)).one()
        assert s.enabled and s.last_ok_at and s.health == "healthy"
        assert s.trust_tier == "T2" and s.price_type == "guest_display"
        raw = db.execute(select(raw_offers).where(raw_offers.c.source_id == s.id)).one()
        assert raw.raw_title == TITLE and raw.raw_price_cents == 2000
        assert (
            raw.normalize_status == "unmatched"
            and raw.raw_payload["stock_status"] == "in_stock"
        )
        assert raw.raw_payload["merchant_key"] == key + ":7"
        assert (
            raw.raw_payload["source_url"]
            == s.base_url + {ACG: "/item/7", PUBLIC: "/products/7", IKUN: "/"}[key]
        )
        registry.sync(db)
    jobs.run(key, httpx.MockTransport(lambda _: pytest.fail("second daily round")))
    monkeypatch.setattr(jobs, "now", lambda: s.last_ok_at + 86400)
    jobs.run(key, httpx.MockTransport(respond))
    assert tuple(terms[1:]) == adapters.AI_CARD_KEYWORDS
    assert len(terms) <= 9 and all(b - a >= 5 - 1e-9 for a, b in pairwise(times))


@pytest.mark.parametrize(
    "failure",
    [403, 404, 302, "timeout", "wrong", "empty", "unfiltered", "login", "non-cny"],
)
def test_probe_quarantine_is_silent_and_survives_restarts(
    client, sites, monkeypatch, failure
):
    key = ACG
    calls = []
    monkeypatch.setattr(jobs, "notify", lambda *_: pytest.fail("candidate alert"))

    def respond(r):
        calls.append(r)
        if isinstance(failure, int):
            return httpx.Response(failure, headers={"location": "https://example.org/"})
        if failure == "timeout":
            raise httpx.ReadTimeout("not-persisted", request=r)
        if failure == "wrong":
            return httpx.Response(200, text="<html>not-persisted</html>")
        rows = {
            "empty": [],
            "unfiltered": [product(key), product(key, id=8, name="Other monthly")],
            "login": [product(key, login_required=True)],
            "non-cny": [product(key, currency="USD")],
        }[failure]
        return httpx.Response(200, json=page(key, rows))

    jobs.run(key, httpx.MockTransport(respond))
    assert len(calls) == 1
    with engine.begin() as db:
        for enabled in (False, True):
            monkeypatch.setattr(settings, "collector_enabled", enabled)
            registry.sync(db)
            registry.sync(db, source_key=key)
            s = db.execute(select(sources).where(sources.c.key == key)).one()
            assert (s.enabled, s.health, s.last_error) == (
                0,
                "disabled",
                "probe_unavailable",
            )
            assert registry.meta(db, "lease:" + key) == "0"
        run = db.execute(select(collector_runs)).one()
        assert run.error_summary == "probe_unavailable" and run.status == "failed"
        assert not db.scalar(select(raw_offers.c.id))
        assert db.scalar(select(sources.c.enabled).where(sources.c.key == IKUN))
    scheduler = BlockingScheduler(timezone="Asia/Shanghai")
    worker.register_jobs(scheduler)
    active = {j.args[0] for j in scheduler.get_jobs() if j.func == jobs.run}
    assert key not in active and IKUN in active
    monkeypatch.setattr(jobs, "now", lambda: run.started_at + 2 * 86400)
    jobs.run(key, httpx.MockTransport(lambda _: pytest.fail("retired probe ran again")))


def test_retries_after_activation_are_bounded(sites):
    sent = []

    def respond(r):
        sent.append(r)
        status = (429, 500, 503, 200)[(len(sent) - 1) % 4]
        return httpx.Response(
            status,
            json=page(ACG, [product(ACG)] if r.url.params["keywords"] == "GPT" else []),
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        assert adapters.collect(ACG, registry.endpoints()[ACG], client)
    assert len(sent) == 4 * len(adapters.AI_CARD_KEYWORDS) <= 50
    assert sites[:3] == [5, 20, 60]


@pytest.mark.parametrize("currency", [None, "USD", "HKD"])
def test_custom_catalog_requires_cny_and_never_accepts_cross_host_links(
    sites, currency
):
    rows = [
        product(PUBLIC, currency=currency),
        product(PUBLIC, id=8, url="https://bad.example/products/8"),
        product(PUBLIC, id=9, url="/checkout"),
        product(PUBLIC, id=10, url="/products/x?token=y"),
    ]
    with (
        httpx.Client(
            transport=httpx.MockTransport(
                lambda _: httpx.Response(200, json=page(PUBLIC, rows))
            )
        ) as c,
        pytest.raises(PublicListingsUnavailable),
    ):
        adapters.collect(PUBLIC, registry.endpoints()[PUBLIC], c, probe=True)


def test_migrated_keys_retain_history_but_not_current_quotes(client, sites):
    with engine.begin() as db:
        registry.sync(db)
        old_id = db.execute(
            insert(sources).values(
                key="card_aisou_pro",
                type="kawang",
                name="retired",
                base_url="https://aisou.pro",
                health="healthy",
                enabled=True,
                schedule_tier="A",
                trust_tier="T2",
                price_type="guest_display",
            )
        ).inserted_primary_key[0]
        db.execute(
            insert(collector_runs).values(
                source_id=old_id,
                started_at=11,
                finished_at=12,
                status="ok",
                fetched_count=1,
                matched_count=1,
            )
        )
        origin = db.execute(select(sources).where(sources.c.key == "kkam")).one()
        ingest(
            db,
            origin,
            [
                (
                    "quote",
                    dict(
                        title=TITLE,
                        product_key="chatgpt-plus",
                        raw_id="7",
                        price_cents=2000,
                        stock_status="in_stock",
                        duration_days=30,
                    ),
                )
            ],
            jobs.now(),
            False,
        )
        db.execute(update(quotes).values(source_id=old_id))
        registry.sync(db)
        old = db.execute(select(sources).where(sources.c.id == old_id)).one()
        assert not old.enabled and old.health == "disabled"
        assert db.scalar(select(quotes.c.source_id)) == old_id
        assert not db.execute(market_rows(quotes)).all()
        assert db.scalar(select(collector_runs.c.source_id)) == old_id
        assert not db.exec_driver_sql("PRAGMA foreign_key_check").all()
