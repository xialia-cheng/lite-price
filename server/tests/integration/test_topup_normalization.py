from collections import Counter

from sqlalchemy import select

from app.catalog.registry import PRODUCTS
from app.core.db import engine
from app.core.schema import quotes, raw_offers, sources
from app.core.security import now
from app.normalize.pipeline import ingest


def test_xmang_ingest_distinguishes_topup_from_credentials(client):
    url = "https://xmang.cc/"
    accepted = [
        ("【账 号直充】爱奇艺黄金会员月卡", 30),
        ("【充手机号】爱奇艺黄金会员月卡", 30),
        ("【充手机号】爱奇艺黄金会员7天", 7),
    ]
    rejected = [
        ("【成品号】爱奇艺会员", "iqiyi", "direct"),
        ("优酷SVIP共享号5-7天", "youku", "direct"),
        ("爱奇艺账号", "iqiyi", "直充"),
        ("【账号直充】爱奇艺拼车月卡", "iqiyi", "direct"),
        ("【账号直充】爱奇艺账号月卡", "iqiyi", "direct"),
        ("【账号直充】爱奇艺黄金会员月卡", "iqiyi", "shared account"),
    ]
    records = [(title, "iqiyi", "direct", days) for title, days in accepted] + [
        (title, key, delivery, 30) for title, key, delivery in rejected
    ]
    counts = Counter()
    with engine.begin() as db:
        source = db.execute(
            select(sources).where(sources.c.key == "kbb_xmang"),
        ).one()
        assert ingest(
            db,
            source,
            [
                (
                    "quote",
                    {
                        "title": title,
                        "product_key": key,
                        "price_cents": 1000,
                        "merchant_key": str(i),
                        "source_url": url,
                        "delivery": delivery,
                        "duration_days": days,
                        "stock_status": "in_stock",
                    },
                )
                for i, (title, key, delivery, days) in enumerate(records)
            ],
            now(),
            counts=counts,
        ) == len(accepted)
        iqiyi_id = next(p["id"] for p in PRODUCTS if p["key"] == "iqiyi")
        stored = list(db.execute(select(quotes).where(quotes.c.source_id == source.id)))
        assert sorted(row.spec_match for row in stored) == [
            "exact",
            "exact",
            "nonstandard",
        ]
        assert all(row.spu_id == iqiyi_id for row in stored)
        assert all(
            row.source_url == (url if row.spec_match == "exact" else None)
            for row in stored
        )
        assert [
            row.risk_level for row in stored if row.spec_match == "nonstandard"
        ] == ["orange"]
        assert all("credential" not in row.risk_flags for row in stored)
        blocked = list(
            db.execute(
                select(raw_offers).where(
                    raw_offers.c.source_id == source.id,
                    raw_offers.c.normalize_status == "rejected",
                )
            )
        )
        assert counts["credential"] == len(blocked) == len(rejected)
        assert Counter(row.raw_title for row in blocked) == Counter(
            title for title, _, _ in rejected
        )
        assert all(
            row.raw_id is None
            and row.raw_payload["rule_risk_level"] == "red"
            and "source_url" not in row.raw_payload
            for row in blocked
        )
