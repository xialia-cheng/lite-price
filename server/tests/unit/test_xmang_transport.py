import json
from urllib.parse import parse_qs

import httpx
import pytest
from sqlalchemy import select

from app.catalog.registry import sync
from app.collectors.adapters import KKAM_KEYWORDS, XMANG_KEYWORDS, Adapter, collect
from app.collectors.membership import listings, membership_rows
from app.core.config import settings
from app.core.db import transaction
from app.core.schema import quotes, sources
from app.normalize.pipeline import ingest, match

URL = "https://xmang.cc/inside/getGoods"
EXPECTED = {
    "百度网盘",
    "夸克",
    "阿里云盘",
    "迅雷",
    "WPS",
    "哔哩哔哩",
    "爱奇艺",
    "腾讯视频",
    "优酷",
    "芒果",
    "QQ音乐",
    "网易云",
    "365",
    "京东",
    "88VIP",
}


def goods(title, gid=1):
    return {"Name": title, "Gid": gid, "SalePrice": 20}


def parse(*rows):
    text = json.dumps({"goodsList": rows})
    return list(membership_rows("kbb_xmang", listings("kkam", text), URL))


def test_xmang_uses_only_public_post_searches(monkeypatch):
    now = [0.0]
    seen = []
    real_adapter = Adapter
    monkeypatch.setattr(Adapter, "last", {})
    monkeypatch.setattr(
        "app.collectors.adapters.Adapter",
        lambda client, **kwargs: real_adapter(
            client, lambda: now[0], lambda dt: now.__setitem__(0, now[0] + dt), **kwargs
        ),
    )

    def handler(request):
        assert request.method == "POST" and str(request.url) == URL
        assert request.headers["content-type"] == "application/x-www-form-urlencoded"
        assert (
            "cookie" not in request.headers and "authorization" not in request.headers
        )
        form = parse_qs(request.content.decode())
        assert form["NowPage"] == ["1"] and form["EveryPage"] == ["20"]
        seen.append((form["keyWord"][0], now[0]))
        return httpx.Response(
            200,
            json={
                "goodsList": [goods("优酷会员1个月卡密")]
                if form["keyWord"] == ["优酷"]
                else None
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        rows = collect("kbb_xmang", [URL], client)
        with pytest.raises(ValueError, match="public KKAM"):
            real_adapter(client, guest=True).read(
                URL, form={"NowPage": "1", "EveryPage": "20", "keyWord": "GPT"}
            )
    assert set(XMANG_KEYWORDS) == EXPECTED <= set(KKAM_KEYWORDS)
    assert seen == [(word, 5 * i) for i, word in enumerate(XMANG_KEYWORDS)]
    [(_, row)] = rows
    assert row["source_url"] == "https://xmang.cc/"
    assert match("kbb_xmang", row)["key"] == "youku"


def test_xmang_nonstandard_and_credential_isolation():
    (_, upgrade), (_, short), (_, shared) = parse(
        goods("百度网盘VIP升级SVIP会员1个月"),
        goods("百度网盘SVIP 7天卡", 2),
        goods("百度网盘SVIP共享号5-7天", 3),
    )
    for row in (upgrade, short, shared):
        assert row["risk_flags"] == ["nonstandard"]
        assert row["duration_days"] is None
    assert shared["credential"] and shared["source_url"] is None
    assert (
        list(
            membership_rows(
                "quova",
                [{"title": "百度网盘VIP升级SVIP会员1个月 官方直营", "price": 20}],
                "https://vip.quova.me",
            )
        )
        == []
    )
    bare_text = json.dumps({"goodsList": [goods("SVIP共享号5-7天")]})
    [bare] = listings("kkam", bare_text)
    assert bare["credential"] and bare["url"] is None
    assert not parse(goods("SVIP共享号5-7天"))


def test_xmang_reclassifies_legacy_gid_in_place(client, monkeypatch):
    monkeypatch.setattr(settings, "kbb_xmang_url", URL)
    monkeypatch.setattr(settings, "collector_enabled", True)
    t = 1800000000
    [(_, upgrade)] = parse(goods("百度网盘VIP升级SVIP会员1个月"))
    legacy = dict(upgrade, duration_days=30, risk_flags=[])
    with transaction() as db:
        sync(db)
        source = db.execute(select(sources).where(sources.c.key == "kbb_xmang")).one()
        ingest(db, source, [("quote", legacy)], t - 1)
        old = db.execute(select(quotes).where(quotes.c.source_id == source.id)).one()
        assert old.spec_match == "exact"
        ingest(db, source, [("quote", upgrade)], t)
        new = db.execute(select(quotes).where(quotes.c.source_id == source.id)).one()
        assert new.id == old.id
        assert new.spec_match == "nonstandard"
        assert new.merchant_key == "kbb_xmang:1"


@pytest.mark.parametrize(
    ("title", "days", "flags"),
    [
        ("【账号直充】爱奇艺黄金会员月卡", 30, []),
        ("【帐号直充】爱奇艺黄金会员月卡", 30, []),
        ("【账号直冲】爱奇艺黄金会员月卡", 30, []),
        ("【帐号直冲】爱奇艺黄金会员月卡", 30, []),
        ("【账户直充】爱奇艺黄金会员月卡", 30, []),
        ("【账号自动】爱奇艺黄金会员月卡", 30, []),
        ("【账号充值】爱奇艺黄金会员月卡", 30, []),
        ("【充到账号】爱奇艺黄金会员月卡", 30, []),
        ("【直充账号】爱奇艺黄金会员月卡", 30, []),
        ("【填账号】爱奇艺黄金会员月卡", 30, []),
        ("【充账号】爱奇艺黄金会员月卡", 30, []),
        ("【充手机号】爱奇艺黄金会员月卡", 30, []),
        ("【充手机号】爱奇艺黄金会员7天", None, ["nonstandard"]),
    ],
)
def test_xmang_buyer_topups_keep_public_url(title, days, flags):
    [(_, row)] = parse(goods(title))
    assert row["credential"] is False
    assert row["source_url"] == "https://xmang.cc/"
    assert row["duration_days"] == days
    assert row["risk_flags"] == flags
    assert match("kbb_xmang", row)["key"] == "iqiyi"


@pytest.mark.parametrize(
    "title",
    [
        "【成品号】爱奇艺会员",
        "优酷会员SVIP共享号5-7天",
        "爱奇艺黄金会员月卡账号",
        "【账号直充】爱奇艺黄金会员月卡共享",
        "【账号直充】爱奇艺黄金会员月卡卖号",
    ],
)
def test_xmang_real_credentials_never_keep_public_url(title):
    [(_, row)] = parse(goods(title))
    assert row["credential"] is True
    assert row["source_url"] is None


def test_xmang_unmapped_shared_youku_is_credential_before_spu_filter():
    mapped = goods("优酷SVIP共享号5-7天")
    [listing] = listings("kkam", json.dumps({"goodsList": [mapped]}))
    assert listing["credential"] is True
    assert listing["url"] is None
    [(_, row)] = parse(mapped)
    assert row["credential"] is True and row["source_url"] is None
    unmapped = goods("优酷少儿VIP共享号5-7天")
    [unmapped_listing] = listings("kkam", json.dumps({"goodsList": [unmapped]}))
    assert unmapped_listing["credential"] is True
    assert unmapped_listing["url"] is None
    assert parse(unmapped) == []
