import hashlib
import json
import unicodedata
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, insert, or_, select, update

from app.catalog import registry
from app.catalog.registry import PRODUCTS, upsert
from app.core.config import settings
from app.core.schema import (
    official_prices,
    price_history,
    quotes,
    raw_offers,
    relay_quotes,
    sources,
    spu,
    spu_daily_stats,
)
from app.core.security import digest as private_digest
from app.normalize import tier_history
from app.normalize.card_terms import (
    IMPLICIT_MONTH,
    MONTH_PLAN_TITLES,
    bare_copilot,
    card_credential,
    card_duration,
    card_title_core,
    exact_card_key,
    explicit_month_plan,
)
from app.normalize.guest_evidence import REVIEW_FLAG, eligible
from app.normalize.offer_links import purchase_link
from app.normalize.policy import anchors, collection_source, market_rows
from app.normalize.privacy import clean_offer, strip_controls
from app.normalize.risk_tiers import (
    annotate,
    classify,
    mark_anomaly,
    restricted_terms,
    tier1_deviation,
)
from app.normalize.title_risk import has_credential_title, short_or_trial
from app.normalize.variant_guard import check_variant
from app.pricing import fx, kernel

ZONE = ZoneInfo("Asia/Shanghai")
_PRICE_TYPES = ("official", "guest_display", "reference")


def norm(text):
    return "".join(unicodedata.normalize("NFKC", text).casefold().split())


def match(source, row):
    # Same canonical product keys, not duplicate per-host YAML bindings.
    if source in registry.HTML_CARD_HOSTS or source in registry.DOMESTIC_POST_HOSTS:
        source = "kkam"
    elif source in registry.DOMESTIC_GUEST_HOSTS:
        # Use only canonical DIY product IDs. Preserve the merchant identity
        # on the raw row, quote, attribution and daily lock.
        source = "cccsup"
    elif source in registry.ACG_FAKA_HOSTS:
        source = "acg_faka"
    elif (
        source in registry.DUJIAO_NEXT_HOSTS
        or source in registry.PUBLIC_PRODUCTS_HOSTS
        or source in registry.IKUNLOVE_HOSTS
        or source in registry.SHOP16688_SHOPS
    ):
        source = "dujiao_next"
    title = norm(row["title"])
    core = card_title_core(title) if source == "aiprice" else title
    # The aggregate feed may have a tiered URL slug under a bare brand.
    if source == "aiprice" and bare_copilot(title):
        return None
    if source == "aiprice" and core in {
        "chatgpt",
        "claude",
        "cursor",
        "gemini",
        "googleai",
        "gpt",
        "grok",
        "notion",
        "perplexity",
    }:
        return None
    matches = []
    for product in PRODUCTS:
        for rule in product["bindings"]:
            if source != rule["source"]:
                continue
            month_titles = rule.get("monthly_plan_titles")
            implicit = rule.get("implicit_month")
            if "product_key" in rule and rule["product_key"] == row.get("product_key"):
                if month_titles:
                    names = {norm(name) for name in month_titles}
                    # A tiered slug cannot override a contradictory plan title.
                    if core not in names and explicit_month_plan(title) not in names:
                        return None
                    if row.get("duration_days") not in (None, 30, "30"):
                        return None
                text = core if month_titles else title
                if any(norm(w) in text for w in rule.get("exclude_keywords", ())):
                    return None
                return product
            if "raw_id" in rule and rule["raw_id"] == row.get("raw_id"):
                return product
            if not rule.get("title_keywords"):
                continue
            # The two fallback rules must be disjoint: one complete bare plan
            # name, or one complete plan name with a single monthly term.
            if implicit:
                wanted = core == norm("".join(rule["title_keywords"]))
            elif month_titles:
                wanted = explicit_month_plan(title) in {norm(n) for n in month_titles}
            else:
                wanted = all(norm(w) in title for w in rule["title_keywords"])
            if (implicit or month_titles) and row.get("duration_days") not in (
                None,
                30,
                "30",
            ):
                continue
            text = core if implicit or month_titles else title
            if wanted and not any(
                norm(w) in text for w in rule.get("exclude_keywords", ())
            ):
                matches.append(product)
    return matches[0] if len(matches) == 1 else None


def digest(row):
    return hashlib.sha256(
        json.dumps(row, sort_keys=True, default=str).encode()
    ).hexdigest()


def rankable(rows, t, risk="normal", *, tier1_only=False):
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
            trust_tier=q.trust_tier,
            price_type=q.price_type,
            tier=getattr(q, "tier", None),
        )
        for q in rows
        if not tier1_only or q.risk_level == "green"
    ]
    return kernel.filter_rankable(candidates, t, tier1_only=tier1_only)


def _record_green_day(db, sid, day, rows, t, risk, revoked):
    green = rankable(
        (q for q in rows if purchase_link(q, risk)), t, risk, tier1_only=True
    )
    tier_history.record(db, sid, day, [q.total_cents for q in green], revoked)


def snapshot(db, sid, t, revoked=()):
    risk = db.scalar(select(spu.c.risk_level).where(spu.c.id == sid))
    rows = db.execute(
        market_rows(quotes).where(quotes.c.spu_id == sid, quotes.c.verified_at <= t)
    )
    day = datetime.fromtimestamp(t, ZONE).date().isoformat()
    if settings.enable_tier1_whitelist:
        rows = list(rows)
        _record_green_day(db, sid, day, rows, t, risk, revoked)
    # The old statistics remain separate and valid if the rollout is disabled.
    prices = [v.total_cents for v in rankable(rows, t, risk)]
    stats = spu_daily_stats.c
    old = db.scalar(
        select(stats.lowest_cents).where(stats.spu_id == sid, stats.date == day)
    )
    # A late anchor can invalidate an earlier offer in this same snapshot day.
    # Do not carry its low forward, or erase prior days on an ordinary expiry.
    if old in revoked:
        old = None
    if not prices:
        if revoked and old is None:
            db.execute(
                delete(spu_daily_stats).where(stats.spu_id == sid, stats.date == day)
            )
        return
    upsert(
        db,
        spu_daily_stats,
        ["spu_id", "date"],
        {
            "spu_id": sid,
            "date": day,
            "lowest_cents": min(prices + [old] if old is not None else prices),
            "median_cents": kernel.middle(prices),
            "channel_count": len(prices),
            "avg_cents": kernel.rounded(Decimal(sum(prices)) / len(prices)),
        },
    )


def _stage(db, source, row, t, unchanged, pending, counts=None, *, round_ttls=None):
    # Technical redaction is not a business tag. Check negatives against the
    # in-memory input so a secret or contact prefix cannot hide a risk suffix;
    # only the clean copy can supply public identity or enter storage.
    rule_title = strip_controls(row["title"])
    row = clean_offer(row)
    price_type = row.get("price_type") or source.price_type
    if price_type not in _PRICE_TYPES:
        raise ValueError("Invalid quote price type")
    # A row may narrow the source's trust, never promote it.
    price_type = max(source.price_type, price_type, key=_PRICE_TYPES.index)
    verified = min(t, row.get("source_timestamp") or t)
    product = match(source.key, row)
    title_fields = (
        norm(rule_title),
        norm(str(row.get("delivery", ""))),
        norm(str(row.get("product_key", ""))),
    )
    title = "".join(title_fields)
    flags = set(row.get("risk_flags", []))
    if "短卡" in title or "低价区" in title:
        flags.add("nonstandard")
    flags.discard(REVIEW_FLAG)  # provenance marker reserved to the worker
    terms = title + norm(str(row.get("coupon_note", "")))
    if "自付" in terms:
        flags.update(("bait", "self_pay"))
    if any(
        word in terms
        for word in (
            "首月",
            "限新",
            "新客专享",
            "新用户专享",
            "一号一次",
            "限购一次",
            "限充一次",
            "新号专享",
        )
    ):
        flags.update(("bait", "first_month"))
    credential = bool(
        row.get("credential")
        or "credential" in flags
        or "首登" in title_fields[0]
        or (
            card_credential(title_fields[0])
            if source.type == "kawang"
            else has_credential_title(title_fields[0])
        )
        or any(
            has_credential_title(field, allow_topup=False) for field in title_fields[1:]
        )
        or product
        and product["risk_level"] == "high"
    )
    if credential:
        flags.add("credential")
        if product and product["risk_level"] != "high":
            product = None
    # Keep credentials on the existing redaction path. An explicit binding
    # contradicted by its own title is terminal, not an AI review candidate.
    variant_rejected = (
        product is not None
        and not credential
        and check_variant({"title": rule_title}, product) == "different"
    )
    if product and not variant_rejected:
        status = "matched"
    else:
        status = "rejected" if credential or variant_rejected else "unmatched"
    raw = {
        k: v
        for k, v in row.items()
        if k
        in (
            "title",
            "price_cents",
            "product_key",
            "in_stock_offers",
            "raw_amount_minor",
            "stock_status",
            "delivery",
            "warranty_days",
            "fee_cents",
            "shipping_cents",
        )
        and type(v) in (str, int, bool, type(None))
    }
    currency = row.get("raw_currency", row.get("currency", "CNY"))
    if currency not in ("CNY", "USD", "KRW"):
        currency = None
    raw.update(
        raw_currency=currency,
        redaction_applied=row["redaction_applied"],
        trust_tier=source.trust_tier,
        price_type=price_type,
    )
    if credential and (sku := row.get("raw_id") or row.get("merchant_key")):
        # A keyed, source-scoped SKU clue is useful for future reconciliation;
        # it is neither an external listing ID nor reusable across sources.
        raw["sku_fingerprint"] = private_digest(f"risk-sku:{source.id}", sku)
    if status == "matched":
        # Match a processed, unknown-delivery quote to its own evidence without
        # disclosing seller IDs, joining on title alone or mixing storefronts.
        raw["quote_identity"] = digest(
            [source.id, row.get("merchant_key") or source.key]
        )
    else:
        color, notes = classify(
            rule_title,
            dict(
                row,
                risk_flags=flags,
                trust_tier=source.trust_tier,
                price_type=price_type,
                raw_currency=currency,
            ),
        )
        raw.update(rule_risk_level=color, risk_notices=notes)
    # Keep the minimum public evidence locally. Pre-upgrade rows lack that
    # evidence and cannot be promoted from a title and a number alone.
    candidate = (
        status == "unmatched"
        and not flags
        and not row["redaction_applied"]
        and eligible(source, row)
    )
    if candidate:
        raw.update(
            source_url=row["source_url"],
            merchant_key=row["merchant_key"],
            duration_days=row.get("duration_days") or 30,
            currency="CNY",
            verified_at=verified,
        )
    if "currency" in row:
        raw["currency"] = (
            row["currency"] if row["currency"] in ("CNY", "USD", "KRW") else "XXX"
        )
    truncated = len(json.dumps(raw).encode()) > 16384
    # A fresh observation may be required to link a legacy quote after 0007.
    # Do not extend its TTL from the inference clock.
    if (
        not unchanged
        or variant_rejected
        or (
            settings.review_configured()
            and (
                candidate
                or (
                    settings.ai_shadow_enabled
                    and status == "matched"
                    and row.get("delivery") in (None, "unknown")
                )
            )
        )
    ):
        db.execute(
            insert(raw_offers).values(
                source_id=source.id,
                raw_id=None if credential else row.get("raw_id"),
                raw_title=row["title"][:256],
                raw_price_cents=row["price_cents"],
                raw_payload={} if truncated else raw,
                truncated=truncated,
                payload_hash=digest(raw),
                fetched_at=t,
                normalize_status=status,
                spu_id=product["id"] if status == "matched" else None,
            )
        )
    if variant_rejected:
        if counts is not None:
            counts.setdefault("variant_rejected", 0)
            counts["variant_rejected"] += 1
        return None
    if not product:
        if counts is not None:
            counts["credential" if credential else "unmatched"] += 1
        return None
    sid = product["id"]
    warranty = row.get("warranty_days")
    if "无售后" in title_fields[0] or warranty is not None and warranty < 7:
        flags.add("short_warranty")
    duration = product["spec"].get("duration_days")
    reported = row.get("duration_days", duration)
    if (
        source.key == "aiprice"
        and reported in (None, "30")
        and (
            (product["key"], card_title_core(title_fields[0])) in IMPLICIT_MONTH
            or (product["key"], card_title_core(title_fields[0])) in MONTH_PLAN_TITLES
            or (product["key"], explicit_month_plan(title_fields[0]))
            in MONTH_PLAN_TITLES
        )
    ):
        reported = 30
    if (
        short_or_trial(title_fields[0])
        # No half-year plan is registered; an upstream default of 30 days
        # must not make a conflicting, explicitly bound listing comparable.
        or (source.type == "kawang" and "半年" in title_fields[0])
        or (
            product["spec"].get("period")
            and exact_card_key(title_fields[0]) != product["key"]
        )
        or (
            duration is not None
            and card_duration(title_fields[0]) not in (None, duration)
        )
        or (("季卡" in title or "年卡" in title) and duration not in (90, 365))
        or any(
            s in title
            for s in (
                "拼车",
                "日抛",
                "车位",
                "试用",
                "功能受限",
                "短质保",
                "不含",
            )
        )
        or (duration is not None and reported != duration)
    ):
        flags.add("nonstandard")
    if row.get("is_bait"):
        flags.add("bait")
    spec = (
        "nonstandard"
        if flags.intersection({"shared", "nonstandard", "short_warranty", "credential"})
        else row.get("spec_match", "exact")
    )
    # An eligibility restriction is a commercial condition, not a new SKU.
    # Use the legacy exclusion flag without changing its fingerprint, so a
    # repeated observation replaces the exact row and preserves its baseline.
    if price_type == "guest_display" and restricted_terms(
        title_fields[0], product["key"]
    ):
        flags.add("nonstandard")
    delivery = row.get("delivery") or "unknown"
    # Missing delivery historically used None in the fingerprint, although
    # the stored/displayed value is "unknown". Do not split one peer group.
    method = None if delivery == "unknown" else delivery
    fingerprint = digest([product["spec"], spec, method])
    key = {
        "spu_id": sid,
        "source_id": source.id,
        "merchant_key": row.get("merchant_key") or source.key,
        "spec_fingerprint": fingerprint,
    }
    old = db.execute(select(quotes).filter_by(**key)).first()
    if old is None and delivery == "unknown":
        legacy = dict(key, spec_fingerprint=digest([product["spec"], spec, "unknown"]))
        old = db.execute(select(quotes).filter_by(**legacy)).first()
    # Reclassify the same KKAM Gid in place. A change in spec otherwise leaves
    # the old, incorrectly monthly offer eligible until its two-day TTL ends.
    if (
        old is None
        and source.key
        in {"kkam", "kkam_tysqu", "kbb_xmang", *registry.DOMESTIC_POST_HOSTS}
        and row.get("raw_id")
        and key["merchant_key"]
        == f"{'kkam' if source.key == 'kkam_tysqu' else source.key}:{row['raw_id']}"
        and spec == "nonstandard"
        and "nonstandard" in row.get("risk_flags", ())
    ):
        legacy = dict(key, spec_fingerprint=digest([product["spec"], "exact", method]))
        old = db.execute(
            select(quotes).filter_by(**legacy).where(quotes.c.verified_at <= verified)
        ).first()
    if old and old.spec_fingerprint != fingerprint:
        db.execute(
            update(quotes)
            .where(quotes.c.id == old.id)
            .values(spec_fingerprint=fingerprint)
        )
    previous = pending[sid].setdefault(
        (source.id, key["merchant_key"], key["spec_fingerprint"]), old
    )
    price = row["price_cents"]
    fee = row.get("fee_cents") or 0
    shipping = row.get("shipping_cents") or 0
    total = kernel.total_cents(price, fee, shipping)
    baseline = (
        previous.baseline_cents
        if previous and previous.spec_match == spec and kernel.trusted(previous)
        else None
    )
    outlier = bool(
        row.get("is_outlier")
        or baseline is not None
        and abs(total - baseline) * 2 > baseline
    )
    stock = row.get("stock_status", "unknown")
    if "in_stock_offers" in row:
        stock = "in_stock" if int(row["in_stock_offers"]) > 0 else "out_of_stock"
    url = row.get("source_url") or ""
    if (
        credential
        or "reference" in flags
        or price_type == "reference"
        or not kernel.trusted(source)
        or not url.startswith("https://")
    ):
        url = None
    expires = verified + kernel.TTL_SECONDS["open_data"]
    if row.get("fx_expires_at") is not None:
        expires = min(expires, row["fx_expires_at"])
    values = dict(
        **key,
        trust_tier=source.trust_tier,
        price_type=price_type,
        merchant_name=row.get("merchant_name") or source.name,
        delivery=delivery,
        warranty_days=warranty,
        price_cents=price,
        fee_cents=fee,
        shipping_cents=shipping,
        total_cents=total,
        baseline_cents=baseline,
        stock_status=stock,
        spec_match=spec,
        risk_flags=sorted(flags),
        sponsored=bool(row.get("sponsored")),
        self_operated=bool(row.get("self_operated")),
        source_url=url,
        collected_at=old.collected_at if unchanged and old else t,
        verified_at=verified,
        ttl_expires_at=expires,
        is_outlier=outlier,
        updated_at=t,
        tax_note=row.get("tax_note"),
        coupon_note=row.get("coupon_note"),
        usdt_price=row.get("usdt_price"),
    )
    annotate(
        values,
        rule_title,
        currency=currency,
        redacted=row["redaction_applied"],
        product_key=product["key"],
        fx_meta=row.get("fx_meta"),
    )
    upsert(db, quotes, list(key), values)
    if round_ttls is not None:
        # Same identity and last-write semantics as the persisted quote.
        round_ttls[(sid, source.id, key["merchant_key"], fingerprint)] = expires
    return sid


def product_keys(product):
    return {product["key"]} | {
        r["product_key"] for r in product["bindings"] if "product_key" in r
    }


def _verifiable_official_amount(row):
    # fx.convert marks the fiat conversion, not the underlying first-party
    # list price, as estimated. Require valid conversion provenance and
    # reproduce the rounded amount from the stored rate and minor units.
    if row.price_minor <= 0:
        return False
    if row.currency == "CNY":
        return not row.is_estimated and row.price_cny_cents == row.price_minor
    return (
        row.currency == "USD"
        and row.is_estimated
        and row.fx_rate is not None
        and row.fx_rate.is_finite()
        and row.fx_rate > 0
        and fx.to_cny_minor(row.price_minor, row.currency, row.fx_rate)
        == row.price_cny_cents
    )


def _settle(db, product, t, pending):
    """Evaluate peers after the complete batch, before any history or stats write."""
    sid = product["id"]
    c = official_prices.c
    anchor_rows = db.execute(
        anchors(t)
        .add_columns(
            sources.c.trust_tier,
            sources.c.key.label("source_key"),
            sources.c.enabled,
            c.source_id,
            c.product_key,
            c.is_estimated,
            c.region,
            c.channel,
            c.currency,
            c.price_minor,
            c.fx_rate,
        )
        .where(
            c.channel.in_(("official", "app_store")),
            c.product_key.in_(product_keys(product)),
            c.price_cny_cents > 0,
        )
        .order_by(c.price_cny_cents)
    ).all()
    anchor = anchor_rows[0].price_cny_cents if anchor_rows else None
    t1 = next((a.price_cny_cents for a in anchor_rows if a.trust_tier == "T1"), None)
    rows = db.execute(
        market_rows(quotes).where(
            quotes.c.spu_id == sid,
            quotes.c.verified_at <= t,
            quotes.c.ttl_expires_at > t,
        )
    ).all()
    candidates = [q for q in rows if rankable([q], t, product["risk_level"])]
    # A candidate cannot act as its own T2 anchor.
    fallback = sorted(
        (q.total_cents, q.id)
        for q in candidates
        if q.trust_tier == "T2" and q.price_type == "official" and q.total_cents > 0
    )

    def anchor_for(q):
        return anchor or next((price for price, rid in fallback if rid != q.id), None)

    # Include pre-0003 observations stored with an explicit "unknown" even
    # before their next refresh. All candidates above are exact matches.
    legacy_unknown = digest([product["spec"], "exact", "unknown"])
    default_unknown = digest([product["spec"], "exact", None])

    def group(q):
        return (
            default_unknown
            if q.spec_fingerprint == legacy_unknown
            else q.spec_fingerprint
        )

    strict = settings.enable_tier1_whitelist
    # Subscription official_plans() persists its actual prices in
    # official_prices, not quotes. Prove direct provenance and reuse the
    # observation/FX age bounds already imposed by policy.anchors().
    official_witnesses = (
        [
            (a.source_id, a.price_cny_cents)
            for a in anchor_rows
            if a.trust_tier == "T1"
            and a.product_key == product["key"]
            and (site := registry.OFFICIAL_SITES.get(a.source_key)) is not None
            and (a.region, a.channel, a.currency)
            == (site.region, site.channel, site.currency)
            and a.enabled
            and _verifiable_official_amount(a)
        ]
        if strict
        else ()
    )
    witnesses = (
        [
            r
            for r in db.execute(
                market_rows(quotes).where(
                    quotes.c.spu_id == sid,
                    quotes.c.tier == "tier1",
                    quotes.c.risk_level == "green",
                    quotes.c.verified_at > t - 7 * 86400,
                    quotes.c.verified_at <= t,
                )
            )
            if purchase_link(r, product["risk_level"])
            and rankable([r], r.verified_at, product["risk_level"], tier1_only=True)
        ]
        if strict
        else ()
    )
    groups = defaultdict(list)
    revoked = defaultdict(set)
    strict_revoked = defaultdict(set)
    for q in rows:
        if q.spec_match != "nonstandard" and "nonstandard" not in q.risk_flags:
            continue
        old = pending.get((q.source_id, q.merchant_key, q.spec_fingerprint))
        if old and old.spec_match == "exact" and rankable([old], t):
            # Recompute today's low only; retain prior days and raw evidence.
            revoked[t].add(old.total_cents)
    for q in candidates:
        if not kernel.price_flags(q.total_cents, anchor_for(q)):
            groups[group(q)].append(q)
    for q in candidates:
        key = (q.source_id, q.merchant_key, q.spec_fingerprint)
        old = pending.get(key, q)
        # A suggested classification is never evidence against a rule-bound
        # offer (including a previously admitted T1 official observation).
        peers = [
            r.total_cents
            for r in groups[group(q)]
            if r.id != q.id
            and (REVIEW_FLAG not in r.risk_flags or REVIEW_FLAG in q.risk_flags)
        ]
        flags = kernel.price_flags(q.total_cents, anchor_for(q), peers)
        basis = (
            tier1_deviation(
                q, witnesses, now=t, group=group, official_prices=official_witnesses
            )
            if strict
            else None
        )
        if flags:
            if strict:
                # Retain the existing outlier quarantine, without suggesting
                # a measured tier1 anomaly where the evidence is insufficient.
                if basis is not None:
                    evidence = mark_anomaly(q, **basis)
                else:
                    evidence = {"price_anomaly_pct": None, "price_anchor_source": None}
                    if q.delivery == "unknown":
                        evidence["source_url"] = None
            else:
                # Preserve the 0007 shadow classifier and exposed behavior until opt-in.
                tier1_prices = [
                    r.total_cents
                    for r in groups[group(q)]
                    if r.source_id != q.source_id
                    and r.tier == "tier1"
                    and r.verified_at > t - 7 * 86400
                    and (not r.ai_reviewed or q.ai_reviewed)
                ]
                evidence = mark_anomaly(
                    q,
                    anchor=t1
                    or (kernel.middle(tier1_prices) if tier1_prices else None),
                    basis="official_t1" if t1 else "tier1_median_7d",
                )
            baseline = q.baseline_cents
            if old and old.total_cents == q.total_cents and not old.is_outlier:
                end = datetime.fromtimestamp(old.verified_at, ZONE).replace(
                    hour=23, minute=59, second=59
                )
                revoked[min(t, int(end.timestamp()))].add(q.total_cents)
                baseline = None
            stmt = (
                update(quotes)
                .where(quotes.c.id == q.id)
                .values(
                    is_outlier=True,
                    baseline_cents=baseline,
                    risk_flags=sorted(set(q.risk_flags) | flags),
                    **evidence,
                )
            )
            if basis is not None:
                tier_history.record_anomaly(
                    db, db.execute(stmt.returning(quotes)).one()
                )
            else:
                db.execute(stmt)
            continue
        if basis is not None:
            if old and old.tier == "tier1" and old.total_cents == q.total_cents:
                end = datetime.fromtimestamp(old.verified_at, ZONE).replace(
                    hour=23, minute=59, second=59
                )
                strict_revoked[min(t, int(end.timestamp()))].add(q.total_cents)
            # A qualified seven-day witness may no longer be a live legacy peer.
            # Mark only the additive tier evidence; never forge legacy risk_flags.
            evidence = mark_anomaly(q, **basis)
            if q.tier != "tier1":
                # Keep existing reference tiers and link behavior for rollback;
                # an already nonranked row gets only the measured evidence.
                evidence = {
                    field: evidence[field]
                    for field in ("price_anchor_source", "price_anomaly_pct")
                }
            changed = db.execute(
                update(quotes)
                .where(quotes.c.id == q.id)
                .values(**evidence)
                .returning(quotes)
            ).one()
            tier_history.record_anomaly(db, changed)
        if key not in pending:
            continue
        if q.total_cents != q.baseline_cents:
            db.execute(
                update(quotes)
                .where(quotes.c.id == q.id)
                .values(baseline_cents=q.total_cents)
            )
        if (
            not old
            or not rankable([old], old.verified_at)
            or old.total_cents != q.total_cents
        ):
            db.execute(
                insert(price_history).values(
                    spu_id=sid,
                    source_id=q.source_id,
                    merchant_key=q.merchant_key,
                    total_cents=q.total_cents,
                    stock_status=q.stock_status,
                    recorded_at=q.verified_at,
                )
            )
    # The official feed can land after midnight. Rebuild only affected days,
    # preserving other SPUs and the raw evidence behind a revoked observation.
    for at, prices in revoked.items():
        snapshot(db, sid, at, prices)
    # A late seven-day witness invalidates only the qualified low; rebuilding
    # legacy stats here would contaminate flag-off behavior in the other direction.
    for at, prices in strict_revoked.items():
        day = datetime.fromtimestamp(at, ZONE).date().isoformat()
        data = db.execute(
            market_rows(quotes).where(
                quotes.c.spu_id == sid, quotes.c.verified_at <= at
            )
        )
        _record_green_day(db, sid, day, data, at, product["risk_level"], prices)
    return bool(revoked)


def _supersede(db, source, t, unchanged, rows):
    # An explicit match, changed inventory or changed edition must take
    # precedence even if it has a different SPU or delivery fingerprint.
    if source.key not in registry.GUEST_SOURCES or unchanged:
        return
    merchants = {
        clean_offer(row)["merchant_key"] for row in rows if row.get("merchant_key")
    }
    if merchants:
        flags = func.json_each(quotes.c.risk_flags).table_valued("value")
        reviewed = (
            select(1).select_from(flags).where(flags.c.value == REVIEW_FLAG).exists()
        )
        db.execute(
            update(quotes)
            .where(
                quotes.c.source_id == source.id,
                quotes.c.trust_tier == "T2",
                quotes.c.price_type == "guest_display",
                quotes.c.merchant_key.in_(merchants),
                or_(quotes.c.ai_reviewed == 1, reviewed),
                quotes.c.verified_at <= t,
                quotes.c.ttl_expires_at > t,
            )
            .values(ttl_expires_at=t, source_url=None, updated_at=t)
        )


def normalize(db, source, row, t, unchanged=False):
    """Normalize a single offer, including the same guards used by bulk ingest."""
    source = collection_source(db, source)
    _supersede(db, source, t, unchanged, [row])
    pending = defaultdict(dict)
    sid = _stage(db, source, row, t, unchanged, pending)
    if sid is not None:
        product = next(p for p in PRODUCTS if p["id"] == sid)
        _settle(db, product, t, pending[sid])
    return sid


def ingest(db, source, records, t, unchanged=False, *, counts=None, round_ttls=None):
    if any(kind == "quote" for kind, _ in records):
        source = collection_source(db, source)
        _supersede(db, source, t, unchanged, (r for k, r in records if k == "quote"))
    pending = defaultdict(dict)
    touched = {}
    anchor_keys = set()
    matched = 0
    rates = {}
    if (
        unchanged
        and source.key not in ("aiprice", "tokenprice")
        and any(k == "official" for k, _ in records)
    ):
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
            sid = _stage(
                db, source, row, t, unchanged, pending, counts, round_ttls=round_ttls
            )
            if not sid:
                continue
            touched[sid] = min(t, row.get("source_timestamp") or t)
        elif kind == "official":
            if (
                row["currency"] in ("CNY", "USD", "KRW")
                and row["channel"] in ("official", "app_store")
                and kernel.trusted(source)
            ):
                anchor_keys.add(row["product_key"])
            if not unchanged:
                currency = row["currency"]
                if currency not in rates:
                    rates[currency] = fx.latest(db, t, currency)
                db.execute(
                    insert(official_prices).values(
                        **{k: v for k, v in row.items() if k != "checked_at"},
                        source_id=source.id,
                        **fx.convert(db, row, t, fx=rates[currency]),
                        checked_at=min(t, row.get("checked_at") or t),
                    )
                )
        elif kind == "relay":
            db.execute(
                insert(relay_quotes).values(
                    {
                        **{k: v for k, v in row.items() if k != "fx_expires_at"},
                        "source_id": source.id,
                        "site_name": source.name,
                        "trust_tier": source.trust_tier,
                        "price_type": source.price_type,
                        "rankable": kernel.trusted(source) and row["rankable"],
                        "collected_at": t,
                        "ttl_expires_at": min(
                            t + kernel.TTL_SECONDS["relay"],
                            row.get("fx_expires_at", t + kernel.TTL_SECONDS["relay"]),
                        ),
                    }
                )
            )
        else:
            raise ValueError("Unknown record kind")
        matched += 1
    for product in PRODUCTS:
        sid = product["id"]
        if sid not in touched and not anchor_keys.intersection(product_keys(product)):
            continue
        revoked = _settle(db, product, t, pending[sid])
        if counts is not None and sid in touched:
            # Only count distinct offers in this snapshot, after anchor/peer checks.
            rows = db.execute(
                market_rows(quotes).where(
                    quotes.c.spu_id == sid, quotes.c.source_id == source.id
                )
            )
            for q in rows:
                if (source.id, q.merchant_key, q.spec_fingerprint) not in pending[sid]:
                    continue
                counts["matched"] += 1
                if rankable([q], t, product["risk_level"]):
                    counts["rankable"] += 1
                elif not kernel.trusted(q):
                    counts["untrusted"] += 1
                elif product["risk_level"] == "high" or "credential" in q.risk_flags:
                    counts["credential"] += 1
                elif q.ttl_expires_at <= t:
                    counts["expired"] += 1
                elif q.stock_status != "in_stock":
                    counts["not_in_stock"] += 1
                elif q.spec_match != "exact" or "nonstandard" in q.risk_flags:
                    counts["nonstandard"] += 1
                elif q.is_outlier:
                    counts[
                        next(
                            (
                                flag
                                for flag in ("below_anchor", "below_median")
                                if flag in q.risk_flags
                            ),
                            "outlier",
                        )
                    ] += 1
                else:
                    counts["excluded"] += 1
        if sid in touched and kernel.trusted(source):
            at = touched[sid]
            if at + kernel.TTL_SECONDS["open_data"] > t:
                snapshot(db, sid, at)
        elif revoked:
            snapshot(db, sid, t)
    return matched
