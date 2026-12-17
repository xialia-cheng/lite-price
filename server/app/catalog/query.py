import json
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from statistics import median
from typing import NamedTuple, get_args
from urllib.parse import urlsplit

from sqlalchemy import Row, func, select

from app.core.config import settings
from app.core.schema import (
    app_meta,
    merchant_notes,
    official_prices,
    quotes,
    relay_quotes,
    sources,
    spu,
    spu_daily_stats,
)
from app.core.security import error
from app.normalize.offer_links import purchase_link
from app.normalize.offer_links import valid_link as _valid_link
from app.normalize.pipeline import ZONE, rankable
from app.normalize.policy import anchors, market_rows
from app.normalize.risk_tiers import Notice
from app.normalize.tier_history import qualified_anomalies, qualified_history
from app.pricing import kernel

from . import models as m
from .registry import CATEGORIES


def product(db, sid):
    row = db.execute(
        select(spu).where(spu.c.id == sid, spu.c.status == "active")
    ).first()
    if not row:
        error("not_found", 404)
    return row


def history_rows(db, sid):
    if settings.enable_tier1_whitelist:
        return qualified_history(db, [sid]).get(sid, ())
    c = spu_daily_stats.c
    return db.execute(
        select(spu_daily_stats)
        .where(c.spu_id == sid, c.lowest_cents.is_not(None))
        .order_by(c.date)
    ).all()


def _daily_ratio(p):
    duration = p.spec.get("duration_days")
    return 1 / duration if duration and duration > 0 else None


def history(db, p, t, days, rows=None):
    if not 1 <= days <= 36500:
        error("invalid_request")
    start = (
        datetime.fromtimestamp(t, ZONE).date() - timedelta(days=days - 1)
    ).isoformat()
    points = [
        m.Point(
            date_label=r.date[5:],
            min_cents=r.lowest_cents,
            avg_cents=r.avg_cents if r.avg_cents is not None else r.lowest_cents,
        )
        for r in (history_rows(db, p.id) if rows is None else rows)
        if r.date >= start and p.risk_level == "normal"
    ]
    return m.History(spu_id=p.id, daily_ratio=_daily_ratio(p), points=points)


def offers_stmt(t):
    return (
        market_rows(quotes)
        .add_columns(
            sources.c.name.label("source_name"),
            sources.c.health,
            sources.c.base_url.label("publisher_origin"),
        )
        .where(
            quotes.c.verified_at > t - 30 * 86400,
            quotes.c.verified_at <= t,
        )
        .order_by(quotes.c.id)
    )


def offers(db, p, t):
    return db.execute(offers_stmt(t).where(quotes.c.spu_id == p.id)).all()


def grouped(db, stmt):
    groups = defaultdict(list)
    for row in db.execute(stmt):
        groups[row.spu_id].append(row)
    return groups


def _quote_label(row):
    if row.price_type == "official":
        return "官方基准"
    if row.trust_tier == "T2" and row.price_type == "guest_display":
        return "AI 归并" if "ai_reviewed" in row.risk_flags else "游客参考"
    return None


class _CardQuote(NamedTuple):
    row: Row
    link: str | None
    degraded: bool
    ranked: kernel.Quote | None

    @property
    def order(self):
        # Health and unknown delivery are display warnings, not price filters.
        r = self.row
        if settings.enable_tier1_whitelist:
            if r.tier == "tier3":
                # Group by the canonical primary notice. Never use price, even
                # as a tiebreaker, to order an observation.
                notices = _notices(r)
                group = (
                    _NOTICE_ORDER.index(notices[0]) if notices else len(_NOTICE_ORDER)
                )
                return (2, group, -r.verified_at, -r.id)
            if self.ranked is None:
                # A secondary reference is not an alternate price ranking.
                return (1, -r.verified_at, -r.id)
            return (
                0,
                r.total_cents,
                0 if r.trust_tier == "T1" else 1 if r.price_type == "official" else 2,
                {"direct": 0, "cdk": 1}.get(r.delivery, 2),
                -r.verified_at,
                -r.id,
            )
        return (
            self.ranked is None,
            r.total_cents,
            self.degraded,
            r.delivery == "unknown",
            r.id,
        )


_NOTICE_ORDER = get_args(Notice)


def _notices(r):
    try:
        stored = json.loads(r.risk_notices_json)
    except (TypeError, ValueError):
        return []
    return [n for n in _NOTICE_ORDER if isinstance(stored, list) and n in stored]


def _front_chips(card):
    r = card.row
    # Do not infer a verified merchant from guest claims or source health:
    # only a current, eligible T1 official publisher linking to its own host.
    first_party = (
        r.trust_tier == "T1"
        and r.price_type == "official"
        and card.ranked is not None
        and not card.degraded
        and _valid_link(r.publisher_origin)
        and urlsplit(r.publisher_origin).netloc.casefold()
        == urlsplit(card.link).netloc.casefold()
    )
    candidates = (
        ("official", r.price_type == "official" and kernel.trusted(r)),
        ("direct", r.delivery == "direct"),
        ("cdk", r.delivery == "cdk"),
        ("verified_shop", first_party),
    )
    return [name for name, present in candidates if present][:2]


def _visible(card, include_tier2, include_tier3):
    if not settings.enable_tier1_whitelist:
        return True
    return (
        card.ranked is not None
        or (
            include_tier2
            and card.row.tier == "tier2"
            and card.row.risk_level == "yellow"
        )
        or (
            include_tier3
            and card.row.tier == "tier3"
            and card.row.risk_level in ("orange", "red")
        )
    )


def current_tier1_cents(rows, t):
    """Same link, eligibility and numeric minimum as the list and detail."""
    return min(
        (
            c.row.total_cents
            for c in _card_quotes(rows, t, "normal")
            if c.ranked is not None
        ),
        default=None,
    )


def _card_quotes(rows, t, risk):
    for row in rows:
        trusted = kernel.trusted(row)
        link = purchase_link(row, risk)
        degraded = (
            not trusted
            or row.health != "healthy"
            or (row.delivery == "unknown" and row.price_type != "official")
            or row.is_outlier
            or row.stock_status == "unknown"
            or t - row.verified_at >= 14 * 86400
        )
        # rankable projects a source row into a pricing value without an id;
        # retain the pair so two merchants at identical prices never mix fields.
        ranked = (
            rankable([row], t, risk, tier1_only=settings.enable_tier1_whitelist)
            if link
            else []
        )
        yield _CardQuote(row, link, bool(degraded), ranked[0] if ranked else None)


def deal(db, p, t, rows, past_rows=None, *, include_tier2=False, include_tier3=False):
    cards = [
        card
        for card in _card_quotes(rows, t, p.risk_level)
        if _visible(card, include_tier2, include_tier3)
    ]
    return _summary(
        p, t, cards, history_rows(db, p.id) if past_rows is None else past_rows
    )


def _summary(p, t, cards, past_rows):
    valid = [card for card in cards if card.ranked is not None]
    best = min(valid, key=lambda card: card.order, default=None)
    reference = best is not None and best.degraded
    past = [
        (
            int(datetime.fromisoformat(r.date).replace(tzinfo=ZONE).timestamp()),
            r.lowest_cents,
        )
        for r in past_rows
        if p.risk_level == "normal"
    ]
    stats = kernel.statistics([card.ranked for card in valid], t, past)
    return m.Deal(
        **stats,
        id=p.id,
        name=p.name,
        category_key=p.category_key,
        risk_level=p.risk_level,
        currency="CNY",
        attribution=" · ".join(
            sorted({c.row.attribution for c in cards if c.row.attribution})
        )
        or None,
        verified_at=best.row.verified_at if best else None,
        warranty_days=best.row.warranty_days if best else None,
        delivery_type=best.row.delivery if best else None,
        quote_label=_quote_label(best.row) if best else None,
        reference_only=reference,
        contains_observation=p.risk_level == "high"
        or any(not card.link for card in cards),
        daily_ratio=None if reference or p.risk_level == "high" else _daily_ratio(p),
        has_link_offer=best is not None,
        front_chips=_front_chips(best)
        if best and settings.enable_tier1_whitelist
        else None,
    )


def deals(
    db,
    t,
    category,
    q,
    sort,
    budget,
    section,
    *,
    include_tier2=False,
    include_tier3=False,
):
    if sort not in (
        None,
        "price",
        "lowest_cents",
        "median_cents",
        "channel_count",
        "name",
    ):
        error("invalid_request")
    keys = {category}
    for _ in range(2):
        keys.update(r["key"] for r in CATEGORIES if r["parent_key"] in keys)
    out = []
    reference_order = {}
    high = section == "high_risk"
    selected = select(spu).where(spu.c.status == "active")
    if not high:
        selected = selected.where(spu.c.risk_level != "high")
    if category:
        selected = selected.where(spu.c.category_key.in_(keys))
    products = [
        p
        for p in db.execute(selected.order_by(spu.c.id))
        if not q or q.casefold() in p.name.casefold()
    ]
    if not products:
        return []
    ids = selected.with_only_columns(spu.c.id)
    quotes_by_id = grouped(db, offers_stmt(t).where(quotes.c.spu_id.in_(ids)))
    c = spu_daily_stats.c
    history_by_id = (
        qualified_history(db, [p.id for p in products])
        if settings.enable_tier1_whitelist and not high
        else grouped(
            db,
            select(spu_daily_stats)
            .where(c.spu_id.in_(ids), c.lowest_cents.is_not(None))
            .order_by(c.date),
        )
        if not high
        else {}
    )
    for p in products:
        rows = quotes_by_id.get(p.id, ())
        if settings.enable_tier1_whitelist:
            cards = [
                c
                for c in _card_quotes(rows, t, p.risk_level)
                if _visible(c, include_tier2, include_tier3)
                and (not high or c.row.tier == "tier3")
            ]
            if not cards:
                continue
            d = _summary(p, t, cards, history_by_id.get(p.id, ()))
            if d.lowest_cents is None:
                # Sort reference-only SPUs separately: an explicit request
                # unlocks observations, never an alternative price ranking.
                reference_order[p.id] = min(c.order for c in cards)
        elif high and p.risk_level == "normal":
            # Older clients resolved the standard list to discover SPUs
            # whose only offers were observations. Retain those IDs here,
            # never their prices, and don't add expired or sold-out SPUs.
            if not rows or not rankable(rows, t, p.risk_level):
                continue
            cards = list(_card_quotes(rows, t, p.risk_level))
            if any(c.link for c in cards):
                continue
            d = _summary(p, t, cards, ())
        else:
            d = deal(db, p, t, rows, history_by_id.get(p.id, ()))
        if not settings.enable_tier1_whitelist and not high and d.lowest_cents is None:
            continue
        if budget is not None and (d.lowest_cents is None or d.lowest_cents > budget):
            continue
        out.append(d)
    field = "lowest_cents" if sort in (None, "price") else sort
    result = sorted(
        (d for d in out if d.id not in reference_order),
        key=lambda d: (getattr(d, field) is None, getattr(d, field)),
        reverse=field == "channel_count",
    )
    if reference_order:
        result.extend(
            sorted(
                (d for d in out if d.id in reference_order),
                key=lambda d: reference_order[d.id],
            )
        )
    return result


def detail(db, p, t, uid, *, include_tier2=False, include_tier3=False):
    labels = dict(
        db.execute(
            select(merchant_notes.c.merchant_key, merchant_notes.c.label).where(
                merchant_notes.c.user_id == uid
            )
        ).all()
    )
    cards = sorted(
        (
            c
            for c in _card_quotes(offers(db, p, t), t, p.risk_level)
            if _visible(c, include_tier2, include_tier3)
        ),
        key=lambda c: c.order,
    )
    anomalies = (
        qualified_anomalies(db, (card.row for card in cards))
        if settings.enable_tier1_whitelist
        else {}
    )
    output = []
    for card in cards:
        row = card.row
        fields = dict(row._mapping)
        flags = list(row.risk_flags)
        if not settings.enable_tier1_whitelist:
            for key in (
                "tier",
                "risk_level",
                "price_anomaly_pct",
                "price_anchor_source",
            ):
                fields.pop(key, None)
        else:
            anchor, pct = anomalies.get(row.id, (None, None))
            fields.update(
                risk_notices=_notices(row),
                front_chips=_front_chips(card),
                price_anchor_source=anchor,
                price_anomaly_pct=pct,
            )
            # Compatibility is a presentation detail, never an input to
            # annotate(): orange must not become red on subsequent runs.
            marker = {"tier2": "reference", "tier3": "credential"}.get(row.tier)
            if marker and marker not in flags:
                flags.append(marker)
        if row.is_outlier:
            flags.append("outlier")
        if not kernel.trusted(row) and (
            "reference" not in flags or not settings.enable_tier1_whitelist
        ):
            # Existing clients recompute the minimum using link-bearing offers.
            # Expose references for inspection, without making them purchasable.
            flags.append("reference")
        fields.update(
            source_url=card.link,
            currency="CNY",
            risk_flags=flags,
            fresh=row.ttl_expires_at > t,
            degraded=card.degraded
            or (settings.enable_tier1_whitelist and row.tier != "tier1"),
            my_label=labels.get(row.merchant_key),
        )
        output.append(m.Quote(**fields))
    past = history_rows(db, p.id)
    return m.Detail(
        deal=_summary(p, t, cards, past),
        spec=p.spec,
        quotes=output,
        history=history(db, p, t, 90, past),
    )


def search(db, q, t, *, include_tier2=False, include_tier3=False):
    found = []
    entity_order = {}
    if settings.enable_tier1_whitelist:
        tiers = ["tier1"]
        if include_tier2:
            tiers.append("tier2")
        if include_tier3:
            tiers.append("tier3")
        stmt = (
            offers_stmt(t)
            .join(spu, quotes.c.spu_id == spu.c.id)
            .add_columns(
                spu.c.name.label("product_name"), spu.c.risk_level.label("product_risk")
            )
            .where(spu.c.status == "active", quotes.c.tier.in_(tiers))
        )
        needle = q.casefold()
        matches = {}
        for r in db.execute(stmt):
            if (
                needle not in r.product_name.casefold()
                and needle not in r.merchant_name.casefold()
            ):
                continue
            card = next(_card_quotes([r], t, r.product_risk))
            if _visible(card, include_tier2, include_tier3):
                for kind, key, name in (
                    ("spu", r.spu_id, r.product_name),
                    ("merchant", r.merchant_key, r.merchant_name),
                ):
                    if needle in name.casefold():
                        # A merchant/product can have many quotes. Keep the
                        # strongest matching evidence, not the first DB row.
                        identity = (kind, str(key))
                        if (
                            identity not in matches
                            or (card.order, name) < matches[identity]
                        ):
                            matches[identity] = (card.order, name)
        for (kind, key), (order, name) in matches.items():
            candidate = (kind, key, name)
            found.append(candidate)
            entity_order[candidate] = order
    for kind, stmt in [
        (
            "spu",
            select(spu.c.id, spu.c.name).where(
                spu.c.status == "active", spu.c.risk_level == "normal"
            ),
        ),
        (
            "merchant",
            select(quotes.c.merchant_key, quotes.c.merchant_name)
            .join(spu)
            .where(spu.c.risk_level == "normal", quotes.c.verified_at > t - 2592000),
        ),
        (
            "model",
            select(relay_quotes.c.model_key, relay_quotes.c.model_key).where(
                relay_quotes.c.collected_at > t - 604800
            ),
        ),
        (
            "model",
            select(official_prices.c.product_key, official_prices.c.product_key).where(
                official_prices.c.channel == "api"
            ),
        ),
    ]:
        if settings.enable_tier1_whitelist and kind in {"spu", "merchant"}:
            continue
        found.extend(
            (kind, str(k), n)
            for k, n in db.execute(stmt.distinct())
            if q.casefold() in n.casefold()
        )
    # Independent model-directory results are not prices. Place them after
    # primary matches, before opt-in references; preserve legacy order off.
    ordered = sorted(set(found), key=lambda hit: (entity_order.get(hit, (1,)), hit))
    return [m.Result(type=kind, key=k, name=n) for kind, k, n in ordered]


def relay_rows(db, t, model=None, *, source_id=None):
    stmt = (
        market_rows(relay_quotes)
        .where(relay_quotes.c.collected_at > t - 604800)
        .order_by(relay_quotes.c.effective_ratio, relay_quotes.c.id)
    )
    if model:
        stmt = stmt.where(relay_quotes.c.model_key == model)
    if source_id is not None:
        stmt = stmt.where(relay_quotes.c.source_id == source_id)
    return db.execute(stmt).all()


def site(r, t):
    return m.Site(**{**r._mapping, "id": r.source_id, "fresh": r.ttl_expires_at > t})


def sites(db, t, view, model=None):
    rows = [
        r
        for r in relay_rows(db, t, model)
        if kernel.trusted(r)
        and r.rankable
        and r.ttl_expires_at > t
        and not (r.sponsored or r.self_operated)
    ]
    if view != "lowest" and rows:
        mid = median([r.effective_ratio for r in rows])
        ages = dict(
            db.execute(
                select(sources.c.id, func.min(relay_quotes.c.collected_at))
                .join(relay_quotes)
                .group_by(sources.c.id)
            ).all()
        )
        first = dict(
            db.execute(
                select(app_meta.c.key, app_meta.c.value).where(
                    app_meta.c.key.like("first:%")
                )
            ).all()
        )

        rows = [
            r
            for r in rows
            if r.recharge_verified
            and (r.availability or 0) >= Decimal("0.99")
            and mid / 5 <= r.effective_ratio <= mid
            and t - int(first.get(f"first:{r.source_id}") or ages[r.source_id])
            >= 2592000
        ]
    unique = {}
    for row in rows:
        unique.setdefault(row.source_id, site(row, t))
    return list(unique.values())


def official(db, key, t):
    c = official_prices.c
    return db.scalar(
        anchors(t)
        .where(c.channel == "api", c.product_key == key)
        .order_by(c.checked_at.desc(), c.id.desc())
    )


def official_by_model(db, t, model=None):
    c = official_prices.c
    stmt = anchors(t).add_columns(c.product_key).where(c.channel == "api")
    if model:
        stmt = stmt.where(c.product_key == model)
    ordered = stmt.order_by(c.checked_at.desc(), c.id.desc())
    result = {}
    for price, key in db.execute(ordered):
        result.setdefault(key, price)
    return result


def rate(r, price, calc=None):
    result = calc or r
    amount = result.input_cny_per_m
    return m.Rate(
        model_key=r.model_key,
        group_name=r.group_name,
        effective_ratio=result.effective_ratio,
        input_cny_per_m=amount,
        output_cny_per_m=result.output_cny_per_m,
        cache_cny_per_m=result.cache_cny_per_m,
        official_discount=float(amount * 100 / price)
        if price and amount is not None
        else None,
    )


def calculate(db, body, t):
    if not 0 < body.recharge_price <= 100000 or not 0 <= body.group_ratio <= 100000:
        error("invalid_request")
    rates = []
    prices = official_by_model(db, t, body.model_key)
    for r in relay_rows(db, t, body.model_key):
        if not kernel.trusted(r) or r.ttl_expires_at <= t:
            continue
        result = kernel.relay(
            body.recharge_price,
            body.group_ratio,
            r.model_ratio,
            r.completion_ratio,
            r.cache_ratio,
        )
        rates.append(rate(r, prices.get(r.model_key), result))
    return m.Calculation(
        effective_ratio=kernel.relay(
            body.recharge_price, body.group_ratio, 1, 1
        ).effective_ratio,
        rates=rates,
    )
