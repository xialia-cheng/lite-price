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
        fields = {
            "id": 7,
            "name": TITLE,
            "stock_state": 2,
            "status": 1,
            "price": "19.995",
            "user_price": "0.50",
        }
    elif key == PUBLIC:
        fields = {
            "id": 7,
            "name": TITLE,
            "stock": 4,
            "price": "19.995",
            "currency": "CNY",
            "url": "/products/7",
        }
    else:
        fields = {
            "id": 7,
            "title": TITLE,
            "stockCount": 2,
            "isActive": True,
            "priceCents": 2000,
            "currencyCode": "CNY",
        }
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
    from app.catalog.card_candidates import ACG_CANDIDATES, DUJIAO_CANDIDATES

    total = 33 + len(ACG_CANDIDATES) + len(DUJIAO_CANDIDATES)
    assert len(registry.ACG_FAKA_HOSTS) == 30 + len(ACG_CANDIDATES)
    assert len(registry.AI_CARD_KEYS) == len(registry.AI_CARD_HOSTS) == total
    assert not registry.HTML_CARD_KEYS.keys() & registry.AI_CARD_KEYS.keys()
    assert registry.AI_CARD_HOSTS.keys() <= jobs.DAILY_SOURCES
    assert len({jobs.round_key(k) for k in registry.AI_CARD_HOSTS}) == total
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
                product(
                    key,
                    id=13,
                    title="ChatGPT 基础课 月卡",
                    name="ChatGPT 基础课 月卡",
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
        all_raw = db.execute(
            select(raw_offers).where(raw_offers.c.source_id == s.id)
        ).all()
        by_title = {r.raw_title: r for r in all_raw}
        raw = by_title[TITLE]
        assert raw.raw_price_cents == 2000
        assert (
            raw.normalize_status == "matched"
            and raw.raw_payload["stock_status"] == "in_stock"
        )
        quote = db.execute(select(quotes).where(quotes.c.source_id == s.id)).one()
        assert quote.merchant_key == key + ":7"
        assert (
            quote.source_url
            == s.base_url + {ACG: "/item/7", PUBLIC: "/products/7", IKUN: "/"}[key]
        )
        unmatched = by_title["ChatGPT 基础课 月卡"]
        assert unmatched.normalize_status == "unmatched"
        assert unmatched.raw_payload["merchant_key"] == key + ":13"
        registry.sync(db)
    jobs.run(key, httpx.MockTransport(lambda _: pytest.fail("second daily round")))
    monkeypatch.setattr(jobs, "now", lambda: s.last_ok_at + 86400)
    jobs.run(key, httpx.MockTransport(respond))
    assert tuple(terms[1:]) == adapters.AI_CARD_KEYWORDS
    assert len(terms) <= 9 and all(b - a >= 5 - 1e-9 for a, b in pairwise(times))


@pytest.mark.parametrize(
    "failure",
    [403, 404, 302, "wrong", "empty", "unfiltered", "login", "non-cny"],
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


@pytest.mark.parametrize("old_host", ["aisou.pro", "burstpro-ai.online", "98-xj.com"])
def test_migrated_keys_retain_history_but_not_current_quotes(client, sites, old_host):
    with engine.begin() as db:
        registry.sync(db)
        old_id = db.execute(
            insert(sources).values(
                key="card_" + old_host.replace(".", "_").replace("-", "_"),
                type="kawang",
                name="retired",
                base_url="https://" + old_host,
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
                    {
                        "title": TITLE,
                        "product_key": "chatgpt-plus",
                        "raw_id": "7",
                        "price_cents": 2000,
                        "stock_status": "in_stock",
                        "duration_days": 30,
                    },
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


def guest_product(title):
    return {
        "id": 3,
        "title": {"zh-CN": title},
        "slug": "public-plan",
        "purchase_type": "guest",
        "min_purchase_quantity": 1,
        "price_amount": "0.01",
        "skus": [
            {
                "id": 7,
                "is_active": True,
                "price_amount": "99.98",
                "stock_status": "in_stock",
                "spec_values": {"时长": "月卡"},
            }
        ],
    }


@pytest.mark.parametrize("domestic", [True, False])
def test_multisite_dujiao_keyword_probe_and_quota(client, sites, monkeypatch, domestic):
    key = registry.AI_CARD_KEYS["burstpro-ai.online"]
    assert key in registry.DUJIAO_NEXT_HOSTS and key in jobs.PROBE_SOURCES
    host = registry.AI_CARD_HOSTS[key]
    url = registry.AI_CARD_URLS[key]
    monkeypatch.setattr(settings, "dujiao_next_currency", "CNY")
    monkeypatch.setattr(settings, "dujiao_next_url", url)
    assert registry.endpoints()["dujiao_next"] == []
    assert jobs.round_key(key) == jobs.round_key("dujiao_next")
    if domestic:
        monkeypatch.setattr(adapters, "DOMESTIC_CANDIDATES", {host})
    keywords = adapters.XMANG_KEYWORDS if domestic else adapters.AI_CARD_KEYWORDS
    sent = []

    def reply(request):
        term = request.url.params["search"]
        sent.append((term, sum(sites)))
        assert (
            request.url.host == host and request.url.path == "/api/v1/public/products"
        )
        assert dict(request.url.params) == {
            "search": term,
            "page": "1",
            "page_size": "20",
        }
        assert not {"cookie", "authorization", "sign"} & set(request.headers)
        rows = []
        if term == keywords[0]:
            product = guest_product(
                "百度网盘超级会员直充" if domestic else "ChatGPT Plus 直充"
            )
            rows = [
                product,
                dict(product, id=4, purchase_type="member"),
                dict(
                    product, id=5, skus=[dict(product["skus"][0], requiresLogin=True)]
                ),
                dict(
                    product, id=6, skus=[dict(product["skus"][0], currencyCode="USD")]
                ),
            ]
        elif term == "哔哩哔哩":
            rows = [dict(guest_product("Ｂ站大会员直充"), id=17)]
        return httpx.Response(200, json={"status_code": 0, "data": rows})

    jobs.run(key, httpx.MockTransport(reply))
    assert [term for term, _ in sent] == [keywords[0]]
    with engine.begin() as db:
        src = db.execute(select(sources).where(sources.c.key == key)).one()
        assert src.health == "healthy" and src.last_ok_at and src.enabled
        row = db.execute(
            select(raw_offers).where(raw_offers.c.source_id == src.id)
        ).one()
        assert row.raw_price_cents == 9998 and row.normalize_status == "matched"
        quote = db.execute(select(quotes).where(quotes.c.source_id == src.id)).one()
        assert quote.source_url == "https://" + host + "/products/public-plan"
    jobs.run(key, httpx.MockTransport(lambda _: pytest.fail("second daily round")))
    monkeypatch.setattr(jobs, "now", lambda: src.last_ok_at + 86400)
    jobs.run(key, httpx.MockTransport(reply))
    assert tuple(term for term, _ in sent[1:]) == keywords
    assert all(b[1] - a[1] >= 5 - 1e-9 for a, b in pairwise(sent))
    with engine.begin() as db:
        latest = db.execute(
            select(collector_runs)
            .where(collector_runs.c.source_id == src.id)
            .order_by(collector_runs.c.started_at.desc())
        ).first()
        assert latest.fetched_count == (2 if domestic else 1)


@pytest.mark.parametrize(
    "failure", [403, 404, "ignored", "member", "no-currency-match"]
)
def test_new_site_single_probe_rejects_non_guest_and_unfiltered_catalog(
    client, sites, failure
):
    key = registry.AI_CARD_KEYS["burstpro-ai.online"]
    calls = []

    def respond(req):
        calls.append(req)
        if type(failure) is int:
            return httpx.Response(failure)
        product = guest_product(
            "爱奇艺月卡" if failure == "ignored" else "ChatGPT Plus 月卡"
        )
        if failure == "member":
            product["purchase_type"] = "member"
        if failure == "no-currency-match":
            product["currency"] = "USD"
        return httpx.Response(200, json={"status_code": 0, "data": [product]})

    jobs.run(key, httpx.MockTransport(respond))
    assert len(calls) == 1
    with engine.begin() as db:
        registry.sync(db)
        src = db.execute(select(sources).where(sources.c.key == key)).one()
        assert (
            not src.enabled
            and src.health == "disabled"
            and src.last_error == "probe_unavailable"
        )
    jobs.run(
        key, httpx.MockTransport(lambda _: pytest.fail("disabled source reactivated"))
    )


def test_json_domestic_retry_budget_and_acg_alias(sites, monkeypatch):
    monkeypatch.setattr(adapters, "DOMESTIC_CANDIDATES", {registry.AI_CARD_HOSTS[ACG]})
    terms = []

    def respond(req):
        term = req.url.params["keywords"]
        terms.append(term)
        if len(terms) % 4:
            return httpx.Response(429)
        rows = [product(ACG, name="B站大会员月卡直充")] if term == "哔哩哔哩" else []
        return httpx.Response(200, json=page(ACG, rows))

    quality = {}
    with httpx.Client(transport=httpx.MockTransport(respond)) as http:
        rows = adapters.collect(ACG, registry.endpoints()[ACG], http, quality=quality)
    assert len(rows) == 1 and quality["fetched"] == 1
    assert (
        len(terms) == 48
        and quality["skipped_keywords"] == len(adapters.XMANG_KEYWORDS) - 12
    )
    assert set(terms) <= set(adapters.XMANG_KEYWORDS)


@pytest.mark.parametrize(
    "status,disposition",
    [
        (503, "retry_on_schedule"),
        (502, "retry_on_schedule"),
        (401, "review_public_access"),
        ("timeout", "retry_on_schedule"),
    ],
)
def test_transient_failures_never_retire_site(
    client, sites, monkeypatch, caplog, status, disposition
):
    clock = [1800000000]
    monkeypatch.setattr(jobs, "now", lambda: clock[0])
    monkeypatch.setattr(jobs, "notify", lambda *_: None)
    attempts = []

    def respond(req):
        attempts.append(req.url.path)
        if status == "timeout":
            raise httpx.ReadTimeout("private-test-value", request=req)
        return httpx.Response(status)

    for _ in range(3):
        jobs.run(ACG, httpx.MockTransport(respond))
        clock[0] += 86400
    assert len(attempts) == 3
    assert disposition in caplog.text and "private-test-value" not in caplog.text
    with engine.begin() as db:
        registry.sync(db)
        src = db.execute(select(sources).where(sources.c.key == ACG)).one()
        assert src.enabled and src.health == "down" and src.consecutive_failures == 3
        assert src.last_error != "probe_unavailable"
    clock[0] -= 60
    jobs.run(ACG, httpx.MockTransport(lambda _: pytest.fail("cooldown ignored")))
    clock[0] += 60
    jobs.run(
        ACG,
        httpx.MockTransport(
            lambda r: httpx.Response(200, json=page(ACG, [product(ACG)]))
        ),
    )
    with engine.connect() as db:
        src = db.execute(select(sources).where(sources.c.key == ACG)).one()
        assert src.enabled and src.health == "healthy" and src.consecutive_failures == 0
