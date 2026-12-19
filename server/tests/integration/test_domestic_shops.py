"""The optional domestic shops never fall back to a full catalog or shared key."""

from itertools import pairwise
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app.catalog.domestic import DOMESTIC_GUEST_HOSTS
from app.catalog.registry import DIY_PATH, endpoints, sync
from app.collectors import adapters, jobs
from app.core.config import settings
from app.core.db import engine
from app.core.schema import quotes, sources

SHOP = "dbcard"
URL = f"https://{DOMESTIC_GUEST_HOSTS[SHOP]}{DIY_PATH}"
FIXTURE = Path("tests/fixtures/batch3/diy_goods_list.json").read_bytes()


def test_domestic_requires_explicit_url_and_own_key(monkeypatch):
    monkeypatch.setattr(settings, "cccsup_sign_key", SecretStr("offline"))
    for key, host in DOMESTIC_GUEST_HOSTS.items():
        monkeypatch.setattr(settings, key + "_url", f"https://{host}{DIY_PATH}")
        monkeypatch.setattr(settings, key + "_sign_key", SecretStr(" "))
        assert endpoints()[key] == []
        monkeypatch.setattr(settings, key + "_sign_key", SecretStr("offline"))
        assert endpoints()[key] == [f"https://{host}{DIY_PATH}"]
        monkeypatch.setattr(settings, key + "_url", f"https://{host}{DIY_PATH}?x=1")
        assert endpoints()[key] == []
    assert len({jobs.round_key(k) for k in DOMESTIC_GUEST_HOSTS}) == len(
        DOMESTIC_GUEST_HOSTS
    )


@pytest.fixture
def enabled(client, monkeypatch):
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(settings, SHOP + "_url", URL)
    monkeypatch.setattr(settings, SHOP + "_sign_key", SecretStr("offline"))
    monkeypatch.setattr(adapters.Adapter, "last", {})
    clock = [1800000000.0]
    monkeypatch.setattr(jobs, "now", lambda: int(clock[0]))
    factory = adapters.Adapter

    def sleep(delay):
        clock[0] += delay

    monkeypatch.setattr(
        adapters,
        "Adapter",
        lambda http, *, guest: factory(
            http, clock=lambda: clock[0], sleep=sleep, guest=guest
        ),
    )
    return clock


@pytest.mark.parametrize(
    "mode", ["403", "404", "timeout", "irrelevant", "oversize", "private", "429", "503"]
)
def test_first_round_one_call_with_persistent_opt_out(enabled, mode):
    calls = []

    def handler(request):
        calls.append(request.url.params["keyword"])
        if mode.isdecimal():
            return httpx.Response(int(mode))
        if mode == "timeout":
            raise httpx.ReadTimeout("offline")
        item = {"goods_name": "爱奇艺黄金会员月卡", "id": 15, "goods_price": "22.00"}
        if mode == "private":
            item["login_required"] = True
        if mode == "irrelevant":
            item["goods_name"] = "腾讯视频VIP月卡"
        return httpx.Response(
            200,
            json={
                "code": 200,
                "data": {"list": [item] * (13 if mode == "oversize" else 1)},
            },
        )

    jobs.run(SHOP, httpx.MockTransport(handler))
    with engine.begin() as db:
        sync(db)
        src = db.execute(select(sources).where(sources.c.key == SHOP)).one()
        if mode in {"timeout", "429", "503"}:
            assert src.enabled and src.last_error != "probe_unavailable"
        else:
            assert (src.enabled, src.health, src.last_error) == (
                False,
                "disabled",
                "probe_unavailable",
            )
        assert (
            db.scalar(select(quotes.c.id).where(quotes.c.source_id == src.id)) is None
        )
    jobs.run(SHOP, httpx.MockTransport(handler))
    assert calls == ["爱奇艺"]


def test_daily_probe_then_filtered_search_with_alias(enabled):
    calls = []

    def handler(request):
        term = request.url.params["keyword"]
        calls.append((term, enabled[0]))
        assert request.url.params["page"] == "1"
        if term == "爱奇艺":
            return httpx.Response(200, content=FIXTURE)
        entries = []
        if term == "哔哩哔哩":
            entries.append(
                {
                    "goods_name": "B站大会员月卡",
                    "id": 55,
                    "stock_num": 10,
                    "goods_price": "18.50",
                }
            )
        return httpx.Response(200, json={"code": 200, "data": {"list": entries}})

    transport = httpx.MockTransport(handler)
    jobs.run(SHOP, transport)
    jobs.run(SHOP, transport)
    assert calls == [("爱奇艺", 1800000000.0)]
    enabled[0] += 86400
    jobs.run(SHOP, transport)
    assert [k for k, _ in calls[1:]] == list(adapters.DOMESTIC_KEYWORDS)
    assert len(calls[1:]) <= 50
    assert all(b[1] - a[1] >= 5 for a, b in pairwise(calls))
    with engine.connect() as db:
        assert (
            db.scalar(
                select(quotes.c.total_cents).where(
                    quotes.c.merchant_key == f"{SHOP}:55"
                )
            )
            == 1850
        )


def test_distinct_domestic_form_source(enabled):
    key = "kbb_dong"
    assert endpoints()[key] == ["https://dong.im01.cn/inside/getGoods"]
    assert jobs.round_key(key) != jobs.round_key("kkam")
    seen = []

    def handler(request):
        assert request.method == "POST" and str(request.url) == endpoints()[key][0]
        assert {"authorization", "cookie", "sign"}.isdisjoint(request.headers)
        params = parse_qs(request.content.decode())
        term = params["keyWord"][0]
        assert params == {"NowPage": ["1"], "EveryPage": ["20"], "keyWord": [term]}
        seen.append(term)
        goods = None
        if term == "爱奇艺":
            goods = [
                {
                    "Gid": 3,
                    "Name": "爱奇艺黄金会员月卡直充",
                    "SalePrice": "16.30",
                    "StockCount": 0,
                }
            ]
        return httpx.Response(200, json={"goodsList": goods})

    transport = httpx.MockTransport(handler)
    jobs.run(key, transport)
    jobs.run(key, transport)
    assert seen == ["爱奇艺"]
    with engine.connect() as db:
        q = db.execute(
            select(quotes).where(quotes.c.merchant_key == "kbb_dong:3")
        ).one()
        assert (q.total_cents, q.source_url, q.stock_status) == (
            1630,
            "https://dong.im01.cn/",
            "in_stock",
        )
    enabled[0] += 86400
    jobs.run(key, transport)
    assert seen[1:] == list(adapters.DOMESTIC_KEYWORDS)


def test_form_probe_rejects_unfiltered_page(enabled):
    def handler(request):
        return httpx.Response(
            200,
            json={
                "goodsList": [{"Gid": 9, "Name": "腾讯视频会员月卡", "SalePrice": "19"}]
            },
        )

    jobs.run("kbb_dong", httpx.MockTransport(handler))
    with engine.begin() as db:
        sync(db)
        src = db.execute(select(sources).where(sources.c.key == "kbb_dong")).one()
        assert (src.enabled, src.last_error) == (False, "probe_unavailable")
