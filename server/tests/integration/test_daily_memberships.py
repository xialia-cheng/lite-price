"""Anonymous public evidence through review and the existing listing contract."""

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import insert, select, update

from app.catalog import registry
from app.collectors import adapters
from app.collectors.membership import membership_rows
from app.core.config import settings
from app.core.db import transaction
from app.core.schema import ai_review_cache, quotes, sources
from app.core.security import now
from app.normalize import ai_review, review_worker
from app.normalize.guest_evidence import eligible, same_edition
from app.normalize.pipeline import ingest

CATALOG = {p["key"]: p for p in registry.PRODUCTS}
CASES = {
    "ChatGPT Team 月付": "chatgpt-team",
    "Claude Max 5x 月卡": "claude-max-5x",
    "Claude Max 20倍 直充 30天": "claude-max-20x",
    "SuperGrok 月卡": "supergrok",
    "京东 PLUS 会员年卡": "jd-plus",
    "淘宝 88VIP 1年": "taobao-88vip",
    "芒果TV VIP 月卡": "mango-tv-vip",
    "网易云音乐黑胶VIP 月卡": "netease-cloud-black-vip",
    "QQ音乐豪华绿钻 月付": "qq-music-green-deluxe",
}
URL = "https://vip.dayu22.cn/front/goods/goods_list"


def listing(title, i=1):
    return dict(
        id=i,
        title=title,
        url=f"/goods?id={i}",
        price=12,
        stock="in_stock",
    )


def test_keyword_sets_and_catalog():
    assert set(adapters.AI_CARD_KEYWORDS) == {
        "GPT",
        "Claude",
        "Gemini",
        "Grok",
        "Cursor",
        "Perplexity",
        "Midjourney",
        "Notion",
    }
    assert len(adapters.AI_CARD_KEYWORDS) == 8
    assert len(adapters.XMANG_KEYWORDS) == len(set(adapters.XMANG_KEYWORDS)) <= 15
    assert all(adapters.AI_CARD_KEYWORDS + adapters.XMANG_KEYWORDS)
    categories = {c["key"] for c in registry.CATEGORIES if c["enabled"]}
    for key in {
        *CASES.values(),
        "chatgpt-plus",
        "chatgpt-pro",
        "claude-pro",
        "gemini-pro",
        "cursor-pro",
        "perplexity-pro",
        "midjourney-basic",
        "notion-plus",
        "bilibili",
        "iqiyi",
        "tencent-video",
        "youku",
        "baidu-svip",
        "quark-vip",
        "aliyun-vip",
        "xunlei-vip",
        "wps-pro",
        "microsoft-365",
    }:
        assert CATALOG[key]["category_key"] in categories
        assert CATALOG[key]["risk_level"] == "normal"


def test_unbound_daily_titles_to_verified_quotes(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_review_enabled", True)
    monkeypatch.setattr(settings, "ai_api_key", SecretStr("demo"))
    monkeypatch.setattr(settings, "ai_api_base", "https://review.example/v1")
    monkeypatch.setattr(settings, "ai_model", "demo")
    rows = list(
        membership_rows(
            "dayu", [listing(title, i) for i, title in enumerate(CASES, 1)], URL
        )
    )
    assert len(rows) == len(CASES)
    with transaction() as db:
        db.execute(
            update(sources)
            .where(sources.c.key == "dayu")
            .values(enabled=1, health="healthy")
        )
        source = db.execute(select(sources).where(sources.c.key == "dayu")).one()
        for _, row in rows:
            title = row["title"]
            product = CATALOG[CASES[title]]
            assert eligible(source, row) and same_edition(row, product), title
            assert row["duration_days"] == product["spec"]["duration_days"]
            db.execute(
                insert(ai_review_cache).values(
                    content_hash=ai_review.content_hash(title, "kawang", "CNY"),
                    verdict="accept",
                    category=product["category_key"],
                    suggested_spu_key=product["key"],
                    reason="ok",
                    reviewed_at=now(),
                )
            )
        ingest(db, source, rows, now())
        assert not db.execute(select(quotes)).all()
    review_worker.review_pending(
        transport=httpx.MockTransport(lambda _: pytest.fail("cache miss"))
    )
    deals = client.get("/v1/deals", headers=client.admin).json()["items"]
    assert {d["id"] for d in deals} == {CATALOG[k]["id"] for k in CASES.values()}


@pytest.mark.parametrize(
    "bad,key",
    [
        ("京东PLUS 月卡", "jd-plus"),
        ("88VIP年卡补差", "taobao-88vip"),
        ("88VIP年卡+京东PLUS年卡", "taobao-88vip"),
        ("淘宝88VIP月卡", "taobao-88vip"),
        ("Claude Max 20x 月卡", "claude-max-5x"),
        ("Claude Max 5x 月卡×2", "claude-max-5x"),
        ("Claude Max 月卡", "claude-max-5x"),
        ("SuperGrok Heavy 月卡", "supergrok"),
        ("ChatGPT Team 车位 月卡", "chatgpt-team"),
        ("ChatGPT Team 拼车 月卡", "chatgpt-team"),
        ("ChatGPT Team 邀请 月卡", "chatgpt-team"),
    ],
)
def test_term_or_plan_mismatch_is_not_promotable(client, bad, key):
    with transaction() as db:
        db.execute(update(sources).where(sources.c.key == "dayu").values(enabled=1))
        source = db.execute(select(sources).where(sources.c.key == "dayu")).one()
        for _, row in membership_rows("dayu", [listing(bad)], URL):
            assert not (eligible(source, row) and same_edition(row, CATALOG[key]))


@pytest.mark.parametrize("key", ["acg_faka", "dujiao_next"])
def test_legacy_card_identity_must_still_match_host(client, key):
    with transaction() as db:
        db.execute(
            update(sources)
            .where(sources.c.key == key)
            .values(enabled=1, base_url="https://cards.example.org")
        )
        source = db.execute(select(sources).where(sources.c.key == key)).one()
        [(_, row)] = membership_rows(
            key, [listing("ChatGPT Team 月付")], "https://cards.example.org/search"
        )
        for merchant in (
            f"{key}:1",
            f"{key}:other.example.org:1",
            f"{key}:cards.example.org:2",
        ):
            assert not eligible(source, dict(row, merchant_key=merchant))
        row["merchant_key"] = f"{key}:cards.example.org:1"
        assert eligible(source, row)


def test_diy_partial_result_preserved_at_retry_limit(monkeypatch):
    monkeypatch.setattr(settings, "dayu_sign_key", SecretStr("offline"))
    monkeypatch.setattr(adapters.Adapter, "last", {})
    tick, seen = [1800000000.0], []
    reader = adapters.Adapter

    def pause(delay):
        tick[0] += delay

    def reply(req):
        keyword = req.url.params["keyword"]
        assert keyword and keyword in adapters.XMANG_KEYWORDS
        seen.append(keyword)
        if len(seen) % 4:
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                "code": 200,
                "data": {
                    "list": [
                        {
                            "id": 8,
                            "name": "京东 PLUS 会员年卡",
                            "price": "88.00",
                            "inventory": 1,
                        }
                    ]
                },
            },
        )

    monkeypatch.setattr(
        adapters,
        "Adapter",
        lambda http, **kw: reader(http, lambda: tick[0], pause, **kw),
    )
    quality = {}
    with httpx.Client(transport=httpx.MockTransport(reply)) as http:
        [(_, row)] = adapters.collect("dayu", [URL], http, quality=quality)
    assert row["duration_days"] == 365 and row["price_cents"] == 8800
    assert len(seen) == 48 and quality["skipped_keywords"] == 3
