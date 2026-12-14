import hashlib
import json
import unicodedata
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import delete, insert, select, update

from app.catalog.registry import PRODUCTS, upsert
from app.core.schema import (
    official_prices,
    price_history,
    quotes,
    raw_offers,
    relay_quotes,
    spu,
    spu_daily_stats,
)
from app.pricing import kernel

ZONE = ZoneInfo("Asia/Shanghai")


def norm(text):
    return "".join(unicodedata.normalize("NFKC", text).casefold().split())


def match(source, row):
    title = norm(row["title"])
    matches = []
    for product in PRODUCTS:
        for rule in product["bindings"]:
            if source != rule["source"]:
                continue
            if "product_key" in rule and rule["product_key"] == row.get("product_key"):
                return product
            if "raw_id" in rule and rule["raw_id"] == row.get("raw_id"):
                return product
            if (
                rule.get("title_keywords")
                and all(norm(w) in title for w in rule["title_keywords"])
                and not any(norm(w) in title for w in rule.get("exclude_keywords", []))
            ):
                matches.append(product)
    return matches[0] if len(matches) == 1 else None


def digest(row):
    return hashlib.sha256(
        json.dumps(row, sort_keys=True, default=str).encode()
    ).hexdigest()


def rankable(rows, t, risk="normal"):
    candidates = [
        kernel.Quote(
            q.total_cents,
            q.ttl_expires_at,
            q.stock_status,
            q.spec_match,
            frozenset(q.risk_flags),
            q.sponsored,
            q.self_operated,
            q.is_outlier,
            risk_level=risk,
        )
        for q in rows
    ]
    return kernel.filter_rankable(candidates, t)


def snapshot(db, sid, t):
    risk = db.scalar(select(spu.c.risk_level).where(spu.c.id == sid))
    valid = rankable(
        db.execute(
            select(quotes).where(quotes.c.spu_id == sid, quotes.c.verified_at <= t)
        ),
        t,
        risk,
    )
    if not valid:
        return
    prices = [v.total_cents for v in valid]
    day = datetime.fromtimestamp(t, ZONE).date().isoformat()
    stats = spu_daily_stats.c
    old = db.scalar(
        select(stats.lowest_cents).where(stats.spu_id == sid, stats.date == day)
    )
    upsert(
        db,
        spu_daily_stats,
        ["spu_id", "date"],
        dict(
            spu_id=sid,
            date=day,
            lowest_cents=min(prices + [old] if old is not None else prices),
            median_cents=kernel.middle(prices),
            channel_count=len(prices),
            avg_cents=kernel.rounded(Decimal(sum(prices)) / len(prices)),
        ),
    )


def normalize(db, source, row, t, unchanged=False):
    verified = min(t, row.get("source_timestamp") or t)
    product = match(source.key, row)
    title = norm(
        row["title"]
        + " "
        + str(row.get("delivery", ""))
        + " "
        + str(row.get("product_key", ""))
    )
    flags = set(row.get("risk_flags", []))
    credential = bool(
        row.get("credential")
        or "credential" in flags
        or any(
            s in title
            for s in (
                "成品号",
                "账号",
                "帐号",
                "共享",
                "account",
                "shared",
                "credential",
            )
        )
        or product
        and product["risk_level"] == "high"
    )
    if credential:
        flags.add("credential")
        if product and product["risk_level"] != "high":
            product = None
    raw = {
        k: v
        for k, v in row.items()
        if k
        in (
            "title",
            "price_cents",
            "product_key",
            "in_stock_offers",
            "shops",
            "stock_status",
            "delivery",
            "warranty_days",
            "fee_cents",
            "shipping_cents",
        )
    }
    truncated = len(json.dumps(raw).encode()) > 16384
    if not unchanged:
        db.execute(
            insert(raw_offers).values(
                source_id=source.id,
                raw_id=None if credential else row.get("raw_id"),
                raw_title="凭据类商品" if credential else row["title"][:256],
                raw_price_cents=row["price_cents"],
                raw_payload={} if truncated or credential else raw,
                truncated=truncated,
                payload_hash=digest(raw),
                fetched_at=t,
                normalize_status="matched"
                if product
                else ("rejected" if credential else "unmatched"),
                spu_id=product["id"] if product else None,
            )
        )
    if not product:
        return None
    sid = product["id"]
    warranty = row.get("warranty_days")
    if warranty is not None and warranty < 7:
        flags.add("short_warranty")
    if (
        any(
            s in title
            for s in (
                "拼车",
                "日抛",
                "车位",
                "试用",
                "功能受限",
                "短质保",
                "季卡",
                "年卡",
                "不含",
            )
        )
        or row.get("duration_days", 30) != 30
    ):
        flags.add("nonstandard")
    if row.get("is_bait"):
        flags.add("bait")
    spec = (
        "nonstandard"
        if flags.intersection({"shared", "nonstandard", "short_warranty", "credential"})
        else row.get("spec_match", "exact")
    )
    key = dict(
        spu_id=sid,
        source_id=source.id,
        merchant_key=row.get("merchant_key") or source.key,
        spec_fingerprint=digest([product["spec"], spec, row.get("delivery")]),
    )
    old = db.execute(select(quotes).filter_by(**key)).first()
    if unchanged and old:
        db.execute(
            update(quotes)
            .where(quotes.c.id == old.id)
            .values(
                verified_at=verified,
                ttl_expires_at=verified + kernel.TTL_SECONDS["open_data"],
            )
        )
        return sid
    price = row["price_cents"]
    fee = row.get("fee_cents") or 0
    shipping = row.get("shipping_cents") or 0
    total = kernel.total_cents(price, fee, shipping)
    baseline = old.baseline_cents if old else None
    outlier = bool(
        row.get("is_outlier")
        or baseline is not None
        and abs(total - baseline) * 2 > baseline
    )
    stock = row.get("stock_status", "unknown")
    if "in_stock_offers" in row:
        stock = "in_stock" if int(row["in_stock_offers"]) > 0 else "out_of_stock"
    url = row.get("source_url") or ""
    if credential or not url.startswith("https://"):
        url = None
    values = dict(
        **key,
        merchant_name=row.get("merchant_name") or source.name,
        delivery=row.get("delivery", "unknown"),
        warranty_days=warranty,
        price_cents=price,
        fee_cents=fee,
        shipping_cents=shipping,
        total_cents=total,
        baseline_cents=baseline if outlier else total,
        stock_status=stock,
        spec_match=spec,
        risk_flags=sorted(flags),
        sponsored=bool(row.get("sponsored")),
        self_operated=bool(row.get("self_operated")),
        source_url=url,
        collected_at=t,
        verified_at=verified,
        ttl_expires_at=verified + kernel.TTL_SECONDS["open_data"],
        is_outlier=outlier,
        updated_at=t,
        tax_note=row.get("tax_note"),
        coupon_note=row.get("coupon_note"),
        usdt_price=row.get("usdt_price"),
    )
    upsert(db, quotes, list(key), values)
    if (
        not outlier
        and not credential
        and spec == "exact"
        and not (values["sponsored"] or values["self_operated"] or "bait" in flags)
        and (
            not old
            or old.is_outlier
            or (old.total_cents, old.stock_status) != (total, stock)
        )
    ):
        db.execute(
            insert(price_history).values(
                spu_id=sid,
                source_id=source.id,
                merchant_key=key["merchant_key"],
                total_cents=total,
                stock_status=stock,
                recorded_at=verified,
            )
        )
    return sid


def ingest(db, source, records, t, unchanged=False):
    touched = {}
    matched = 0
    if unchanged and source.key in ("litellm", "models_dev"):
        db.execute(
            update(official_prices)
            .where(official_prices.c.source_id == source.id)
            .values(checked_at=t)
        )
    for kind, table in [("official", official_prices), ("relay", relay_quotes)]:
        if unchanged and kind == "official":
            continue
        if any(k == kind for k, _ in records):
            db.execute(delete(table).where(table.c.source_id == source.id))
    for kind, row in records:
        if kind == "quote":
            sid = normalize(db, source, row, t, unchanged)
            if not sid:
                continue
            touched[sid] = min(t, row.get("source_timestamp") or t)
        elif kind == "official" and not unchanged:
            db.execute(
                insert(official_prices).values(
                    **{k: v for k, v in row.items() if k != "checked_at"},
                    source_id=source.id,
                    price_cny_cents=row["price_minor"]
                    if row["currency"] == "CNY"
                    else None,
                    checked_at=min(t, row.get("checked_at") or t),
                    is_estimated=False,
                )
            )
        elif kind == "relay":
            db.execute(
                insert(relay_quotes).values(
                    **row,
                    source_id=source.id,
                    site_name=source.name,
                    collected_at=t,
                    ttl_expires_at=t + kernel.TTL_SECONDS["relay"],
                )
            )
        matched += 1
    for sid, at in touched.items():
        snapshot(db, sid, at)
    return matched
