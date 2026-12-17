"""Shadow-only worker: immutable observations and aggregate operational telemetry."""

import json
import logging
import re
from datetime import UTC, datetime
from itertools import zip_longest
from typing import get_args

from sqlalchemy import func, insert, select

from app.catalog.registry import meta, set_meta
from app.core.config import settings
from app.core.db import transaction
from app.core.schema import ai_shadow_reviews as ledger
from app.core.schema import audit_log, quotes, raw_offers, sources
from app.core.security import now
from app.normalize import ai_review
from app.normalize.pipeline import digest
from app.normalize.privacy import MASK, redact
from app.normalize.risk_tiers import LEVELS, TIERS, Notice, classify
from app.normalize.shadow_review import Sample, review, veto

logger = logging.getLogger(__name__)
_NOTICES = frozenset(get_args(Notice))


def stamp(t):
    return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _seen(column, key, source_id, stamp_column, scope):
    # Raw/quote rowids can be reused after retention cleanup. A prior generation
    # must not consume a newer observation's slot.
    return (
        select(1)
        .where(
            column == key,
            ledger.c.input_scope == scope,
            ledger.c.source_id == source_id,
            ledger.c.created_at
            >= func.strftime("%Y-%m-%dT%H:%M:%SZ", stamp_column, "unixepoch"),
        )
        .exists()
    )


def _sample(raw, quote=None):
    if raw.truncated:
        return None
    title = redact(raw.raw_title).strip()[:256]
    if (
        not title
        or title in (MASK, "凭据类商品")
        or ai_review._PRIVATE.search(ai_review.normalize_title(title))
    ):
        return None
    payload = raw.raw_payload if isinstance(raw.raw_payload, dict) else {}
    if quote is not None:
        color, notices = classify(
            title, quote._mapping, product_key=payload.get("product_key")
        )
        previous = quote.risk_level
        try:
            stored = json.loads(quote.risk_notices_json)
        except (TypeError, ValueError):
            return None
    else:
        color, notices = classify(title, payload)
        previous = payload.get("rule_risk_level", color)
        stored = payload.get("risk_notices", [])
    if (
        previous not in LEVELS
        or not isinstance(stored, list)
        or not all(isinstance(n, str) and n in _NOTICES for n in stored)
    ):
        return None
    # A new classifier run may only increase caution over prior evidence.
    risk = max(color, previous, key=LEVELS.index)
    version = digest(
        [
            raw.fetched_at,
            raw.payload_hash,
            raw.raw_price_cents,
            quote.verified_at if quote else None,
            quote.updated_at if quote else None,
        ]
    )
    return Sample(
        raw.id,
        quote.id if quote else None,
        raw.source_id,
        version,
        title,
        risk,
        tuple(sorted(set(notices).union(stored))),
    )


def _unmatched(db, t, limit, pending, cursor):
    r = raw_offers.c
    stmt = (
        select(raw_offers)
        .join(sources)
        .where(
            r.normalize_status == "unmatched",
            r.spu_id.is_(None),
            r.id < cursor if cursor else True,
            r.fetched_at <= t,
            sources.c.enabled == 1,
            r.id.in_([s.raw_id for s in pending if not s.quote_id])
            if pending
            else True,
            ~_seen(ledger.c.raw_id, r.id, r.source_id, r.fetched_at, "unmatched"),
        )
        .order_by(r.id.desc())
        .limit(limit)
    )
    return [(raw.id, _sample(raw)) for raw in db.execute(stmt)]


def _unknown(db, t, limit, pending, cursor):
    q, r = quotes.c, raw_offers.c
    rows = db.execute(
        select(quotes)
        .join(sources)
        .where(
            q.delivery == "unknown",
            q.verified_at <= t,
            q.ttl_expires_at > t,
            sources.c.enabled == 1,
            q.id.in_([s.quote_id for s in pending if s.quote_id]) if pending else True,
            q.id < cursor if cursor else True,
            ~_seen(
                ledger.c.quote_id, q.id, q.source_id, q.verified_at, "delivery_unknown"
            ),
        )
        .order_by(q.id.desc())
        .limit(limit)
    ).all()
    if not rows:
        return []
    # Never manufacture an original title from the SPU name. Match a retained
    # seller digest, SPU, exact observed price and source, not just the brand.
    by_quote = {}
    for item in rows:
        identity = (
            item.source_id,
            item.spu_id,
            digest([item.source_id, item.merchant_key]),
            item.price_cents,
        )
        # Two variants with identical prices do not establish an unambiguous title.
        by_quote[identity] = None if identity in by_quote else item
    matched = {}
    evidence = (
        select(raw_offers)
        .where(
            r.normalize_status == "matched",
            r.truncated == 0,
            r.source_id.in_({q.source_id for q in rows}),
            r.spu_id.in_({q.spu_id for q in rows}),
            r.raw_payload["quote_identity"].as_string().in_({k[2] for k in by_quote}),
            r.fetched_at <= t,
        )
        .order_by(r.id.desc())
    )
    for raw in db.execute(evidence):
        identity = raw.raw_payload["quote_identity"]
        quote = by_quote.get((raw.source_id, raw.spu_id, identity, raw.raw_price_cents))
        if (
            quote
            and quote.id not in matched
            and raw.raw_payload.get("delivery") in (None, "unknown")
        ):
            matched[quote.id] = _sample(raw, quote)
    return [(row.id, matched.get(row.id)) for row in rows]


def _batch(db, t, pending=None):
    size = settings.ai_review_batch_size
    limit = size * 2
    queues = []
    cursors = {}
    skipped = 0
    for name, query in (("raw", _unmatched), ("quote", _unknown)):
        key = "ai_shadow:scan:" + name
        cursor = 0 if pending else int(meta(db, key, "0"))
        page = query(db, t, limit, pending, cursor)
        if not page and cursor:
            page = query(db, t, limit, pending, 0)
        # Scan windows roll over independently. A full window of corrupt,
        # missing or unredactable evidence cannot starve the following items.
        valid = [s for _, s in page if s]
        skipped += len(page) - len(valid)
        queues.append(valid)
        cursors[key] = page[-1][0] if len(page) == limit else 0
    if size == 1 and t // 60 % 2:
        queues.reverse()
    samples = [s for pair in zip_longest(*queues) for s in pair if s][:size]
    return samples, cursors, skipped


def _record(sample, decision, t):
    reason = veto(sample, decision)
    model = settings.ai_model
    return {
        "raw_id": sample.raw_id,
        "quote_id": sample.quote_id,
        "source_id": sample.source_id,
        "input_scope": sample.scope,
        "redaction_applied": 1,
        "rule_risk_level": sample.risk,
        "rule_tier": TIERS[sample.risk],
        "ai_suggested_risk_level": decision.suggested_risk_level,
        "ai_suggested_tier": decision.suggested_tier,
        "ai_risk_notices_json": json.dumps(decision.risk_notices),
        "ai_delivery": decision.delivery,
        "ai_confidence": decision.confidence,
        "ai_reasoning": decision.reasoning,
        "rule_vetoed": int(reason is not None),
        "veto_reason": reason,
        "raw_response_json": decision.model_dump_json(),
        "model_name": model
        if re.fullmatch(r"[\w./:-]{1,80}", model) and redact(model) == model
        else None,
        "created_at": stamp(t),
    }


def shadow_pending(*, transport=None):
    """One bounded remote call outside locks. Never mutate formal business tables."""
    if not settings.shadow_configured():
        return
    try:
        with transaction(False) as db:
            samples, cursors, skipped = _batch(db, now())
        decisions = review(samples, transport) if samples else {}
        with transaction() as db:
            t = now()
            # State or evidence can change during inference. Re-read under the
            # write lock and drop stale or concurrently processed observations.
            current = (
                set(_batch(db, t, samples)[0])
                if decisions and settings.shadow_configured()
                else set()
            )
            rows = [
                _record(samples[i], d, t)
                for i, d in decisions.items()
                if samples[i] in current
            ]
            if rows:
                db.execute(insert(ledger), rows)
            for key, position in cursors.items():
                if int(meta(db, key, "0")) != position:
                    set_meta(db, key, position)
            detail = {
                "version": 1,
                "mock": transport is not None,
                "status": "incomplete"
                if skipped or len(samples) != len(rows)
                else "ok"
                if samples
                else "idle",
                "unavailable": skipped,
                "sent": len(samples),
                "valid": len(rows),
                "vetoed": sum(row["rule_vetoed"] for row in rows),
            }
            db.execute(
                insert(audit_log).values(
                    action="ai_shadow_tick",
                    ip="worker",
                    detail=json.dumps(detail),
                    created_at=t,
                )
            )
    except Exception:  # noqa: BLE001 - no exception content or untrusted provider logs
        logger.warning("shadow_review_unavailable")
