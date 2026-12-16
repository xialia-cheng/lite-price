"""Only exact term + plan evidence may leave the review queue."""

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import insert, select, update

from app.catalog.registry import CATEGORIES, PRODUCTS
from app.collectors.card_catalogs import entries
from app.collectors.membership import membership_rows
from app.core.config import settings
from app.core.db import transaction
from app.core.schema import ai_review_cache, sources
from app.core.security import now
from app.normalize import ai_review, review_worker
from app.normalize.card_terms import card_duration, exact_card_key
from app.normalize.guest_evidence import eligible, same_edition
from app.normalize.pipeline import ingest

CATALOG = {p["key"]: p for p in PRODUCTS}
GROUPS = {"subscription", "media", "storage", "office", "member"}


def test_memberships_unique_and_period_aliases():
    assert len({i["id"] for i in PRODUCTS}) == len(CATALOG) == len(PRODUCTS)
    assert GROUPS <= {c["key"] for c in CATEGORIES}
    normal = [
        p
        for p in PRODUCTS
        if p["category_key"] in GROUPS and p["risk_level"] == "normal"
    ]
    assert len(normal) >= 180
    for p in normal:
        assert p["review_aliases"]
        spec = p["spec"]
        if "period" not in spec:
            continue
        assert CATALOG[spec["edition"]]["category_key"] == p["category_key"]
        for name in (p["name"], *p["review_aliases"]):
            title = ai_review.normalize_title(name)
            assert exact_card_key(title) == p["key"], title
            assert card_duration(title) == spec["duration_days"]


@pytest.mark.parametrize(
    "term,days",
    [
        ("季卡", 90),
        ("季付", 90),
        ("3个月", 90),
        ("年卡", 365),
        ("年付", 365),
        ("1年", 365),
        ("12个月", 365),
    ],
)
def test_anonymous_card_terms(term, days):
    product = {
        "id": 1,
        "status": 1,
        "name": "爱奇艺黄金会员 " + term,
        "price": 19,
        "stock_state": 4,
    }
    [listing] = entries("acg_faka", {"code": 200, "data": [product]})
    assert listing["duration_days"] == days
    [(_, row)] = membership_rows(
        "acg_faka", [listing], "https://example.org/user/api/index/commodity"
    )
    expected = "iqiyi-annual" if days == 365 else "iqiyi-quarterly"
    assert row["duration_days"] == days and row["product_key"] == expected
    assert not row["risk_flags"]
    assert same_edition(row, CATALOG[expected])
    assert not same_edition(row, CATALOG["iqiyi"])


@pytest.mark.parametrize(
    "term",
    [
        "季卡年卡",
        "13个月",
        "21年",
        "季付月付",
        "3个月补差",
        "会员升级季卡",
        "年卡×2",
        "连续包月年卡",
    ],
)
def test_mixed_terms_fail_closed(term):
    assert exact_card_key("爱奇艺黄金会员" + term) is None
    [(_, row)] = membership_rows(
        "kkam",
        [
            {
                "id": "2",
                "title": "爱奇艺黄金会员" + term,
                "price": 11,
                "stock": "in_stock",
            }
        ],
        "https://vip.kkam.cn/",
    )
    assert "nonstandard" in row["risk_flags"]


@pytest.mark.parametrize(
    "risk",
    [
        "试用",
        "1天",
        "3天",
        "7天",
        "黑卡",
        "尼区",
        "土区",
        "印区",
        "菲区",
        "巴基斯坦区",
        "拼车",
        "合租",
        "代下",
    ],
)
def test_risk_cannot_enter_ai_batch(risk):
    assert not ai_review.safe_title("ChatGPT Plus 月卡 " + risk)
    assert ai_review.safe_title("爱奇艺黄金会员 31天")


def test_exact_terms_through_review_and_deals(client, monkeypatch):
    for k, v in {
        "ai_review_enabled": True,
        "ai_api_key": SecretStr("mock"),
        "ai_api_base": "https://review.example/v1",
        "ai_model": "mock",
    }.items():
        monkeypatch.setattr(settings, k, v)
    cases = {
        "爱奇艺黄金会员 3个月": "iqiyi-quarterly",
        "爱奇艺黄金会员 年卡": "iqiyi-annual",
        "爱奇艺黄金会员 连续包月": "iqiyi-recurring",
        "微软365家庭版 年付": "microsoft-365-family-annual",
        "B站电视联合会员 年卡": "bilibili-tv-joint-annual",
    }
    rows = list(
        membership_rows(
            "dayu",
            [
                {
                    "id": i,
                    "title": title,
                    "price": 120,
                    "stock": "in_stock",
                    "url": f"/goods?id={i}",
                }
                for i, title in enumerate(cases, 1)
            ],
            "https://vip.dayu22.cn/front/goods/goods_list",
        )
    )
    assert len(rows) == len(cases)
    with transaction() as db:
        db.execute(
            update(sources)
            .where(sources.c.key == "dayu")
            .values(enabled=1, health="healthy")
        )
        source = db.execute(select(sources).where(sources.c.key == "dayu")).one()
        for _, row in rows:
            p = CATALOG[cases[row["title"]]]
            assert eligible(source, row) and same_edition(row, p)
            db.execute(
                insert(ai_review_cache).values(
                    content_hash=ai_review.content_hash(row["title"], "kawang", "CNY"),
                    verdict="accept",
                    category=p["category_key"],
                    suggested_spu_key=p["key"],
                    reason="ok",
                    reviewed_at=now(),
                )
            )
        ingest(db, source, rows, now())
    review_worker.review_pending(
        transport=httpx.MockTransport(lambda _: pytest.fail("cache miss"))
    )
    deals = client.get("/v1/deals", headers=client.admin).json()["items"]
    assert {d["id"] for d in deals} == {CATALOG[k]["id"] for k in cases.values()}
