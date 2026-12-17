"""Optional, single-worker review. Revalidate all guest evidence before publishing."""

import json
import logging
from collections import Counter
from time import monotonic

from sqlalchemy import insert, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app import life_deals
from app.catalog.registry import meta, set_meta
from app.core.config import settings
from app.core.db import transaction
from app.core.schema import ai_review_cache, audit_log, raw_offers, sources
from app.core.security import now
from app.normalize import ai_review
from app.normalize.review_quotes import check_suggestions, promote
from app.normalize.title_risk import has_credential_title

logger = logging.getLogger(__name__)
CURSOR = "ai_review:raw_cursor"
COOLDOWN = "ai_review:retry_at"
OFFSET = "ai_review:retry_offset"
PAGE = 250
MAX_BATCHES = 4
TICK_BUDGET_S = 45.0


def _unmatched():
    r = raw_offers.c
    return (
        select(
            r.id,
            r.raw_title,
            sources.c.type.label("source_type"),
            r.raw_payload["currency"].as_string().label("currency"),
        )
        .join(sources)
        .where(
            r.normalize_status == "unmatched",
            r.spu_id.is_(None),
            sources.c.enabled == 1,
        )
    )


def _raw_key(row):
    # The current collector pipeline converts to CNY cents before staging.
    currency = row.currency or "CNY"
    if (
        not isinstance(currency, str)
        or len(currency) != 3
        or not (currency.isascii() and currency.isalpha())
    ):
        return None
    return ai_review.content_hash(row.raw_title, row.source_type, currency.upper())


def _batch(db, t, cursor, attempted):
    # Keyset paging advances past duplicate, already reviewed and unsafe titles.
    # life_deals.active() bounds headlines, but a full pool must not starve raw offers.
    raw = db.execute(
        _unmatched()
        .where(raw_offers.c.id > cursor)
        .order_by(raw_offers.c.id)
        .limit(PAGE)
    ).all()
    candidates = {}
    raw_keys = {}
    blocked = set()

    def add(key, title, source_type, currency):
        if key and ai_review.safe_title(title):
            candidates[key] = {
                "id": key,
                "title": title,
                "source_type": source_type,
                "currency": currency,
            }

    for row in life_deals.active(db, t):
        title = ai_review.normalize_title(row["title"])
        if not has_credential_title(title, allow_topup=False):
            add(life_deals.review_key(title), title, "life_deal", "XXX")
    for row in raw:
        title = ai_review.normalize_title(row.raw_title)
        if has_credential_title(title):
            blocked.add(row.id)
            continue
        key = _raw_key(row)
        if key:
            raw_keys[row.id] = key
            add(key, title, row.source_type, (row.currency or "CNY").upper())

    c = ai_review_cache.c
    hits = dict(
        db.execute(
            select(c.content_hash, c.verdict).where(c.content_hash.in_(candidates))
        ).all()
    )
    # Invalid or missing replies remain uncached for a later tick, but should
    # not crowd out fresh titles or be submitted twice in this one.
    pending = [v for k, v in candidates.items() if k not in hits and k not in attempted]
    # Rotate past a malformed batch after cooldown, including short-lived
    # headlines, rather than letting one bad response starve the entire queue.
    offset = int(meta(db, OFFSET, 0)) % len(pending) if pending else 0
    rotated = pending[offset:] + pending[:offset]
    size = settings.ai_review_batch_size
    # Reserve at least half for raw offers under contention. Unused slots
    # return to either pool. For a single slot alternate within a busy tick.
    raw_queue = [item for item in rotated if item["source_type"] != "life_deal"]
    life_queue = [item for item in rotated if item["source_type"] == "life_deal"]
    reserved = (size + 1) // 2 if size > 1 else (offset + len(attempted)) % 2
    take_raw = min(len(raw_queue), max(reserved, size - len(life_queue)))
    batch = raw_queue[:take_raw] + life_queue[: size - take_raw]
    # Stay on this page until all misses have been handled. Subsequent ticks
    # take the next batch from the cache-filtered list, not the same prefix.
    after = (
        cursor if len(pending) > len(batch) else (raw[-1].id if len(raw) == PAGE else 0)
    )
    more = len(pending) > len(batch) or len(raw) == PAGE
    return batch, hits, raw_keys, blocked, after, offset, more


def _reject(db, blocked, raw_keys, verdicts):
    ids = blocked | {i for i, k in raw_keys.items() if verdicts.get(k) == "reject"}
    if not ids:
        return 0
    # Collection/cleanup may have run during inference. Recheck the current
    # identity and state under the short write lock, not just a reusable row ID.
    valid = [
        row.id
        for row in db.execute(_unmatched().where(raw_offers.c.id.in_(ids)))
        if has_credential_title(ai_review.normalize_title(row.raw_title))
        or (row.id in raw_keys and raw_keys[row.id] == _raw_key(row))
    ]
    if valid:
        db.execute(
            update(raw_offers)
            .where(raw_offers.c.id.in_(valid))
            .values(normalize_status="rejected")
        )
    return len(valid)


def _run_batch(transport, attempted, deadline):
    t = now()
    with transaction(False) as db:
        if int(meta(db, COOLDOWN, 0)) > t:
            return False
        cursor = int(meta(db, CURSOR, 0))
        batch, hits, raw_keys, blocked, after, offset, more = _batch(
            db, t, cursor, attempted
        )

    # APScheduler owns a background thread. Never hold *any* DB connection or
    # lock across the outbound call. Failure never manufactures a cache hit.
    results = {}
    if batch:
        remaining = deadline - monotonic()
        if remaining <= 0:
            return False  # No request made; don't cool down a healthy provider.
        attempted.update(item["id"] for item in batch)
        results = ai_review.review_batch(
            batch, transport=transport, timeout_s=remaining
        )
    if (
        not batch
        and not blocked
        and after == cursor
        and not any(hits.get(key) in {"reject", "accept"} for key in raw_keys.values())
    ):
        return False
    t = now()
    with transaction() as db:
        if batch and not results:
            set_meta(db, COOLDOWN, t + 300)
            set_meta(db, OFFSET, offset + len(batch))
        elif batch and offset:
            set_meta(db, OFFSET, 0)
        if after != cursor:
            set_meta(db, CURSOR, after)
        if results:
            db.execute(
                sqlite_insert(ai_review_cache).on_conflict_do_nothing(),
                [dict(content_hash=k, reviewed_at=t, **v) for k, v in results.items()],
            )
        # Trust only the persisted winner of any concurrent cache insert.
        decisions = {
            d.content_hash: d
            for d in db.execute(
                select(ai_review_cache).where(
                    ai_review_cache.c.content_hash.in_(set(raw_keys.values()))
                )
            )
        }
        accepted = {
            i: d
            for i, key in raw_keys.items()
            if (d := decisions.get(key))
            and d.verdict == "accept"
            and d.reason == "ok"
            and d.suggested_spu_key
        }
        rule_rejected, checked = check_suggestions(db, accepted, t)
        for rid in rule_rejected:
            del accepted[rid]
        rejected = _reject(
            db,
            blocked | rule_rejected,
            raw_keys,
            {k: d.verdict for k, d in decisions.items()},
        )
        promoted = promote(db, accepted, t, checked=checked)
        if batch or rejected or promoted:
            # No raw data, provider text, URLs, exception messages or credentials.
            detail = {
                "hashes": [item["id"] for item in batch],
                "verdicts": Counter(v["verdict"] for v in results.values()),
                "rejected_raw": rejected,
                "rule_rejected": len(rule_rejected),
                "promoted": promoted,
                "unresolved": len(batch) - len(results),
                "fallback": bool(batch and not results),
            }
            db.execute(
                insert(audit_log).values(
                    action="ai_review",
                    ip="worker",
                    created_at=t,
                    detail=json.dumps(detail),
                )
            )

    return more and (not batch or bool(results))


def _tick(transport):
    # Bound both inference and cached-only page scans. Commit each batch before
    # starting the next, so a later provider failure cannot undo earlier work.
    deadline = monotonic() + max(TICK_BUDGET_S, settings.ai_review_timeout_s)
    attempted = set()
    for _ in range(MAX_BATCHES):
        if monotonic() >= deadline or not settings.review_configured():
            break
        if not _run_batch(transport, attempted, deadline):
            break


def review_pending(*, transport=None):
    """Bounded background batches. On failure leave the rules in control."""
    try:
        if settings.review_configured() and not settings.ai_shadow_enabled:
            _tick(transport)
    except Exception:  # noqa: BLE001 - never log provider or SQL exception text.
        logger.warning("ai_review_unavailable")
