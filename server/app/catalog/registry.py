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


def endpoints():
    base = settings.new_api_base.rstrip("/")
    return {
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


def sync(db):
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
            upsert(db, categories, ["key"], pending.pop(k))
            done.add(k)
    t = now()
    for product in PRODUCTS:
        fields = {
            k: product[k] for k in ("id", "category_key", "spec", "name", "risk_level")
        }
        row = db.execute(select(spu).where(spu.c.id == product["id"])).first()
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
        .where(spu.c.id.not_in([p["id"] for p in PRODUCTS]))
        .values(status="archived")
    )
    notes = {
        "aiprice": "AI价网 · https://aiprice.club/ · CC BY 4.0（筛选与价格换算）",
        "litellm": "BerriAI/LiteLLM · 只读价格数据文件",
        "models_dev": "models.dev · MIT",
        "new_api": "New API · 公开定价",
        "sub2api": "Sub2API · 公开定价",
    }
    for key, urls in endpoints().items():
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
            type=key if relay else "open_data",
            base_url="https://" + host,
            license_note=notes[key],
            attribution=f"{notes[key]} ({host})",
            schedule_tier="B" if relay else "A",
            enabled=enabled,
            health=(old.health if old and old.enabled else "degraded")
            if enabled
            else "disabled",
        )
        upsert(db, sources, ["key"], values)
    set_meta(db, "manual_version", LIBRARY["version"])
