import re
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from ipaddress import IPv4Address, IPv6Address
from statistics import median
from typing import NamedTuple
from urllib.parse import urlsplit

from sqlalchemy import Row, func, select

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
from app.normalize.pipeline import ZONE, rankable
from app.normalize.policy import anchors, market_rows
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
        .add_columns(sources.c.name.label("source_name"), sources.c.health)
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


# Match the Android detail mapper: a non-empty string alone does not make a
# purchase link. Malformed URLs in old rows must not break an entire page.
_BLOCKED = {
    "high",
    "high_risk",
    "credential",
    "credentials",
    "shared",
    "account",
    "token",
    "reference",
}
_BAD_URL = re.compile(r'[\s\x00-\x1f\x7f-\x9f<>"{}|\\^\x60]|%(?![0-9a-fA-F]{2})')
_LABEL = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?")


def _valid_link(url):
    if not url or not url.startswith("https://") or _BAD_URL.search(url):
        return False
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        if not host or parsed.username is not None or parsed.port == 0:
            return False
        if "#" in parsed.fragment or "[" in parsed.path or "]" in parsed.path:
            return False
        # urlsplit validates bracketed IPv6. A malformed authority can
        # otherwise have a hostname in Python but no java.net.URI.host.
        if parsed.netloc.startswith("["):
            IPv6Address(host)
            return bool(re.fullmatch(r"\[[^\]]+\](?::[0-9]+)?", parsed.netloc))
        labels = host.removesuffix(".").split(".")
        if len(labels) > 1 and labels[-1][0:1].isdigit():
            IPv4Address(host)
        return all(_LABEL.fullmatch(label) for label in labels)
    except ValueError:
        return False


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
        return (
            self.ranked is None,
            r.total_cents,
            self.degraded,
            r.delivery == "unknown",
            r.id,
        )


def _card_quotes(rows, t, risk):
    for row in rows:
        trusted = kernel.trusted(row)
        link = None
        if (
            risk == "normal"
            and trusted
            and not any(f.casefold() in _BLOCKED for f in row.risk_flags)
            and _valid_link(row.source_url)
        ):
            link = row.source_url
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
        ranked = rankable([row], t, risk) if link else []
        yield _CardQuote(row, link, bool(degraded), ranked[0] if ranked else None)


def deal(db, p, t, rows, past_rows=None):
    cards = list(_card_quotes(rows, t, p.risk_level))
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
    )


def deals(db, t, category, q, sort, budget, section):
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
        grouped(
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
        if high and p.risk_level == "normal":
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
        if not high and d.lowest_cents is None:
            continue
        if budget is not None and (d.lowest_cents is None or d.lowest_cents > budget):
            continue
        out.append(d)
    field = "lowest_cents" if sort in (None, "price") else sort
    return sorted(
        out,
        key=lambda d: (getattr(d, field) is None, getattr(d, field)),
        reverse=field == "channel_count",
    )


def detail(db, p, t, uid):
    labels = dict(
        db.execute(
            select(merchant_notes.c.merchant_key, merchant_notes.c.label).where(
                merchant_notes.c.user_id == uid
            )
        ).all()
    )
    cards = sorted(
        _card_quotes(offers(db, p, t), t, p.risk_level), key=lambda c: c.order
    )
    output = []
    for card in cards:
        row = card.row
        fields = dict(row._mapping)
        flags = list(row.risk_flags)
        if row.is_outlier:
            flags.append("outlier")
        if not kernel.trusted(row):
            # Existing clients recompute the minimum using link-bearing offers.
            # Expose references for inspection, without making them purchasable.
            flags.append("reference")
        fields.update(
            source_url=card.link,
            currency="CNY",
            risk_flags=flags,
            fresh=row.ttl_expires_at > t,
            degraded=card.degraded,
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


def search(db, q, t):
    found = []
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
        found.extend(
            (kind, str(k), n)
            for k, n in db.execute(stmt.distinct())
            if q.casefold() in n.casefold()
        )
    return [m.Result(type=kind, key=k, name=n) for kind, k, n in sorted(set(found))]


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
