"""A previous low is not evidence of a tier1 drop unless the baseline was tier1 too."""

from datetime import datetime, timedelta

import pytest
from sqlalchemy import insert, select, update

from app.core.config import Settings, settings
from app.core.db import transaction
from app.core.schema import favorites, quotes, sources, spu_daily_stats, users
from app.core.security import now
from app.normalize.pipeline import ZONE
from app.normalize.tier_history import record


def test_feature_switch_fails_closed(monkeypatch):
    for value in ("", "typo", "false"):
        monkeypatch.setenv("ENABLE_TIER1_WHITELIST", value)
        assert Settings().enable_tier1_whitelist is False
    monkeypatch.delenv("ENABLE_TIER1_WHITELIST")
    assert Settings().enable_tier1_whitelist is False
    assert Settings().ai_shadow_enabled is False


@pytest.mark.parametrize("path", ["/v1/deals", "/v1/search?q=Plus", "/v1/spu/1"])
def test_disabled_opts_are_inert_even_when_malformed(client, path):
    before = client.get(path, headers=client.admin)
    again = client.get(
        path
        + ("&" if "?" in path else "?")
        + "include_tier2=garbage&include_tier3=true",
        headers=client.admin,
    )
    assert again.status_code == before.status_code == 200
    assert again.content == before.content
    assert again.headers["etag"] == before.headers["etag"]


def test_changes_never_falls_back_to_mixed_sources_or_previous_low(client, monkeypatch):
    sid = 1
    t = now()
    day = (datetime.fromtimestamp(t, ZONE).date() - timedelta(days=1)).isoformat()

    def get():
        return client.get("/v1/favorites/changes", headers=client.admin).json()[
            "items"
        ][0]

    with transaction() as db:
        source = db.scalar(select(sources.c.id).where(sources.c.key == "steam"))
        uid = db.scalar(select(users.c.id).where(users.c.role == "admin"))
        db.execute(
            insert(favorites).values(
                user_id=uid, target_type="spu", target_id=str(sid), created_at=t
            )
        )
        for label, tier, color, amount in [
            ("gold", "tier1", "green", 1500),
            ("trial", "tier2", "yellow", 200),
            ("short", "tier3", "orange", 100),
        ]:
            db.execute(
                insert(quotes).values(
                    spu_id=sid,
                    source_id=source,
                    merchant_key=label,
                    merchant_name=label,
                    spec_fingerprint=label,
                    delivery="direct",
                    price_cents=amount,
                    total_cents=amount,
                    stock_status="in_stock",
                    spec_match="exact",
                    tier=tier,
                    risk_level=color,
                    risk_flags=[],
                    source_url=None
                    if tier == "tier3"
                    else "https://example.invalid/item",
                    verified_at=t,
                    collected_at=t,
                    updated_at=t,
                    ttl_expires_at=t + 3600,
                )
            )
        db.execute(
            insert(spu_daily_stats).values(
                spu_id=sid,
                date=day,
                lowest_cents=10,
                median_cents=20,
                avg_cents=50,
                channel_count=3,
            )
        )
    legacy = get()
    assert (legacy["current_cents"], legacy["previous_cents"]) == (100, 10)
    monkeypatch.setattr(settings, "enable_tier1_whitelist", True)
    strict = get()
    assert (strict["current_cents"], strict["previous_cents"]) == (1500, None)
    with transaction() as db:
        record(db, sid, day, [1800])
    assert get()["previous_cents"] == 1800
    with transaction() as db:
        db.execute(
            update(quotes)
            .where(quotes.c.tier == "tier1")
            .values(stock_status="out_of_stock")
        )
    assert get()["current_cents"] is None and get()["previous_cents"] is None
    monkeypatch.setattr(settings, "enable_tier1_whitelist", False)
    assert get()["current_cents"] == 100 and get()["previous_cents"] == 10
