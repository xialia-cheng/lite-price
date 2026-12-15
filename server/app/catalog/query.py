from datetime import datetime, timedelta
from decimal import Decimal
from statistics import median

from sqlalchemy import func, select

from app.core.schema import (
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


def history(db, p, t, days):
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
        for r in history_rows(db, p.id)
        if r.date >= start and p.risk_level == "normal"
    ]
    duration = p.spec.get("duration_days")
    return m.History(
        spu_id=p.id, daily_ratio=1 / duration if duration else None, points=points
    )


def offers(db, p, t):
    return db.execute(
        market_rows(quotes)
        .add_columns(sources.c.name.label("source_name"), sources.c.health)
        .where(
            quotes.c.spu_id == p.id,
            quotes.c.verified_at > t - 30 * 86400,
            quotes.c.verified_at <= t,
        )
        .order_by(quotes.c.id)
    ).all()


def deal(db, p, t, rows):
    valid = rankable(rows, t, p.risk_level)
    past = [
        (
            int(datetime.fromisoformat(r.date).replace(tzinfo=ZONE).timestamp()),
            r.lowest_cents,
        )
        for r in history_rows(db, p.id)
        if p.risk_level == "normal"
    ]
    stats = kernel.statistics(valid, t, past)
    return m.Deal(
        **stats,
        id=p.id,
        name=p.name,
        category_key=p.category_key,
        risk_level=p.risk_level,
        currency="CNY",
        attribution=" · ".join(sorted({q.attribution for q in rows if q.attribution}))
        or None,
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
    for p in db.execute(select(spu).where(spu.c.status == "active").order_by(spu.c.id)):
        if (
            (p.risk_level == "high") != high
            or (category and p.category_key not in keys)
            or (q and q.casefold() not in p.name.casefold())
        ):
            continue
        rows = offers(db, p, t)
        d = deal(db, p, t, rows)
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
    rows = offers(db, p, t)
    output = []
    for row in rows:
        fields = dict(row._mapping)
        flags = list(row.risk_flags)
        if row.is_outlier:
            flags.append("outlier")
        if not kernel.trusted(row):
            # Existing clients recompute the minimum using link-bearing offers.
            # Expose references for inspection, without making them purchasable.
            flags.append("reference")
        if p.risk_level == "high" or "credential" in flags or "reference" in flags:
            fields["source_url"] = None
        fields.update(
            currency="CNY",
            risk_flags=flags,
            fresh=row.ttl_expires_at > t,
            degraded=not kernel.trusted(row)
            or row.health != "healthy"
            or row.delivery == "unknown"
            or row.is_outlier
            or row.stock_status == "unknown"
            or t - row.verified_at >= 14 * 86400,
            my_label=labels.get(row.merchant_key),
        )
        quote = m.Quote(**fields)
        # Use the same eligibility as deals. Health and unknown delivery are
        # display warnings, so prefer the healthier offer at an equal total.
        eligible = bool(rankable([row], t, p.risk_level))
        output.append(((not eligible, quote.total_cents, quote.degraded), quote))
    output.sort(key=lambda item: item[0])  # Stable ties retain quote id order.
    return m.Detail(
        deal=deal(db, p, t, rows),
        spec=p.spec,
        quotes=[quote for _, quote in output],
        history=history(db, p, t, 90),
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


def relay_rows(db, t, model=None):
    stmt = (
        market_rows(relay_quotes)
        .where(relay_quotes.c.collected_at > t - 604800)
        .order_by(relay_quotes.c.effective_ratio, relay_quotes.c.id)
    )
    if model:
        stmt = stmt.where(relay_quotes.c.model_key == model)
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
        from app.catalog.registry import meta

        rows = [
            r
            for r in rows
            if r.recharge_verified
            and (r.availability or 0) >= Decimal("0.99")
            and mid / 5 <= r.effective_ratio <= mid
            and t - int(meta(db, "first:" + str(r.source_id), ages[r.source_id]))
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


def rate(db, r, t, calc=None):
    price = official(db, r.model_key, t)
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
        rates.append(rate(db, r, t, result))
    return m.Calculation(
        effective_ratio=kernel.relay(
            body.recharge_price, body.group_ratio, 1, 1
        ).effective_ratio,
        rates=rates,
    )
