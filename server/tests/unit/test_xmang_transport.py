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
