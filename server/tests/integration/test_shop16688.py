"""16688 hosted shops: one public catalog POST per shop, local filtering."""

import json

import httpx
import pytest

from app.catalog.registry import SHOP16688_SHOPS, SHOP16688_URLS, endpoints
from app.collectors import adapters, jobs
from app.collectors.membership import PublicListingsUnavailable

KEY = "shop16688_s531753"


def payload():
    rows = [
        {
            "goods_no": "G1001",
            "name": "Claude Pro 月卡 直充",
            "price": "140.00",
            "stock_available_quantity": "9",
            "stock_available_status": "normal",
        },
        {
            "goods_no": "G1002",
            "name": "Gemini Pro 月卡 直充",
            "price": "88.50",
            "stock_available_quantity": "0",
            "stock_available_status": "out",
        },
        {
            "goods_no": "G1003",
            "name": "ChatGPT Plus 成品号 账密发货",
            "price": "55.00",
            "stock_available_quantity": "3",
            "stock_available_status": "low",
        },
        {
            "goods_no": "G1004",
            "name": "爱奇艺黄金会员月卡",
            "price": "15.00",
            "stock_available_quantity": "3",
            "stock_available_status": "low",
        },
        {
            "goods_no": "bad",
            "name": "Claude Max 月卡",
            "price": "700.00",
            "stock_available_quantity": "3",
            "stock_available_status": "low",
        },
    ]
    return {"code": 1, "msg": "success", "data": {"list": rows}}


def test_shop16688_catalog_round(monkeypatch):
    monkeypatch.setattr(adapters.Adapter, "last", {})
    quality = {}
    sent = []

    def reply(request):
        sent.append(request)
        assert request.method == "POST"
        assert str(request.url) == "https://www.16688.com.cn/shopApi/goods/list"
        assert json.loads(request.content) == {"shop_no": "S531753"}
        assert request.headers["visitor_key"] == "liteprice-public-reader"
        return httpx.Response(200, json=payload())

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        records = adapters.collect(KEY, [SHOP16688_URLS[KEY]], client, quality=quality)
    assert len(sent) == 1
    # 成品号 and non-AI titles are filtered locally; bad goods_no is skipped.
    assert quality["fetched"] == 2
    by_id = {row["raw_id"]: row for _, row in records}
    assert by_id["G1001"]["product_key"] == "claude-pro"
    assert by_id["G1001"]["price_cents"] == 14000
    assert by_id["G1001"]["source_url"] == "https://www.16688.com.cn/goods/G1001"
    assert by_id["G1002"]["stock_status"] == "out_of_stock"


def test_shop16688_rejects_wrong_shop_or_url(monkeypatch):
    monkeypatch.setattr(adapters.Adapter, "last", {})
    with httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={}))
    ) as client:
        with pytest.raises(ValueError):
            adapters.collect(KEY, ["https://www.16688.com.cn/shop/OTHER"], client)
        adapter = adapters.Adapter(client, guest=True)
        with pytest.raises(ValueError):
            adapter.read(SHOP16688_URLS[KEY], shop16688="OTHER", decimal_json=True)


def test_shop16688_invalid_payload(monkeypatch):
    monkeypatch.setattr(adapters.Adapter, "last", {})
    with (
        httpx.Client(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json={"code": 0, "data": {}})
            )
        ) as client,
        pytest.raises(PublicListingsUnavailable),
    ):
        adapters.collect(KEY, [SHOP16688_URLS[KEY]], client)


def test_shop16688_registered_per_shop():
    urls = endpoints()
    for key, shop_no in SHOP16688_SHOPS.items():
        assert urls[key] == [f"https://www.16688.com.cn/shop/{shop_no}"]
        # Hosted shops share a host; daily budget must stay per shop.
        assert jobs.round_key(key) == "last_round:" + key


def test_shop16688_binds_canonical_product():
    from app.normalize.pipeline import match

    row = {"title": "Claude Pro 月卡 直充", "product_key": "claude-pro"}
    product = match(KEY, row)
    assert product is not None
    assert product["key"] == "claude-pro"
