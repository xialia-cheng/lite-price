"""Anonymous public evidence through review and the existing listing contract."""

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import insert, select, update

from app.catalog import registry
from app.collectors import adapters
from app.collectors.membership import membership_rows, review_editions
from app.core.config import settings
from app.core.db import transaction
from app.core.schema import ai_review_cache, quotes, raw_offers, sources, spu
from app.core.security import now
from app.normalize import ai_review, review_worker
from app.normalize.guest_evidence import eligible, same_edition
from app.normalize.pipeline import ingest, match, rankable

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
    return {
        "id": i,
        "title": title,
        "url": f"/goods?id={i}",
        "price": 12,
        "stock": "in_stock",
    }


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
    assert (
        len({p["id"] for p in registry.PRODUCTS})
        == len({p["key"] for p in registry.PRODUCTS})
        == len(registry.PRODUCTS)
    )
    categories = {c["key"] for c in registry.CATEGORIES if c["enabled"]}
    for key in {
        *CASES.values(),
        "chatgpt-go",
        "chatgpt-plus",
        "chatgpt-pro",
        "chatgpt-team",
        "claude-pro",
        "claude-max-5x",
        "claude-max-20x",
        "gemini-pro",
        "gemini-ultra",
        "cursor-pro",
        "cursor-ultra",
        "supergrok",
        "perplexity-pro",
        "midjourney-basic",
        "midjourney-standard",
        "midjourney-pro",
        "midjourney-mega",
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


def test_expanded_ai_spu_tiers_and_aliases_sync_and_match(client):
    expected_new_spus = {
        329: "ChatGPT Go",
        330: "Google AI Ultra",
        331: "Cursor Ultra",
        332: "Midjourney Standard",
        333: "Midjourney Pro",
        334: "Midjourney Mega",
    }
    cases = [
        ("ChatGPT Go 月卡", "chatgpt-go"),
        ("GPT Go 月付", "chatgpt-go"),
        ("ChatGPT Pro 会员 月卡", "chatgpt-pro"),
        ("Claude Pro 专业版 月卡", "claude-pro"),
        ("克劳德 Pro 月卡", "claude-pro"),
        ("Gemini Advanced 月卡", "gemini-pro"),
        ("Gemini Ultra 月卡", "gemini-ultra"),
        ("Google AI Ultra 月付", "gemini-ultra"),
        ("Cursor Pro 专业版 月卡", "cursor-pro"),
        ("Cursor Ultra 月卡", "cursor-ultra"),
        ("Grok Plus 月卡", "supergrok"),
        ("Grok 会员 30天", "supergrok"),
        ("PPLX Pro 月卡", "perplexity-pro"),
        ("Perplexity 专业版 月卡", "perplexity-pro"),
        ("Midjourney 基础版 月卡", "midjourney-basic"),
        ("MJ 标准版 月卡", "midjourney-standard"),
        ("MJ Pro 月卡", "midjourney-pro"),
        ("MJ Mega 月卡", "midjourney-mega"),
        ("Notion Plus 会员 月卡", "notion-plus"),
        ("Notion 进阶版 月卡", "notion-plus"),
    ]
    with transaction() as db:
        registry.sync_catalog(db)
        db.execute(
            sources.update()
            .where(sources.c.key == "dayu")
            .values(enabled=1, health="healthy")
        )
        source = db.execute(sources.select().where(sources.c.key == "dayu")).one()
        spu_rows = {
            row.id: row
            for row in db.execute(
                spu.select().where(spu.c.id.in_(list(expected_new_spus)))
            )
        }
        assert set(spu_rows) == set(expected_new_spus)
        for sid, expected_name in expected_new_spus.items():
            assert spu_rows[sid].name == expected_name
            assert spu_rows[sid].status == "active"
            assert spu_rows[sid].risk_level == "normal"

    rows = [
        row
        for _, row in membership_rows(
            "dayu",
            [listing(title, i) for i, (title, _) in enumerate(cases, start=1)],
            URL,
        )
    ]
    assert len(rows) == len(cases)
    by_title = {row["title"]: row for row in rows}
    for title, expected_key in cases:
        row = by_title[title]
        assert eligible(source, row), title
        assert same_edition(row, CATALOG[expected_key]), (title, expected_key)
        assert review_editions(ai_review.normalize_title(title)) == {expected_key}, (
            title
        )


def test_explicit_plan_only_no_ambiguous_aiprice_matches(client):
    for title, expected in (
        ("ChatGPT Plus", "chatgpt-plus"),
        ("Claude Pro", "claude-pro"),
        ("Cursor Pro", "cursor-pro"),
        ("Google AI Pro", "gemini-pro"),
        ("Notion Plus", "notion-plus"),
        ("Perplexity Pro", "perplexity-pro"),
        ("Grok Plus", "supergrok"),
        ("SuperGrok", "supergrok"),
    ):
        for suffix in ("", " 月卡"):
            assert match("aiprice", {"title": title + suffix}) == CATALOG[expected]
    for word in ("Heavy", "重度", "API", "年", "季", "周", "日", "拼车", "试用"):
        for suffix in ("", " 月卡"):
            assert match("aiprice", {"title": f"Grok Plus {word}{suffix}"}) is None
    assert match("aiprice", {"title": "Grok Plus", "duration_days": 90}) is None
    assert match("aiprice", {"title": "Cursor Pro+"}) is None
    bad_terms = ("10天", "14天 月卡", "2个月 月卡", "/Pro 月卡", "1小时", "10次")
    for term in bad_terms:
        title = f"Grok Plus {term}"
        assert match("aiprice", {"title": title}) is None
        assert match("aiprice", {"title": title, "product_key": "grok-premium"}) is None
    for title in (
        "【账号直充】Grok Plus",
        "Grok Plus 30天 直充",
        "月卡 Grok Plus 卡密",
    ):
        assert match("aiprice", {"title": title}) == CATALOG["supergrok"]
        assert (
            match("aiprice", {"title": title, "product_key": "grok-premium"})
            == CATALOG["supergrok"]
        )
    assert (
        match("aiprice", {"title": "Grok Premium", "product_key": "grok-premium"})
        == CATALOG["supergrok"]
    )
    assert match("steam", {"title": "Grok Plus"}) is None
    for title, slug in (
        ("Grok", "grok-premium"),
        ("Cursor", "cursor-pro"),
        ("ChatGPT", "gpt-plus"),
        ("Claude", "claude-pro"),
        ("Gemini", "gemini-pro"),
        ("Notion", "notion-plus"),
        ("Perplexity", "perplexity-pro"),
        ("SuperGrok Heavy", "grok-premium"),
        ("SuperGrok 重度", "grok-premium"),
        ("Grok Plus API", "grok-premium"),
    ):
        assert match("aiprice", {"title": title, "product_key": slug}) is None

    items = [
        {
            "product": title,
            "url": "https://aiprice.club/market/category/" + slug,
            "lowest_cny": 99,
            "in_stock_offers": 1,
        }
        for title, slug in (
            ("Grok Plus", "grok-plus"),
            ("Grok", "grok"),
            ("Cursor", "cursor"),
            ("SuperGrok Heavy", "supergrok-heavy"),
            *((f"Grok Plus {term}", "grok-premium") for term in bad_terms),
        )
    ]
    with transaction() as db:
        source = db.execute(select(sources).filter_by(key="aiprice")).one()
        for days in (None, "30"):
            items.append(
                dict(items[0], duration_days=days, merchant_key=f"sample:{days}")
            )
        rows = list(adapters.aiprice({"items": items}))
        assert ingest(db, source, rows, now()) == 3
        stored = db.execute(select(quotes)).all()
        assert len(rankable(stored, now())) == 3
        assert {q.spu_id for q in stored} == {CATALOG["supergrok"]["id"]}
        assert set(
            db.scalars(
                select(raw_offers.c.raw_title).filter_by(normalize_status="unmatched")
            )
        ) == {
            "Grok",
            "Cursor",
            "SuperGrok Heavy",
            *(f"Grok Plus {term}" for term in bad_terms),
        }


def test_guest_product_keys_cannot_bypass_monthly_title_scope(client):
    with transaction() as db:
        t = now()
        for key in ("kkam", "acg_faka", "dujiao_next"):
            source = db.execute(select(sources).filter_by(key=key)).one()
            entries = [
                listing(title, i)
                for i, title in enumerate(
                    (
                        "Ｇｒｏｋ Plus",
                        "Grok Plus 7天",
                        "SuperGrok Heavy 月卡",
                        "Grok Plus 重度 月卡",
                        "Grok Plus API 月卡",
                        "Grok Plus 试用 月卡",
                        "Grok Plus 拼车 月卡",
                        "Grok Plus/Pro 月卡",
                        "Grok Plus 14天 月卡",
                        "SuperGrok 1小时 月卡",
                        "Grok Plus 2个月 月卡",
                    ),
                    1,
                )
            ]
            entries.append(dict(listing("Grok Plus", 12), duration_days=90))
            rows = list(membership_rows(key, entries, "https://example.org/"))
            assert rows[0][1]["duration_days"] == 30
            assert not rows[0][1]["risk_flags"]
            ingest(db, source, rows, t)
            stored = db.execute(select(quotes).filter_by(source_id=source.id))
            [only] = [q for q in stored if rankable([q], t)]
            assert only.spu_id == CATALOG["supergrok"]["id"]
            assert only.merchant_key == f"{key}:1"
