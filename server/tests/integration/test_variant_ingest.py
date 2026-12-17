from collections import Counter, defaultdict

from sqlalchemy import select

from app.catalog.registry import PRODUCTS
from app.core.db import transaction
from app.core.schema import price_history, quotes, raw_offers, sources
from app.core.security import now
from app.normalize.pipeline import _stage, ingest, rankable


def test_variant_conflicts_are_terminal_but_credentials_remain_redacted(client):
    conflicts = [
        "ChatGPT Plus 租号",
        "ChatGPT Plus 租用",
        "ChatGPT Pro 月卡",
        "ChatGPT TEAM月卡",
        "ChatGPT Go",
        "Claude Max 月卡",
        "Claude ultra",
    ]
    credentials = ["共享号", "拼车", "合租", "号池", "共享租号"]
    normal = ["ChatGPT Plus 月卡", "ChatGPT Plus Google promo"]
    short = ["ChatGPT Plus 7天直充", "ChatGPT Plus 1日直充", "ChatGPT Plus 试用"]
    titles = conflicts + credentials + normal + short
    records = [
        (
            "quote",
            {
                "title": title,
                "product_key": "claude-pro"
                if title.startswith("Claude")
                else "chatgpt-plus",
                "merchant_key": str(i),
                "price_cents": 1000,
                "stock_status": "in_stock",
                "delivery": "direct",
            },
        )
        for i, title in enumerate(titles)
    ]
    counts = Counter()
    t = now()
    with transaction() as db:
        source = db.execute(select(sources).filter_by(key="kkam")).one()
        assert ingest(db, source, records, t, counts=counts) == len(normal + short)
        assert counts["variant_rejected"] == len(conflicts)
        assert counts["credential"] == len(credentials)
        assert counts["unmatched"] == 0
        rejected = db.execute(
            select(raw_offers).filter_by(
                source_id=source.id, normalize_status="rejected"
            )
        ).all()
        assert all(row.spu_id is None for row in rejected)
        assert Counter(row.raw_title for row in rejected) == Counter(
            conflicts + credentials
        )
        assert all(
            row.raw_payload["rule_risk_level"] == "red"
            and "source_url" not in row.raw_payload
            for row in rejected
            if row.raw_title in credentials
        )
        stored = db.execute(select(quotes).filter_by(source_id=source.id)).all()
        assert Counter(row.spec_match for row in stored) == {
            "exact": len(normal),
            "nonstandard": len(short),
        }
        assert len(rankable(stored, t)) == len(normal)
        assert len(
            db.execute(select(price_history).filter_by(source_id=source.id)).all()
        ) == len(normal)
        clean_counts = Counter()
        ingest(db, source, records[-1:], t + 1, counts=clean_counts)
        assert "variant_rejected" not in clean_counts
        unchanged_counts = {}
        assert (
            ingest(
                db, source, records[:1], t + 2, unchanged=True, counts=unchanged_counts
            )
            == 0
        )
        assert unchanged_counts == {"variant_rejected": 1}
        assert (
            db.scalar(
                select(raw_offers.c.normalize_status).where(
                    raw_offers.c.fetched_at == t + 2
                )
            )
            == "rejected"
        )


def test_all_catalog_bindings_still_stage_their_declared_product(client):
    """Replay every declared binding without optional region or warranty data."""
    pending = defaultdict(dict)
    counts = Counter()
    t = now()
    with transaction() as db:
        feeds = {s.key: s for s in db.execute(select(sources))}
        for product in PRODUCTS:
            for i, rule in enumerate(product["bindings"]):
                row = {
                    "title": " ".join(rule.get("title_keywords", [product["name"]])),
                    "merchant_key": f"sku:{product['id']}:{i}",
                    "price_cents": 1000,
                    "stock_status": "in_stock",
                }
                if "product_key" in rule:
                    row["product_key"] = rule["product_key"]
                sid = _stage(db, feeds[rule["source"]], row, t, False, pending, counts)
                assert sid == product["id"], (product["key"], rule)
        assert "variant_rejected" not in counts


def test_rental_terms_do_not_block_game_or_vps_bindings(client):
    with transaction() as db:
        for source_key, key in (
            ("steam", "steam-1145360"),
            ("vultr", "vps-vultr-vc2-1c-1gb"),
        ):
            source = db.execute(select(sources).filter_by(key=source_key)).one()
            row = {"title": "租用 Pro", "product_key": key, "price_cents": 1000}
            assert ingest(db, source, [("quote", row)], now()) == 1
            assert (
                db.scalar(
                    select(raw_offers.c.normalize_status).where(
                        raw_offers.c.source_id == source.id
                    )
                )
                == "matched"
            )
