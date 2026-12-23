"""Single worker consumes both scheduled and administrator requests."""

import json
import logging
from collections import Counter
from datetime import UTC, datetime

import httpx
from sqlalchemy import func, insert, select, update

from app import life_deals
from app.catalog.domestic import DOMESTIC_GUEST_HOSTS, DOMESTIC_POST_HOSTS
from app.catalog.registry import (
    AI_CARD_HOSTS,
    CARD_PATHS,
    DIY_HOSTS,
    GUEST_HOSTS,
    GUEST_SOURCES,
    HTML_CARD_HOSTS,
    PRODUCTS,
    REFERENCE,
    SHOP16688_SHOPS,
    VALIDATORS,
    endpoints,
    meta,
    set_meta,
    sync,
    validate_card_url,
)
from app.collectors.official import OFFICIAL_SITES
from app.core.config import settings
from app.core.db import engine, transaction
from app.core.schema import (
    collector_runs,
    official_prices,
    quotes,
    relay_quotes,
    sources,
)
from app.core.security import error, now
from app.normalize.pipeline import ZONE, digest, ingest
from app.normalize.policy import anchors
from app.normalize.risk_tiers import FxEvidence
from app.notify.mail import MailSender
from app.pricing.fx import convert, latest, save_rate
from app.pricing.kernel import TTL_SECONDS

from .adapters import collect
from .catalogs import token_quote
from .membership import PublicListingsUnavailable

logger = logging.getLogger(__name__)

KKAM_SOURCES = {"kkam"}
# These feeds intentionally rotate deal IDs/hosts; yesterday's absent offer is
# neither observed today nor evidence of a failed refresh.
ROTATING_SOURCES = {"cheapshark", "vast_ai"}
PROBE_SOURCES = (
    frozenset(AI_CARD_HOSTS)
    | frozenset(DOMESTIC_GUEST_HOSTS)
    | frozenset(DOMESTIC_POST_HOSTS)
)


def round_key(key):
    # Primary and standby share a catalog and therefore one daily budget.
    domain = GUEST_HOSTS["kkam"] if key in KKAM_SOURCES else GUEST_HOSTS.get(key, key)
    if key in AI_CARD_HOSTS:
        domain = AI_CARD_HOSTS[key]
    if key in SHOP16688_SHOPS:
        # Hosted shops share one host; the daily budget is per shop.
        domain = key
    if key in HTML_CARD_HOSTS:
        domain = HTML_CARD_HOSTS[key]
    if key in CARD_PATHS:
        domain = validate_card_url(key, getattr(settings, key + "_url"))
    return "last_round:" + domain


# Open/reference feeds in this batch run at most one round per site per day.
DAILY_SOURCES = (
    set(GUEST_SOURCES)
    | set(OFFICIAL_SITES)
    | VALIDATORS
    | REFERENCE
    | {
        "mofcloud",
        "united_compute",
        "genai_prices",
        "steam",
        "cheapshark",
        "gog",
        "shadeform",
        "vast_ai",
        "porkbun",
        "dnsimple",
        "namecom",
        "vultr",
        "linode",
        "aws_lightsail",
        "ovh_vps",
    }
)


def daily_limit(db, key, t):
    """Reserve once per Shanghai calendar day, across cron, manual and restart."""
    if key not in DAILY_SOURCES:
        return False
    previous = int(meta(db, round_key(key), 0))
    return previous and (
        t - previous < 5
        or datetime.fromtimestamp(previous, ZONE).date()
        == datetime.fromtimestamp(t, ZONE).date()
    )


def market_quotes(db, records, t):
    usd_fx = None
    for kind, row in records:
        if kind == "relay_usd":
            if usd_fx is None:
                usd_fx = latest(db, t)
            rate, date = usd_fx
            if rate:
                yield token_quote(
                    row, rate, fx_expires_at=date + TTL_SECONDS["official"]
                )
            continue
        if kind != "market":
            yield kind, row
            continue
        # KRW is a regional reference only. Extending FX must not widen
        # the currencies accepted by the current market/ranking pipeline.
        if row["currency"] not in ("USD", "CNY"):
            continue
        fx = convert(db, row, t)
        if fx["price_cny_cents"] is None:
            continue  # no valid reference: count the row as fetched, not matched
        quote = {k: v for k, v in row.items() if k not in ("currency", "price_minor")}
        # This is the only conversion point. Retain minor-unit provenance;
        # neither the pipeline nor the shadow reviewer may convert it again.
        quote["price_cents"] = fx["price_cny_cents"]
        quote["raw_currency"] = row["currency"]
        quote["raw_amount_minor"] = row["price_minor"]
        if fx["fx_rate"] is not None and fx["fx_date"] is not None:
            quote["fx_meta"] = FxEvidence(
                rate=str(fx["fx_rate"]),
                source="frankfurter",
                date=datetime.fromtimestamp(fx["fx_date"], UTC).date().isoformat(),
                minor_digits=0 if row["currency"] == "KRW" else 2,
                carried_forward=t - fx["fx_date"] >= 86400,
            )
        if fx["fx_date"] is not None:
            # The converted quote may never outlive the rate that denominates it.
            quote["fx_expires_at"] = fx["fx_date"] + TTL_SECONDS["official"]
        yield "quote", quote


def _aiprice_inventory(
    db, source_id, reports, t, matched, official_matched, fresh, total
):
    # Per-run matches count accepted input records (including
    # duplicates); fresh/total count distinct persisted inventory.
    feeds = {k: dict(v) for k, v in reports.items()}
    if "kawang" in feeds:
        feeds["kawang"].update(
            matched=matched - official_matched, fresh=fresh, total=total
        )
    if "official" in feeds:
        c = official_prices.c
        inventory = (
            select(func.count())
            .select_from(official_prices)
            .where(c.source_id == source_id)
        )
        eligible = anchors(t).where(c.source_id == source_id).subquery()
        feeds["official"].update(
            matched=official_matched,
            fresh=db.scalar(select(func.count()).select_from(eligible)),
            total=db.scalar(inventory),
        )
    for name, feed in feeds.items():
        ttl = TTL_SECONDS["official" if name == "official" else "open_data"]
        feed["upstream_stale"] = feed["published_at"] + ttl <= t
        feed["state"] = (
            "upstream_stale"
            if feed["upstream_stale"]
            else "no_matching"
            if not feed["matched"]
            else "ok"
        )
    return feeds


def enqueue(db, key):
    s = db.execute(select(sources).where(sources.c.key == key)).first()
    if not s:
        error("not_found", 404)
    if not settings.collector_enabled or not s.enabled:
        error("source_disabled", 409)
    if (
        daily_limit(db, key, now())
        or meta(db, "pending:" + key) == "1"
        or int(meta(db, "lease:" + key, 0)) > now()
        or (s.health == "down" and int(meta(db, "probe:" + key, 0)) > now())
    ):
        error("collector_busy", 409)
    set_meta(db, "pending:" + key, 1)


def notify(key, reason, *, fingerprint=None, interval=86400):
    if not settings.admin_email:
        return
    with transaction() as db:
        t = now()
        same = fingerprint is None or meta(db, "alert-set:" + key) == fingerprint
        if same and t - int(meta(db, "alert:" + key, 0)) < interval:
            return
        if fingerprint is not None:
            set_meta(db, "alert-set:" + key, fingerprint)
        set_meta(db, "alert:" + key, t)
    MailSender().alert(settings.admin_email, f"{key} · {reason}")


def run(key, transport=None, manual=False):
    if not settings.collector_enabled:
        return
    start = now()
    with transaction() as db:
        sync(db, source_key=key)
        src = db.execute(select(sources).where(sources.c.key == key)).first()
        if not src or not src.enabled or int(meta(db, "lease:" + key, 0)) > start:
            return
        if src.health == "down" and int(meta(db, "probe:" + key, 0)) > start:
            return
        if manual and meta(db, "pending:" + key) != "1":
            return
        if daily_limit(db, key, start):
            return
        if key in DAILY_SOURCES or (src.schedule_tier == "B" and key != "sinan"):
            set_meta(db, round_key(key), start)
        set_meta(db, "lease:" + key, start + 900)
        set_meta(db, "pending:" + key, 0)
    reason = None
    collection_quality = (
        {}
        if key in KKAM_SOURCES
        or key in DOMESTIC_POST_HOSTS
        or key in DIY_HOSTS
        or key in AI_CARD_HOSTS
        or key in SHOP16688_SHOPS
        or key in CARD_PATHS
        or key in HTML_CARD_HOSTS
        or key in life_deals.FEED_NAMES
        or key in {"aiprice", "tokenprice", "cheapshark"}
        else None
    )
    probing = key in PROBE_SOURCES and src.last_ok_at is None
    try:
        with httpx.Client(transport=transport) as client:
            records = collect(
                key,
                endpoints()[key],
                client,
                settings.aiprice_official_url,
                quality=collection_quality,
                probe=probing,
            )
        # A valid search is sufficient evidence of a working source, even if
        # every listing needs classification. Never retire it for a DB error.
        probing = False
        # Valid XML may contain no offers matching the local filter.
        no_overlap = not records and (
            key in life_deals.LIFE_URLS
            or (key == "cheapshark" and collection_quality.get("fetched", 0) > 0)
        )
        if not records and not no_overlap and key != "aiprice":
            raise ValueError("Empty response")
        t = now()
        if key == "tokenprice" and not (
            t - TTL_SECONDS["official"] < collection_quality["published_at"] <= t
        ):
            raise ValueError("Invalid TokenPrice publication time")
        fetched = (collection_quality or {}).get("fetched", len(records))
        candidates = len(records)  # after catalog matching, before FX / normalization
        round_ttls = {} if key in ROTATING_SOURCES else None
        with transaction() as db:
            records = list(market_quotes(db, records, t))
            fingerprint = digest(
                [PRODUCTS, records]
                if any(kind == "quote" for kind, _ in records)
                else records
            )
            unchanged = meta(db, "hash:" + key) == fingerprint
            if not unchanged:
                set_meta(db, "hash:" + key, fingerprint)
                set_meta(db, "changed:" + key, t)
            elif (
                src.schedule_tier == "A"
                and key not in GUEST_SOURCES
                and key not in OFFICIAL_SITES
                and key != "frankfurter"
                and key not in life_deals.LIFE_URLS
                and t - int(meta(db, "changed:" + key, t)) >= 259200
            ):
                reason = "开放数据连续三天未更新"
            counts = Counter() if key == "aiprice" else None
            if key == "frankfurter":
                observation = records[0][1]
                save_rate(db, src, observation, t)
                krw_date = latest(db, t, "KRW")[1]
                collection_quality = {
                    "usd_cny_date": latest(db, t)[1],
                    "krw_cny_date": krw_date,
                    "fx_cache_reused": observation["rate"] is None
                    or (krw_date is not None and "krw_rate" not in observation),
                }
                matched = 1
            elif key in life_deals.LIFE_URLS:
                matched = life_deals.replace_snapshot(db, src, records, t)
                if key in life_deals.FEED_NAMES:
                    # A live publication with no recent discount is not an
                    # unhealthy source. An entirely stale XML feed still is.
                    latest_article = collection_quality["latest_publication"]
                    no_overlap = t - 7 * life_deals.DAY < latest_article <= t + 300
            else:
                matched = ingest(
                    db, src, records, t, unchanged, counts=counts, round_ttls=round_ttls
                )
            if not meta(db, "first:" + str(src.id)):
                set_meta(db, "first:" + str(src.id), t)
            if key in life_deals.LIFE_URLS or key in OFFICIAL_SITES:
                fresh, total = matched, fetched
            elif round_ttls is not None:
                total = len(round_ttls)
                fresh = sum(expiry > t for expiry in round_ttls.values())
                collection_quality = {
                    **(collection_quality or {}),
                    "basis": "current_round",
                    "candidates": candidates,
                }
                # Do not silently turn dropped current offers (e.g. no valid
                # dated FX) into a successful empty snapshot. CheapShark's
                # legitimate zero catalog overlap remains a partial run.
                if matched * 2 < candidates:
                    reason = "本轮候选报价入库不足一半"
            else:
                table = relay_quotes if src.schedule_tier == "B" else quotes
                observed = (
                    relay_quotes.c.collected_at
                    if table is relay_quotes
                    else quotes.c.verified_at
                )
                times = db.scalars(
                    select(table.c.ttl_expires_at).where(
                        table.c.source_id == src.id,
                        observed > t - 30 * 86400,
                        observed <= t,
                    )
                ).all()
                fresh = sum(x > t for x in times)
                total = len(times)
            if (
                fresh * 2 < total
                and key not in life_deals.LIFE_URLS
                and key not in OFFICIAL_SITES
            ):
                reason = "新鲜报价不足一半"
            deviations = []
            if (
                key in ("litellm", "models_dev", "openrouter", "genai_prices", "sinan")
                or key in VALIDATORS
            ):
                c = official_prices.c
                rates = {}
                # Existing spread is in USD/Mtok. Never mix CNY and USD numerics.
                rate, _ = latest(db, t)
                for model, price, currency in db.execute(
                    select(c.product_key, c.input_per_m, c.currency).where(
                        c.channel == "api",
                        c.input_per_m.is_not(None),
                        c.checked_at > t - TTL_SECONDS["official"],
                        c.checked_at <= t,
                    )
                ):
                    if currency == "CNY" and rate:
                        price /= rate
                    elif currency != "USD":
                        continue
                    rates.setdefault(model, set()).add(price)
                deviations = [
                    {"model": k, "spread": float(max(v) - min(v))}
                    for k, v in rates.items()
                    if len(v) > 1
                ]
            quality = {
                "freshness": {
                    "fresh": fresh,
                    "total": total,
                    "unchanged": unchanged,
                },
                "deviations": sorted(deviations, key=lambda x: -x["spread"])[:20],
            }
            if collection_quality is not None:
                quality["freshness"].update(
                    collection_quality, fetched=fetched, matched=matched
                )
            if key == "aiprice":
                quality["freshness"]["feeds"] = _aiprice_inventory(
                    db,
                    src.id,
                    collection_quality["feeds"],
                    t,
                    matched,
                    sum(kind == "official" for kind, _ in records),
                    fresh,
                    total,
                )
                quality["freshness"]["quote_counts"] = dict(counts)
            db.execute(
                insert(collector_runs).values(
                    source_id=src.id,
                    started_at=start,
                    finished_at=t,
                    status="ok"
                    if matched == fetched
                    and not (collection_quality or {}).get("skipped_keywords")
                    else "partial",
                    fetched_count=fetched,
                    matched_count=matched,
                    quality=quality,
                )
            )
            db.execute(
                update(sources)
                .where(sources.c.id == src.id)
                .values(
                    health="healthy"
                    if matched or no_overlap or key in AI_CARD_HOSTS or key in SHOP16688_SHOPS
                    else "degraded",
                    consecutive_failures=0,
                    last_ok_at=t,
                    last_error=None,
                )
            )
            set_meta(db, "lease:" + key, 0)
    except Exception as exc:  # noqa: BLE001 - boundary must not leak exception details
        # Reject bad candidates quietly, without alert storms or another
        # request after restart. A transient overload is not a bad endpoint.
        status = (
            exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
        )
        transient = isinstance(exc, httpx.TransportError) or (
            status is not None and (status in (408, 429) or 500 <= status < 600)
        )
        # Neither outages nor an authentication challenge prove a dead site.
        retire = (
            probing
            and not transient
            and status != 401
            and (
                isinstance(exc, (ValueError, TypeError, RecursionError))
                or isinstance(exc, httpx.HTTPStatusError)
                and exc.response.status_code < 500
                and exc.response.status_code != 429
            )
        )
        if not retire:
            logger.warning(
                json.dumps(
                    {
                        "event": "collection_failed",
                        "source": key,
                        "error": type(exc).__name__,
                        "disposition": "review_public_access"
                        if status == 401
                        else "retry_on_schedule"
                        if transient
                        else "check_source",
                    }
                )
            )
        failures = src.consecutive_failures + 1
        blocked = (
            key in GUEST_SOURCES
            and isinstance(exc, httpx.HTTPStatusError)
            and exc.response.status_code in (403, 429)
        )
        diy_blocked = key in DIY_HOSTS and (
            isinstance(exc, PublicListingsUnavailable)
            and exc.code
            in {
                "diy_key_unavailable",
                "diy_clock_invalid",
                "diy_request_rejected",
                "diy_invalid_response",
            }
            or isinstance(exc, httpx.HTTPStatusError)
            and exc.response.status_code == 401
        )
        summary = (
            f"HTTP {exc.response.status_code}"
            if isinstance(exc, httpx.HTTPStatusError)
            else type(exc).__name__
        )
        detail = summary
        if isinstance(exc, PublicListingsUnavailable):
            summary = exc.code if diy_blocked else "ValueError"
            detail = exc.summary
        if retire:
            summary = detail = "probe_unavailable"
        blocked = blocked or diy_blocked
        state = {
            "health": "down" if blocked or failures >= 3 else "degraded",
            "consecutive_failures": failures,
            "last_error": summary,
        }
        if retire:
            state.update(enabled=False, health="disabled")
        with transaction() as db:
            db.execute(update(sources).where(sources.c.id == src.id).values(**state))
            db.execute(
                insert(collector_runs).values(
                    source_id=src.id,
                    started_at=start,
                    finished_at=now(),
                    status="failed",
                    fetched_count=(collection_quality or {}).get("fetched", 0),
                    matched_count=0,
                    error_summary=detail,
                    quality={
                        "freshness": {**collection_quality, "matched": 0},
                        "deviations": [],
                    }
                    if collection_quality is not None
                    else None,
                )
            )
            set_meta(db, "lease:" + key, 0)
            if not retire and (blocked or failures >= 3):
                set_meta(db, "probe:" + key, now() + 86400)
                if status == 401 and not blocked:
                    reason = "公开采集接口拒绝请求；已降频，请核查公开访问条件"
                else:
                    reason = f"{summary}，已熔断" if blocked else "连续采集失败，已降频"
    if reason:
        notify(key, reason)


def dispatch():
    if not settings.collector_enabled:
        return
    for key in endpoints():
        with engine.connect() as db:
            pending = meta(db, "pending:" + key) == "1"
            probe = (
                db.scalar(select(sources.c.health).where(sources.c.key == key))
                == "down"
                and int(meta(db, "probe:" + key, 0)) <= now()
            )
        if pending or probe:
            run(key, manual=not probe)
