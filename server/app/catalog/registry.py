import json
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert

from app.core.config import settings
from app.core.schema import app_meta, categories, sources, spu
from app.core.security import now

DATA = Path(__file__).resolve().parents[2] / "data"
CATEGORIES = yaml.safe_load((DATA / "categories.yaml").read_text())
PRODUCTS = yaml.safe_load((DATA / "spu_mapping.yaml").read_text())["spus"]
LIBRARY = json.loads((DATA / "student_perks.json").read_text())


def library(t):
    return {
        **LIBRARY,
        "perks": [
            {
                **p,
                "stale": p["status"] == "unverified"
                or t > p["checked_at"] + 86400 * p["maintain_cycle_days"],
            }
            for p in LIBRARY["perks"]
        ],
    }


DIY_OPTIONAL_HOSTS = {
    "qy91": "qy.91qy.cn",
    "xmfaka": "vip.xmfaka.vip",
    "yichuang": "shop.yichuangquanyi.com",
    "qcqcq": "qc.qcqcq.com",
}

DIY_HOSTS = {
    **DIY_OPTIONAL_HOSTS,
    "cccsup": "vip.cccsup.com",
    "dayu": "vip.dayu22.cn",
    "wyhao68": "vip.wyhao68.cn",
    "yike": "shop.yikequanyi.com",
}

DIY_PATH = "/front/goods/goods_list"

# One source per shop so leases, daily limits and failures stay independent.
GUEST_HOSTS = {
    "kbb_xmang": "xmang.cc",
    "kkam": "vip.kkam.cn",
    **DIY_HOSTS,
}
VALIDATORS = {"otter_github", "tokenprice"}
# Aggregated reference floors: visible for inspection, never rankable.
REFERENCE = {"otter", "aiapiprice", "real_api_pricing"}
# Relay prices expire in three hours. Keep the worker and source table in sync.
TIER_B_SOURCES = frozenset({"new_api", "sub2api", "sinan"})
OPEN = {
    "frankfurter",
    "openrouter",
    "litellm",
    "models_dev",
    "sinan",
    "mofcloud",
    "united_compute",
    "genai_prices",
    "steam",
    "cheapshark",
}


def endpoints():
    base = settings.new_api_base.rstrip("/")
    urls = {
        **{
            key: [url] if (url := getattr(settings, key + "_url")) else []
            for key in (
                "frankfurter",
                "openrouter",
                "sinan",
                "mofcloud",
                "united_compute",
                "genai_prices",
                "real_api_pricing",
                "steam",
                "cheapshark",
                "otter",
                "otter_github",
                "tokenprice",
                *GUEST_HOSTS,
            )
        },
        "aiapiprice": [
            x
            for x in (settings.aiapiprice_url, settings.aiapiprice_subscriptions_url)
            if x
        ],
        "aiprice": [
            x for x in (settings.aiprice_lowest_url, settings.aiprice_official_url) if x
        ],
        "litellm": [
            "https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json"
        ],
        "models_dev": ["https://models.dev/api.json"],
        "new_api": [base + "/api/status", base + "/api/pricing"] if base else [],
        "sub2api": [settings.sub2api_pricing_url]
        if settings.sub2api_pricing_url
        else [],
    }
    return urls


def upsert(db, table, keys, values):
    stmt = insert(table).values(**values)
    db.execute(
        stmt.on_conflict_do_update(
            index_elements=keys, set_={k: v for k, v in values.items() if k not in keys}
        )
    )


def meta(db, key, default=None):
    return db.scalar(select(app_meta.c.value).where(app_meta.c.key == key)) or default


def set_meta(db, key, value):
    upsert(db, app_meta, ["key"], dict(key=key, value=str(value)))


def sync_catalog(db):
    existing_categories = {r.key: r for r in db.execute(select(categories))}
    pending = {row["key"]: row for row in CATEGORIES}
    done = set()
    while pending:
        level = [
            k
            for k, v in pending.items()
            if v["parent_key"] is None or v["parent_key"] in done
        ]
        if not level:
            raise ValueError("Invalid category hierarchy")
        for k in level:
            values = pending.pop(k)
            old = existing_categories.get(k)
            if old is None or any(
                getattr(old, field) != value for field, value in values.items()
            ):
                upsert(db, categories, ["key"], values)
            done.add(k)
    existing_products = {r.id: r for r in db.execute(select(spu))}
    t = now()
    for product in PRODUCTS:
        fields = {
            k: product[k] for k in ("id", "category_key", "spec", "name", "risk_level")
        }
        row = existing_products.get(product["id"])
        if (
            row
            and all(getattr(row, k) == v for k, v in fields.items())
            and row.status == "active"
        ):
            continue
        upsert(
            db,
            spu,
            ["id"],
            dict(
                **fields,
                is_standard=1,
                status="active",
                created_at=row.created_at if row else t,
                updated_at=t,
            ),
        )
    db.execute(
        update(spu)
        .where(spu.c.id.not_in([p["id"] for p in PRODUCTS]), spu.c.status != "archived")
        .values(status="archived")
    )
    if meta(db, "manual_version") != str(LIBRARY["version"]):
        set_meta(db, "manual_version", LIBRARY["version"])


def sync(db, source_key=None):
    if source_key is None:
        sync_catalog(db)
    notes = {
        "aiprice": "AI价网 · https://aiprice.club/ · CC BY 4.0（筛选与价格换算）",
        "litellm": "BerriAI/LiteLLM · 只读价格数据文件",
        "models_dev": "models.dev · MIT",
        "new_api": "New API · 公开定价",
        "sub2api": "Sub2API · 公开定价",
        "frankfurter": "Frankfurter · USD/CNY 公开参考汇率",
        "openrouter": "OpenRouter · 模型公开输入价",
        "sinan": "Sinan Compute · 中转模型参考价（fx/floor/rows）",
        "mofcloud": "MofCloud · 单卡小时价",
        "united_compute": "United Compute · https://unitedcompute.ai/gpu-price-tracker · CC BY 4.0 · 单卡小时价",
        "genai_prices": "pydantic/genai-prices · MIT · 官方模型输入价",
        "aiapiprice": "别买贵 aiapiprice.com · llms.txt 订阅参考底价",
        "real_api_pricing": (
            "Fei-Craft/real-api-pricing · MIT，含 CC BY 4.0 上游"
            "（mahonzhan@gmail.com）· 订阅真实单价参考"
        ),
        "steam": "Steam · 商店地区价",
        "cheapshark": "CheapShark · Steam 美元商店价",
        "otter": "水獭 shuita.xyz · llms.txt 订阅参考底价（署名引用）",
        "otter_github": "水獭 GitHub 同步 · 仅校验",
        "tokenprice": "TokenPrice · 仅校验",
        **{key: f"{host} · 会员游客展示价" for key, host in GUEST_HOSTS.items()},
    }
    registered = endpoints()
    # Retain source IDs for historical quote/run foreign keys.
    retired = update(sources).where(
        sources.c.key.not_in(registered),
        (sources.c.enabled != 0) | (sources.c.health != "disabled"),
    )
    if source_key is not None:
        retired = retired.where(sources.c.key == source_key)
    db.execute(retired.values(enabled=0, health="disabled"))

    for key, urls in registered.items():
        if source_key is not None and key != source_key:
            continue
        for url in urls:
            u = urlsplit(url)
            if (
                u.scheme != "https"
                or not u.hostname
                or u.username
                or u.password
                or u.query
                or u.fragment
            ):
                raise ValueError("Expected public HTTPS URL without credentials")
            if key in DIY_HOSTS and url != "https://" + DIY_HOSTS[key] + DIY_PATH:
                raise ValueError("Unexpected DIY guest search URL")
            if key in GUEST_HOSTS and u.hostname != GUEST_HOSTS[key]:
                raise ValueError("Unexpected shop host")
            if (
                u.hostname.rstrip(".") in GUEST_HOSTS.values()
                and key not in GUEST_HOSTS
            ):
                raise ValueError("Shop endpoints require a rate-limited guest adapter")
            if key == "aiprice" and u.hostname not in (
                "aiprice.club",
                "www.aiprice.club",
                "raw.githubusercontent.com",
            ):
                raise ValueError("Invalid AI price host")
        host = (
            urlsplit(urls[0]).netloc
            if urls
            else (
                "aiprice.club"
                if key == "aiprice"
                else key.replace("_", "-") + ".invalid"
            )
        )
        enabled = bool(urls) and settings.collector_enabled
        old = db.execute(select(sources).where(sources.c.key == key)).first()
        relay = key in ("new_api", "sub2api")
        values = dict(
            key=key,
            name=notes[key].split(" ·")[0],
            type=key if relay else "kawang" if key in GUEST_HOSTS else "open_data",
            trust_tier="T1"
            if key in OPEN
            else "T4"
            if key in VALIDATORS | REFERENCE
            else "T2",
            price_type="guest_display"
            if key in GUEST_HOSTS
            else "reference"
            if key in VALIDATORS | REFERENCE
            else "official",
            base_url="https://" + host,
            license_note=notes[key],
            attribution=f"{notes[key]} ({host})",
            schedule_tier="B" if key in TIER_B_SOURCES else "A",
            enabled=enabled,
            health=(old.health if old and old.enabled else "degraded")
            if enabled
            else "disabled",
        )
        # Catalog refresh is not authorization to promote a quarantined feed.
        if old and old.trust_tier in ("T3", "T4", "T5"):
            values["trust_tier"] = max(old.trust_tier, values["trust_tier"])
        if old and old.price_type == "reference":
            values["price_type"] = "reference"
        if old is None or any(
            getattr(old, field) != value for field, value in values.items()
        ):
            upsert(db, sources, ["key"], values)
