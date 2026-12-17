"""Read-only triage by default; --persist saves a snapshot and --show reads it."""

import argparse
import json
import re
import unicodedata
from collections import Counter

from sqlalchemy import func, select

from app.catalog.query import _card_quotes, offers_stmt
from app.catalog.registry import PRODUCTS, meta, set_meta
from app.core.db import transaction
from app.core.schema import audit_log, collector_runs, quotes, raw_offers, sources, spu
from app.core.security import now
from app.normalize.ai_review import normalize_title, safe_title
from app.normalize.card_terms import card_duration, extract_explicit_terms
from app.normalize.title_risk import has_credential_title

GROUPS = ("缺时长", "缺档位", "缺交付方式", "疑似新品牌/未建SPU", "其他")
SAMPLE_LIMIT = 3
SUMMARY_KEY = "unmatched_report:summary"
TICK_LIMIT = 20
_TERM = r"单月|月卡|月付|包月|季卡|季付|半年付?|年卡|年付|周卡|日卡|[0-9]{1,3}(?:个?月|年|天|日)|monthly|quarterly|annual|yearly"
_LATIN_TIER = r"plus|pro|team|go|max|ultra|basic|premium|standard|svip|vip"
_ZH_TIER = r"会员|黄金|钻石|白金|绿钻|黑胶|个人版|家庭版|专业版"
_TIER = rf"{_LATIN_TIER}|{_ZH_TIER}"
_TIER_WORD = re.compile(rf"(?<![a-z])(?:{_LATIN_TIER})(?![a-z])|{_ZH_TIER}")
_DELIVERY = r"直充|直冲|秒充|代充|充值|充手机号|卡密|兑换码|激活码|自动发卡|cdk|direct"
_NAMES = {
    normalize_title(name)
    for product in PRODUCTS
    if product["risk_level"] == "normal"
    and product["category_key"]
    in {"member", "media", "storage", "office", "subscription"}
    for name in (product["name"], *product.get("review_aliases", ()))
    if name
}
_PLANS = "|".join(map(re.escape, sorted(_NAMES, key=len, reverse=True)))
_PLAN = re.compile(rf"(?:{_PLANS})(?:{_TERM})?(?:{_DELIVERY})?(?![a-z])")
# A public brand alone is useful in missing-tier samples. Never output an
# unknown seller-supplied brand or any arbitrary prefix/suffix.
_BRANDS = {re.sub(rf"(?:{_TIER})$", "", name) for name in _NAMES}
_PUBLIC_BRANDS = "|".join(map(re.escape, sorted(_BRANDS - {""}, key=len, reverse=True)))
_EXAMPLE = re.compile(
    rf"(?:{_DELIVERY})?(?:{_PLANS}|(?:{_PUBLIC_BRANDS})(?:{_TIER})?)"
    rf"(?:{_TERM})?(?:{_DELIVERY})?"
)


# For a potential new brand, show the public spec suffix only, never the
# unknown prefix. This keeps that group useful without echoing opaque IDs.
_SPEC_SUFFIX = re.compile(
    rf"(?<![a-z])(?:{_TIER}) *(?:{_TERM}) *(?:{_DELIVERY})$", re.IGNORECASE | re.ASCII
)


def classify(title, duration_days, delivery):
    """Count the first missing field only. An unbound, complete known plan is '其他'."""
    compact = normalize_title(title)
    # The collector defaults missing durations to 30; that is not term evidence.
    explicit_days = (
        isinstance(duration_days, int)
        and not isinstance(duration_days, bool)
        and duration_days > 0
        and duration_days != 30
    )
    if not (explicit_days or card_duration(compact) or re.search(_TERM, compact)):
        return "缺时长"
    known = _PLAN.search(compact)
    if not known and not _TIER_WORD.search(
        unicodedata.normalize("NFKC", title).casefold()
    ):
        return "缺档位"
    if delivery not in ("cdk", "direct") and not re.search(_DELIVERY, compact):
        return "缺交付方式"
    return "其他" if known else "疑似新品牌/未建SPU"


def _example(title, group):
    # Never print free-form seller data. Only complete public plan names/aliases
    # and a closed set of spec words can be illustrated. Count all other rows.
    compact = normalize_title(title)
    if (
        not re.fullmatch(
            r"[a-z0-9\u4e00-\u9fff+ ]{1,96}", title, re.ASCII | re.IGNORECASE
        )
        or not safe_title(title)
        or has_credential_title(compact, allow_topup=False)
    ):
        return None
    display = " ".join(title.split())
    if _EXAMPLE.fullmatch(compact):
        return display
    if group == "疑似新品牌/未建SPU" and (suffix := _SPEC_SUFFIX.search(display)):
        return "… " + suffix.group()
    return None


def normalized_raw_key(row):
    """Use the site's SKU where present; never key on price, URL or payload hash."""
    if row.raw_id and row.raw_id.strip():
        return ("id", normalize_title(row.raw_id))
    merchant = normalize_title(row.merchant) if isinstance(row.merchant, str) else ""
    if isinstance(row.product_key, str) and row.product_key.strip():
        return ("product", normalize_title(row.product_key), merchant)
    return ("title", normalize_title(row.raw_title), merchant)


def _latest_unmatched(db):
    # jobs.run writes raw rows and finishes its run in one transaction at t.
    # A partial snapshot can contain legitimate unmatched products. Failed
    # attempts must not erase the last committed observation of a given SKU.
    c = collector_runs.c
    runs = (
        select(
            c.source_id,
            c.finished_at,
            func.max(c.status.in_(("ok", "partial"))).label("committed"),
        )
        .where(c.finished_at.is_not(None))
        .group_by(c.source_id, c.finished_at)
        .subquery()
    )
    r = raw_offers.c
    query = (
        select(
            r.source_id,
            r.raw_id,
            r.raw_title,
            r.fetched_at,
            r.normalize_status,
            r.truncated,
            sources.c.type,
            runs.c.committed,
            r.raw_payload["product_key"].as_string().label("product_key"),
            r.raw_payload["merchant_key"].as_string().label("merchant"),
            r.raw_payload["duration_days"].as_integer().label("days"),
            r.raw_payload["delivery"].as_string().label("delivery"),
        )
        .select_from(
            raw_offers.join(sources).outerjoin(
                runs,
                (runs.c.source_id == r.source_id)
                & (runs.c.finished_at == r.fetched_at),
            )
        )
        .where(r.normalize_status != "pending")
        .order_by(r.fetched_at.desc(), r.id.desc())
    )
    seen = {}
    for row in db.execute(query):
        if row.committed is False:
            continue
        raw_key = normalized_raw_key(row)
        key = (row.source_id, raw_key)
        # Without a run ledger or SKU, two simultaneous legacy rows can be
        # distinct listings. Preserve both rather than inventing a tie-break.
        if key in seen and not (
            row.committed is None
            and raw_key[0] == "title"
            and seen[key] == row.fetched_at
        ):
            continue
        seen[key] = row.fetched_at
        # Resolve the latest state *before* filtering: a newly matched or
        # rejected item retires its earlier gap, even after a later failed run.
        if row.normalize_status == "unmatched":
            yield row


def _groups(db, *, with_stats=False):
    """Use one cursor and never project a raw URL, ID or payload into the report."""
    groups = {name: {"count": 0, "examples": []} for name in GROUPS}
    by_source = Counter()
    recoverable = Counter()
    unknown = 0
    for row in _latest_unmatched(db):
        title, days, delivery = row.raw_title, row.days, row.delivery
        name = classify(title, days, delivery)
        group = groups[name]
        group["count"] += 1
        examples = group["examples"]
        if len(examples) < SAMPLE_LIMIT:
            sample = _example(title, name)
            if sample and sample not in examples:
                examples.append(sample)
        if not with_stats:
            continue
        by_source[row.type] += 1
        if delivery in (None, "unknown"):
            unknown += 1
            if not row.truncated and safe_title(title):
                method = extract_explicit_terms(
                    title, {"duration_days": days, "delivery": delivery}
                )["delivery"]
                if method in ("direct", "cdk"):
                    recoverable[method] += 1
    total = by_source.total()
    return (
        groups,
        dict(by_source),
        {
            "total": total,
            "unknown": unknown,
            "unknown_ratio": unknown / total if total else 0,
            "recoverable": recoverable.total(),
            "direct": recoverable["direct"],
            "cdk": recoverable["cdk"],
        },
    )


def report():
    """Preserve the legacy five top-level groups and read-only transaction."""
    with transaction(False) as db:
        return _groups(db)[0]


def _guest_funnel(db, t):
    # Use the public card projection: a ranked but degraded (e.g. unknown
    # delivery) quote is still reference-only, not a comparable conversion.
    stmt = (
        offers_stmt(t)
        .add_columns(spu.c.risk_level.label("spu_risk_level"))
        .join(spu, spu.c.id == quotes.c.spu_id)
        .where(quotes.c.price_type == "guest_display", spu.c.status == "active")
    )
    total = linked = ranked = comparable = 0
    for row in db.execute(stmt):
        total += 1
        card = next(_card_quotes([row], t, row.spu_risk_level))
        if not card.link:
            continue
        linked += 1
        if card.ranked is not None:
            ranked += 1
            if not card.degraded:
                comparable += 1
    return {
        "guest_display": total,
        "linked": linked,
        "ranked": ranked,
        "comparable": comparable,
        "conversion_ratio": comparable / total if total else 0,
    }


def _count(value):
    return value if type(value) is int and value >= 0 else 0


def _parse_object(text):
    try:
        data = json.loads(text)
    except (ValueError, TypeError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def _recent_review_ticks(db):
    a = audit_log.c
    rows = db.execute(
        select(a.created_at, a.detail)
        .where(a.action == "ai_review")
        .order_by(a.created_at.desc(), a.id.desc())
        .limit(TICK_LIMIT)
    )
    result = []
    for ts, text in rows:
        data = _parse_object(text)
        if data is None:
            continue
        verdicts = data.get("verdicts")
        promoted = data.get("promoted")
        # Never forward arbitrary provider text, hashes or promoted IDs.
        result.append(
            {
                "created_at": ts,
                "verdicts": {
                    k: _count(verdicts.get(k)) if isinstance(verdicts, dict) else 0
                    for k in ("accept", "review", "reject")
                },
                "rejected_raw": _count(data.get("rejected_raw")),
                "rule_rejected": _count(data.get("rule_rejected")),
                "promoted": len(promoted) if isinstance(promoted, list) else 0,
                "unresolved": _count(data.get("unresolved")),
                "fallback": data.get("fallback") is True,
            }
        )
    return result


def build_summary():
    """Count recoverable words, not inferred offers; no AI calls or writes."""
    with transaction(False) as db:
        t = now()
        groups, by_source, gaps = _groups(db, with_stats=True)
        return {
            "generated_at": t,
            "unmatched_groups": groups,
            "by_source_type": by_source,
            "delivery_gaps": gaps,
            "guest_display_funnel": _guest_funnel(db, t),
            "recent_review_ticks": _recent_review_ticks(db),
        }


def persist_summary():
    # Keep the 90-day unmatched scan out of SQLite's exclusive writer slot.
    summary = build_summary()
    with transaction() as db:
        set_meta(db, SUMMARY_KEY, json.dumps(summary, ensure_ascii=False))
    return summary


def load_summary():
    with transaction(False) as db:
        data = _parse_object(meta(db, SUMMARY_KEY))
    if (
        not data
        or not all(
            isinstance(data.get(k), dict)
            for k in (
                "unmatched_groups",
                "by_source_type",
                "delivery_gaps",
                "guest_display_funnel",
            )
        )
        or not isinstance(data.get("recent_review_ticks"), list)
    ):
        return None
    return data


def main(argv=()):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--persist", action="store_true", help="build and save today's summary"
    )
    mode.add_argument(
        "--show", action="store_true", help="read the latest saved summary"
    )
    args = parser.parse_args(argv)
    if args.persist:
        result = persist_summary()
    elif args.show:
        result = load_summary()
    else:
        result = report()
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(None)
