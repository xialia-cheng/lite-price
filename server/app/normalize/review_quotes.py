"""Apply accepted classifications to real, recent guest listings under a write lock."""

from collections import defaultdict
from decimal import Decimal
from statistics import median

from sqlalchemy import insert, select, update

from app.catalog.registry import PRODUCTS
from app.core.schema import (
    official_prices,
    price_history,
    quotes,
    raw_offers,
    sources,
    spu,
)
from app.normalize import ai_review
from app.normalize.card_terms import card_credential, card_delivery, card_duration
from app.normalize.guest_evidence import REVIEW_FLAG, eligible, same_edition
from app.normalize.pipeline import digest, match, product_keys, rankable, snapshot
from app.normalize.policy import anchors, market_rows
from app.normalize.risk_tiers import annotate, restricted_terms
from app.normalize.variant_guard import check_variant
from app.pricing import kernel


def _benchmarks(db, products, t):
    """One snapshot for the whole batch; no order-dependent benchmarks."""
    official = defaultdict(list)
    peers = defaultdict(list)
    keys = {key: p["id"] for p in products for key in product_keys(p)}
    p = official_prices.c
    for cents, key in db.execute(
        anchors(t)
        .add_columns(p.product_key)
        .where(
            sources.c.trust_tier == "T1",
            p.product_key.in_(keys),
            p.channel.in_(("official", "app_store")),
            p.price_cny_cents > 0,
        )
    ):
        official[keys[key]].append(cents)
    for q in db.execute(
        market_rows(quotes).where(
            quotes.c.spu_id.in_(set(keys.values())),
            quotes.c.verified_at <= t,
            quotes.c.ttl_expires_at > t,
            quotes.c.total_cents > 0,
        )
    ):
        if not rankable([q], t):
            continue
        if q.trust_tier == "T1" and q.price_type == "official":
            official[q.spu_id].append(q.total_cents)
        peers[q.spu_id].append(q)
    return official, peers


def _acceptable(price, total, official, peers):
    # No floating point rounding at either inclusive boundary, even with
    # two prices whose exact median is a half-cent.
    reference = (
        min(official)
        if official
        else (median(Decimal(q.total_cents) for q in peers) if peers else None)
    )
    if reference is None:
        return price >= 100
    return all(
        2 * reference <= 5 * amount <= 8 * reference for amount in (price, total)
    )


def check_suggestions(db, accepted, t):
    """A cached decision is title-level; check each listing's own terms under lock."""
    rejected = set()
    checked = {}
    if not accepted:
        return rejected, checked

    keys = {d.suggested_spu_key for d in accepted.values()}
    catalog = {p["key"]: p for p in PRODUCTS if p["key"] in keys}
    official, peers = _benchmarks(db, catalog.values(), t)
    r = raw_offers.c
    rows = (
        select(
            r.id,
            r.source_id,
            r.raw_title,
            r.raw_price_cents,
            r.raw_payload,
            sources.c.type,
        )
        .join(sources)
        .where(
            r.id.in_(accepted),
            r.normalize_status == "unmatched",
            r.spu_id.is_(None),
            sources.c.enabled == 1,
        )
    )
    for raw in db.execute(rows):
        decision = accepted[raw.id]
        product = catalog.get(decision.suggested_spu_key)
        payload = raw.raw_payload if isinstance(raw.raw_payload, dict) else {}
        currency = payload.get("currency", "CNY")
        # Never apply a stale decision to a replaced row or compare other
        # currencies against CNY anchors. Foreign rows stay unpromotable.
        if (
            not product
            or not isinstance(currency, str)
            or decision.content_hash
            != ai_review.content_hash(raw.raw_title, raw.type, currency.upper())
        ):
            continue
        row = {
            "raw_title": raw.raw_title,
            "duration_days": payload.get("duration_days"),
        }
        if check_variant(row, product) == "different" or card_credential(
            ai_review.normalize_title(raw.raw_title)
        ):
            rejected.add(raw.id)
            continue
        if currency != "CNY":
            continue

        price = raw.raw_price_cents
        fee = payload.get("fee_cents", 0)
        shipping = payload.get("shipping_cents", 0)
        if any(type(c) is not int or c < 0 for c in (price, fee, shipping)):
            rejected.add(raw.id)
            continue
        total = kernel.total_cents(price, fee, shipping)
        sid = product["id"]
        # Multiple SKUs at one storefront are not independent peers.
        others = [q for q in peers[sid] if q.source_id != raw.source_id]
        if total >= 2**63 or not _acceptable(price, total, official[sid], others):
            rejected.add(raw.id)
            continue
        checked[raw.id] = (total, official[sid], others)
    return rejected, checked


def _candidates(db, accepted, t):
    """Check current source, currency, inventory, terms and identity after inference."""
    feeds = {s.id: s for s in db.execute(select(sources).where(sources.c.enabled == 1))}
    catalog = {p["key"]: p for p in PRODUCTS if p["risk_level"] == "normal"}
    r = raw_offers.c
    latest = {}
    for raw in db.execute(
        select(raw_offers)
        .where(
            r.id.in_(accepted),
            r.normalize_status == "unmatched",
            r.spu_id.is_(None),
            r.truncated == 0,
            r.fetched_at > t - kernel.TTL_SECONDS["open_data"],
            r.fetched_at <= t,
        )
        .order_by(r.id)
    ):
        source = feeds.get(raw.source_id)
        decision = accepted[raw.id]
        product = catalog.get(decision.suggested_spu_key)
        if (
            not source
            or not product
            or source.health == "down"
            or (source.last_ok_at or 0) > raw.fetched_at
            or decision.category != product["category_key"]
            or decision.content_hash
            != ai_review.content_hash(raw.raw_title, source.type, "CNY")
            or not isinstance(raw.raw_payload, dict)
            or card_credential(ai_review.normalize_title(raw.raw_title))
            or restricted_terms(
                ai_review.normalize_title(raw.raw_title), product["key"]
            )
        ):
            continue
        row = dict(raw.raw_payload, raw_id=raw.raw_id)
        verified = row.get("verified_at")
        if (
            type(verified) is not int
            or not t - kernel.TTL_SECONDS["open_data"] < verified <= raw.fetched_at
            or row.get("title") != raw.raw_title
            or row.get("price_cents") != raw.raw_price_cents
            or not eligible(source, row)
        ):
            continue
        # Only enrich a copy after the original listing cleared guest evidence.
        if row.get("duration_days") is None:
            row["duration_days"] = card_duration(
                ai_review.normalize_title(raw.raw_title)
            )
        if not same_edition(row, product) or match(source.key, row) is not None:
            continue
        latest[(source.id, raw.raw_id)] = (raw, row, source, product)
    if not latest:
        return
    # A new snapshot may have changed this listing to out-of-stock, explicit,
    # or a different edition while the classifier was in flight.
    newer = select(r.source_id, r.raw_id, r.id).where(
        r.id > min(entry[0].id for entry in latest.values()),
        r.source_id.in_({k[0] for k in latest}),
        r.raw_id.in_({k[1] for k in latest}),
    )
    for source_id, raw_id, rid in db.execute(newer):
        key = (source_id, raw_id)
        if key in latest and rid > latest[key][0].id:
            del latest[key]
    yield from latest.values()


def promote(db, accepted, t, *, checked=None):
    if checked is None:
        _, checked = check_suggestions(db, accepted, t)
    if not checked:
        return []
    candidates = list(_candidates(db, {i: accepted[i] for i in checked}, t))
    if not candidates:
        return []
    products = {product["id"]: product for _, _, _, product in candidates}
    active = {
        p.id
        for p in db.execute(
            select(spu).where(
                spu.c.id.in_(products),
                spu.c.status == "active",
                spu.c.is_standard == 1,
                spu.c.risk_level == "normal",
            )
        )
        if p.spec == products[p.id]["spec"]
        and p.category_key == products[p.id]["category_key"]
    }
    existing = defaultdict(list)
    for q in db.execute(
        select(quotes).where(
            quotes.c.source_id.in_({src.id for _, _, src, _ in candidates}),
            quotes.c.merchant_key.in_(
                {row["merchant_key"] for _, row, _, _ in candidates}
            ),
        )
    ):
        existing[(q.source_id, q.merchant_key)].append(q)
    approved = []
    for raw, row, source, product in candidates:
        sid = product["id"]
        if sid not in active:
            continue
        merchant = row["merchant_key"]
        delivery = row.get("delivery")
        if delivery in (None, "unknown"):
            explicit = card_delivery(ai_review.normalize_title(raw.raw_title))
            if explicit == "credential":
                continue
            delivery = explicit or "unknown"
        spec = digest(
            [product["spec"], "exact", None if delivery == "unknown" else delivery]
        )
        total, official, others = checked[raw.id]
        previous = existing[(source.id, merchant)]
        if any(
            q.trust_tier != "T2"
            or q.price_type != "guest_display"
            or REVIEW_FLAG not in q.risk_flags
            or q.verified_at >= row["verified_at"]
            for q in previous
        ):
            continue
        old = next(
            (q for q in previous if q.spu_id == sid and q.spec_fingerprint == spec),
            None,
        )
        if old is None and delivery in ("direct", "cdk"):
            # Missing delivery historically hashes as None. Reuse that same
            # AI observation (and its baseline) before applying the jump guard.
            unknown = digest([product["spec"], "exact", None])
            old = next(
                (
                    q
                    for q in previous
                    if q.spu_id == sid
                    and q.spec_fingerprint == unknown
                    and REVIEW_FLAG in q.risk_flags
                ),
                None,
            )
        if (
            old
            and old.baseline_cents
            and abs(total - old.baseline_cents) * 2 > old.baseline_cents
        ):
            continue
        # Preserve the kernel's independent anti-bait quarantine inside the
        # wider acceptance band: visible in detail, never in a ranked minimum.
        flags = kernel.price_flags(
            total,
            min(official, default=None),
            [q.total_cents for q in others if q.spec_fingerprint == spec],
        )
        values = {
            "spu_id": sid,
            "source_id": source.id,
            "merchant_key": merchant,
            "merchant_name": source.name,
            "trust_tier": "T2",
            "price_type": "guest_display",
            "source_url": row["source_url"],
            "spec_fingerprint": spec,
            "spec_match": "exact",
            "stock_status": "in_stock",
            "delivery": delivery,
            "warranty_days": row.get("warranty_days"),
            "risk_flags": [REVIEW_FLAG, *sorted(flags)],
            "is_outlier": bool(flags),
            "price_cents": raw.raw_price_cents,
            "fee_cents": row.get("fee_cents", 0),
            "shipping_cents": row.get("shipping_cents", 0),
            "total_cents": total,
            "baseline_cents": total
            if not flags
            else (old.baseline_cents if old else None),
            "collected_at": raw.fetched_at,
            "verified_at": row["verified_at"],
            "updated_at": t,
            "ttl_expires_at": row["verified_at"] + kernel.TTL_SECONDS["open_data"],
        }
        annotate(
            values,
            raw.raw_title,
            currency="CNY",
            redacted=bool(row.get("redaction_applied")),
            product_key=product["key"],
            reviewed=True,
        )
        if old:
            db.execute(update(quotes).where(quotes.c.id == old.id).values(**values))
        else:
            db.execute(insert(quotes).values(**values))
        if not flags and (not old or old.is_outlier or old.total_cents != total):
            db.execute(
                insert(price_history).values(
                    spu_id=sid,
                    source_id=source.id,
                    merchant_key=merchant,
                    total_cents=total,
                    stock_status="in_stock",
                    recorded_at=row["verified_at"],
                )
            )
        db.execute(
            update(raw_offers)
            .where(raw_offers.c.id == raw.id)
            .values(
                normalize_status="matched",
                spu_id=sid,
            )
        )
        approved.append({"raw_id": raw.id, "spu_id": sid})
    for sid in {item["spu_id"] for item in approved}:
        snapshot(db, sid, t)
    return approved
