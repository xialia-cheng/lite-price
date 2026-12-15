import httpx
import pytest

from app.collectors.adapters import collect
from app.collectors.membership import PublicListingsUnavailable, memberships


@pytest.mark.parametrize(
    ("key", "host"),
    [
        ("cccsup", "vip.cccsup.com"),
        ("dayu", "vip.dayu22.cn"),
        ("kkam", "vip.kkam.cn"),
        ("kkam_tysqu", "tysqu.com"),
    ],
)
def test_guest_html_under_nested_wrappers(key, host):
    url = f"https://{host}/"
    content = """\ufeff
    <!doctype html><div class="goods">
    <article class="goods-list-item" data-goods-id="a">
      <a href="/item/a">爱奇艺黄金会员 月卡</a><del>￥99</del>
      <span>￥19.90</span><span>库存: 3</span>
    </article>
    <div class="product-tile" data-price="25" data-stock="0">
       <a href="/item/b">腾讯视频会员 月卡</a>
    </div>
    <article hidden data-price="1">爱奇艺黄金会员 月卡</article>
    </div>"""

    def handle(request):
        assert request.method == "GET"
        assert str(request.url) == url
        return httpx.Response(200, text=content, headers={"content-type": "text/html"})

    if key in {"kkam", "kkam_tysqu"}:
        # Keep supporting legacy saved SSR captures at the parser boundary,
        # without issuing a GET instead of the shop's POST search protocol.
        results = list(memberships(key, content, url))
    else:
        with httpx.Client(transport=httpx.MockTransport(handle)) as client:
            results = collect(key, [url], client)
    assert [
        (row["product_key"], row["price_cents"], row["stock_status"])
        for _, row in results
    ] == [
        ("iqiyi", 1990, "in_stock"),
        ("tencent-video", 2500, "out_of_stock"),
    ]
    assert all(kind == "quote" and row["duration_days"] == 30 for kind, row in results)


def test_nested_listing_and_bad_record():
    data = """{"result":{"data":{"rows":[null, {"name":"爱奇艺黄金会员 月卡","price":"咨询"},
       {"name":"爱奇艺黄金会员 月卡","price":"19.80","stock":2}]}}}"""
    rows = list(memberships("cccsup", data, "https://vip.cccsup.com/"))
    assert len(rows) == 1 and rows[0][1]["price_cents"] == 1980


def test_spa_shell_is_not_public_inventory():
    shell = '\ufeff<!doctype html><div id="app"></div><script src="/assets/index.js"></script>'
    with pytest.raises(PublicListingsUnavailable, match="No public product cards"):
        list(memberships("kkam", shell, "https://vip.kkam.cn/inside/getGoods"))


def test_visible_fields_stay_in_same_card():
    page = """<div class="goods">
 <article>爱奇艺黄金会员 月卡</article><article>￥2</article>
 <article data-title="百度网盘超级会员 月卡"><span class="old-price">￥99</span>
 <span data-sale-price="19.8" data-inventory="2"></span></article>
 <article>爱奇艺黄金会员 月卡 会员价 ￥1</article>
 <article>爱奇艺黄金会员 月卡 ￥2 ￥3</article></div>"""
    rows = list(memberships("dayu", page, "https://vip.dayu22.cn"))
    assert [
        (r["product_key"], r["price_cents"], r["stock_status"]) for _, r in rows
    ] == [("baidu-svip", 1980, "in_stock")]


def test_guest_fields_beat_login_price():
    page = '{"data":{"goodsList":[{"goodsName":"爱奇艺黄金会员 月卡","guestPrice":"20","price":"1","stockNum":4},{"title":"腾讯视频会员 月卡","price":1,"login_required":true}]}}'
    rows = list(memberships("kkam", page, "https://vip.kkam.cn/inside/getGoods"))
    assert [(r["price_cents"], r["stock_status"]) for _, r in rows] == [
        (2000, "in_stock")
    ]
