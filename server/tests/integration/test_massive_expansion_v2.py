"""End-to-end tests for massive public sources v2, currency safety, delivery peers, and legacy SQLite upgrade."""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx
from sqlalchemy import create_engine, insert, select

from app.catalog import registry
from app.collectors import adapters, card_catalogs, jobs
from app.collectors.membership import memberships
from app.core.config import Settings, settings
from app.core.db import engine
from app.core.schema import categories, quotes, sources, spu
from app.normalize.pipeline import match

BATCH3 = Path("tests/fixtures/batch3")
BATCH4 = Path("tests/fixtures/batch4")
TODAY = int(datetime(2026, 12, 16, tzinfo=UTC).timestamp())


def test_nine_new_sources_and_all_nine_categories_in_deals(client, monkeypatch):
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(jobs, "now", lambda: TODAY)
    monkeypatch.setattr("app.catalog.routes.now", lambda: TODAY)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    original_adapter = adapters.Adapter
    delays = []
    monkeypatch.setattr(
        adapters,
        "Adapter",
        lambda c, **kw: original_adapter(
            c, clock=lambda: sum(delays), sleep=delays.append, **kw
        ),
    )

    def read3(name):
        return (BATCH3 / name).read_bytes()

    def read4(name):
        return (BATCH4 / name).read_bytes()

    fixtures = {
        "frankfurter": read3("frankfurter.json"),
        "openrouter": read3("openrouter.json"),
        "mofcloud": read3("mofcloud.csv"),
        "united_compute": read3("united_compute.json"),
        "porkbun": read3("porkbun.json"),
        "gog": read4("gog.json"),
        "shadeform": read4("shadeform.json"),
        "vast_ai": read4("vast_ai.json"),
        "dnsimple": read4("dnsimple.html"),
        "namecom": read4("namecom.html"),
        "vultr": read4("vultr.json"),
        "linode": read4("linode.json"),
        "aws_lightsail": read4("aws_lightsail.json"),
        "ovh_vps": read4("ovh_vps.json"),
        "kbb_xmang": json.dumps(
            {
                "goodsList": [
                    {
                        "Gid": 11,
                        "Name": "百度网盘超级会员 月卡",
                        "SalePrice": "18.00",
                        "Stock": 10,
                    },
                    {
                        "Gid": 12,
                        "Name": "WPS超级会员Pro 月卡",
                        "SalePrice": "22.00",
                        "Stock": 10,
                    },
                    {
                        "Gid": 13,
                        "Name": "爱奇艺黄金会员 月卡",
                        "SalePrice": "19.00",
                        "Stock": 10,
                    },
                    {
                        "Gid": 15,
                        "Name": "美团外卖会员 月卡",
                        "SalePrice": "15.00",
                        "Stock": 10,
                    },
                ]
            }
        ).encode(),
        "dujiao_next_burstpro_ai_online": json.dumps(
            {
                "status_code": 0,
                "data": [
                    {
                        "id": 21,
                        "slug": "gpt-plus",
                        "title": "ChatGPT Plus 月卡 直充",
                        "purchase_type": "guest",
                        "min_purchase_quantity": 1,
                        "is_active": True,
                        "price_amount": "140.00",
                        "stock_status": "in_stock",
                    }
                ],
            }
        ).encode(),
    }

    with engine.begin() as db:
        registry.sync(db)

    for key, body in fixtures.items():
        jobs.run(
            key,
            httpx.MockTransport(lambda _req, b=body: httpx.Response(200, content=b)),
        )

    expected_cats = {
        "subscription",
        "storage",
        "office",
        "media",
        "compute",
        "games",
        "vps",
        "domains",
        "member",
    }
    id_to_key = {p["id"]: p["key"] for p in registry.PRODUCTS}
    by_key = {}
    for cat in expected_cats:
        res = client.get(
            "/v1/deals", params={"category": cat, "limit": 100}, headers=client.admin
        )
        assert res.status_code == 200
        for item in res.json()["items"]:
            by_key[id_to_key[item["id"]]] = item
    assert {item["category_key"] for item in by_key.values()} == expected_cats
    assert (
        "rtx4090-24gb-hour" in by_key
        and by_key["rtx4090-24gb-hour"]["channel_count"] >= 2
    )
    assert by_key["steam-1091500"]["lowest_cents"] == 8900
    assert by_key["domain-com-registration"]["channel_count"] == 3
    assert by_key["domain-com-registration"]["lowest_cents"] < 10000
    assert by_key["vps-tier-1c-2gb"]["channel_count"] == 3
    vps_detail = client.get(
        f"/v1/spu/{by_key['vps-tier-1c-2gb']['id']}", headers=client.admin
    ).json()
    assert len(vps_detail["quotes"]) == 3
    assert not any(
        "below_median" in q.get("risk_flags", []) for q in vps_detail["quotes"]
    )


def test_currency_safety_and_card_title_risk_guardrails():
    key = next(iter(registry.DUJIAO_NEXT_HOSTS))
    endpoint = registry.AI_CARD_URLS[key]
    payload = {
        "status_code": 0,
        "data": [
            {
                "id": 1,
                "slug": "pro200-cny",
                "title": "ChatGPT Pro 200美元套餐 月卡 直充",
                "purchase_type": "guest",
                "min_purchase_quantity": 1,
                "is_active": True,
                "price_amount": "1450.00",
                "stock_status": "in_stock",
            },
            {
                "id": 2,
                "slug": "pro200-usd-leak",
                "title": "ChatGPT Pro 200美元套餐 月卡 直充",
                "purchase_type": "guest",
                "min_purchase_quantity": 1,
                "is_active": True,
                "price_amount": "200.00",
                "stock_status": "in_stock",
            },
            {
                "id": 3,
                "slug": "raw-usd",
                "title": "ChatGPT Plus 月卡",
                "purchase_type": "guest",
                "min_purchase_quantity": 1,
                "is_active": True,
                "currency_code": "USD",
                "price_amount": "20.00",
                "stock_status": "in_stock",
            },
            {
                "id": 4,
                "slug": "dollar-symbol",
                "title": "ChatGPT Plus $20 月卡",
                "purchase_type": "guest",
                "min_purchase_quantity": 1,
                "is_active": True,
                "price_amount": "140.00",
                "stock_status": "in_stock",
            },
            {
                "id": 5,
                "slug": "tier-120-boundary",
                "title": "ChatGPT Plus 120美元套餐 月卡 直充",
                "purchase_type": "guest",
                "min_purchase_quantity": 1,
                "is_active": True,
                "price_amount": "120.00",
                "stock_status": "in_stock",
            },
            {
                "id": 6,
                "slug": "multi-tier-title",
                "title": "ChatGPT 20美元套餐/100美元档位 月卡 直充",
                "purchase_type": "guest",
                "min_purchase_quantity": 1,
                "is_active": True,
                "price_amount": "700.00",
                "stock_status": "in_stock",
            },
        ],
    }
    rows = list(card_catalogs._ai_entries(key, payload, endpoint, "GPT"))
    assert len(rows) == 1 and rows[0]["id"] == "1"

    # Real guest card normalization + risk/bait checks via kkam/dujiao parser
    offers = [
        row
        for _, row in memberships(
            "kkam",
            json.dumps(
                {
                    "goodsList": [
                        {
                            "Gid": 101,
                            "Name": "【账号直充】ChatGPT Plus会员『1个月』-充手机号",
                            "SalePrice": 145,
                        },
                        {
                            "Gid": 102,
                            "Name": "爱奇艺黄金会员 月卡 30天",
                            "SalePrice": 19,
                        },
                        {
                            "Gid": 103,
                            "Name": "百度网盘超级会员 月卡 代充自己账号",
                            "SalePrice": 18,
                        },
                        {"Gid": 104, "Name": "ChatGPT 成品号 月卡", "SalePrice": 120},
                        {
                            "Gid": 105,
                            "Name": "爱奇艺黄金会员 月卡 一号一次",
                            "SalePrice": 9,
                        },
                        {
                            "Gid": 106,
                            "Name": "百度网盘超级会员 3天体验卡",
                            "SalePrice": 5,
                        },
                    ]
                }
            ),
            "https://vip.kkam.cn/inside/getGoods",
        )
    ]
    by_gid = {r["merchant_key"]: r for r in offers}
    assert by_gid["kkam:101"]["product_key"] == "chatgpt-plus"
    assert (
        by_gid["kkam:101"]["duration_days"] == 30
        and not by_gid["kkam:101"]["risk_flags"]
    )
    assert (
        by_gid["kkam:102"]["product_key"] == "iqiyi"
        and by_gid["kkam:102"]["duration_days"] == 30
    )
    assert (
        by_gid["kkam:103"]["product_key"] == "baidu-svip"
        and not by_gid["kkam:103"]["risk_flags"]
    )
    assert match("kkam", by_gid["kkam:103"])["key"] == "baidu-svip"
    # Credential listing must not leak into normal monthly product match
    assert "kkam:104" not in by_gid or "credential" in by_gid["kkam:104"]["risk_flags"]
    # Short trial never gets duration_days=30
    if "kkam:106" in by_gid:
        assert by_gid["kkam:106"]["duration_days"] is None


def test_existing_sqlite_db_smooth_upgrade_and_sync(tmp_path):
    db_file = tmp_path / "legacy_upgrade.db"
    db_url = f"sqlite:///{db_file}"
    env = {**os.environ, "DATABASE_URL": db_url, "JWT_SECRET": "x" * 32}

    res = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        check=False,
        cwd=Path.cwd(),
        env=env,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr

    legacy_engine = create_engine(db_url)
    try:
        with legacy_engine.begin() as db:
            # Seed minimal legacy main-era rows referencing SPU 1 and existing source key
            db.execute(
                insert(categories).values(
                    key="subscription",
                    name="Old Cat",
                    price_basis="month",
                    spec_schema={},
                    enabled=1,
                )
            )
            db.execute(
                insert(spu).values(
                    id=1,
                    category_key="subscription",
                    name="Old Name",
                    spec={"duration_days": 30, "delivery": "any"},
                    risk_level="normal",
                    is_standard=1,
                    status="active",
                    created_at=TODAY,
                    updated_at=TODAY,
                )
            )
            sid = db.execute(
                insert(sources)
                .values(
                    key="porkbun",
                    type="open_data",
                    name="Porkbun",
                    base_url="https://api.porkbun.com",
                    health="healthy",
                    consecutive_failures=0,
                    license_note="old",
                    attribution="old",
                    schedule_tier="A",
                    enabled=1,
                )
                .returning(sources.c.id)
            ).scalar_one()
            db.execute(
                insert(quotes).values(
                    spu_id=1,
                    source_id=sid,
                    merchant_key="legacy:1",
                    merchant_name="legacy",
                    spec_fingerprint="fp-legacy",
                    delivery="direct",
                    price_cents=14000,
                    total_cents=14000,
                    stock_status="in_stock",
                    spec_match="exact",
                    risk_flags=[],
                    collected_at=TODAY,
                    verified_at=TODAY,
                    ttl_expires_at=TODAY + 3600,
                    updated_at=TODAY,
                )
            )
            # Run full catalog & source upsert sync on existing populated SQLite DB
            registry.sync(db)
            assert not db.exec_driver_sql("PRAGMA foreign_key_check").all()
            assert db.scalar(select(spu.c.name).where(spu.c.id == 1)) == "ChatGPT Plus"
            assert set(db.scalars(select(spu.c.id))) == {
                product["id"] for product in registry.PRODUCTS
            }
            new_sources = (
                db.execute(
                    select(sources.c.key).where(
                        sources.c.key.in_(
                            (
                                "gog",
                                "shadeform",
                                "vast_ai",
                                "dnsimple",
                                "namecom",
                                "vultr",
                                "linode",
                                "aws_lightsail",
                                "ovh_vps",
                            )
                        )
                    )
                )
                .scalars()
                .all()
            )
            assert len(new_sources) == 9
            assert (
                db.scalar(
                    select(quotes.c.total_cents).where(
                        quotes.c.merchant_key == "legacy:1"
                    )
                )
                == 14000
            )
    finally:
        legacy_engine.dispose()

    chk = subprocess.run(
        [sys.executable, "-m", "alembic", "check"],
        check=False,
        cwd=Path.cwd(),
        env=env,
        capture_output=True,
        text=True,
    )
    assert chk.returncode == 0, chk.stderr + chk.stdout


def test_default_urls_can_still_be_disabled_via_empty_override(monkeypatch):
    for key in (
        "steam",
        "cheapshark",
        "kkam",
        "gog",
        "shadeform",
        "vast_ai",
        "dnsimple",
        "namecom",
        "vultr",
        "linode",
        "aws_lightsail",
        "ovh_vps",
    ):
        assert Settings.model_fields[key + "_url"].default.startswith("https://")
        monkeypatch.setattr(settings, key + "_url", "")
        assert registry.endpoints()[key] == []
