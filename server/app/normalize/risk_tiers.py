"""Deterministic risk evidence for shadow review, not a replacement ranking policy."""

import json
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from decimal import ROUND_HALF_UP, Decimal
from statistics import median
from typing import Literal

from app.normalize.ai_review import normalize_title
from app.normalize.privacy import public_url
from app.normalize.title_risk import (
    has_credential_title,
    short_or_trial,
    strip_negations,
)

Notice = Literal[
    "account_ownership",
    "fund_source",
    "duration_spec",
    "after_sales_delivery",
    "price_channel_anomaly",
]
TIERS = {"green": "tier1", "yellow": "tier2", "orange": "tier3", "red": "tier3"}
LEVELS = tuple(TIERS)
_LOW_REGION = re.compile(
    r"低价区|尼(?:日利亚)?区|土(?:耳其)?区|印(?:度)?区|菲(?:律宾)?区|巴基斯坦区"
)
_ACCOUNT = re.compile(
    "共享|拼车|合租|首登|成品号|卖号|号池|独享号|租号|租用|shared|finished_account"
)
_PRICE = {"below_median", "below_anchor", "outlier", "price_anomaly"}


@dataclass(frozen=True)
class FxEvidence:
    """Only the local converter can construct this; never persist a remote dict."""

    rate: str
    source: str
    date: str
    minor_digits: int
    carried_forward: bool


# Explicit restrictions and incompatible editions are reference-only, not
# evidence of seller misconduct. Do not change upstream identity or legacy SKU.
_UNLIMITED = re.compile(
    r"(?:不限|不分)(?:新老|新旧|新)(?:用户|客户|会员|号码|客)?"
    r"|新(?:用户|客户|会员|客)(?:和|及|、|/|与)?老(?:用户|客户|会员|客)(?:均可|通用|均享|皆可|都可|同享)"
    r"|(?:不限|不分)(?:中国)?(?:运营商|移动|联通|电信|广电)(?:手机号码?|用户|卡)?"
)
_RESTRICTED = re.compile(
    r"新用户|新会员(?:专属|专享|专用)|新客(?:户)?(?:专属|专享|专用)?|仅限新|仅新人|首充专享"
    r"|(?:仅限|限|仅支持|只支持|只限|须为|指定|仅可用|仅)(?:中国)?"
    r"(?:移动|联通|电信|广电)(?:手机号|用户|号码|号段|专用|卡|$)"
    r"|(?:移动|联通|电信|广电)(?:手机号|用户|号段|卡)(?:专用|专享|专属)"
)
_VIDEO_VARIANT = re.compile(
    r"联名|联合会员|联合权益|联合年卡|电视端|电视会员|电视大会员|"
    r"影视会员|大屏版|tv版|酷开|创维|云视听|极光tv"
)
_STANDARD_VIDEO = {"iqiyi", "youku", "bilibili", "tencent-video"}
_TENCENT_PREMIUM = re.compile(r"svip|超级(?:vip|影视|会员)|家庭(?:版|会员|套餐)")


def restricted_terms(compact, product_key):
    clean = _UNLIMITED.sub(" ", compact)
    if _RESTRICTED.search(clean):
        return "price_channel_anomaly"
    if not isinstance(product_key, str):
        return None
    base = re.sub(r"-(?:annual|quarterly|recurring)$", "", product_key)
    if base == "tencent-video" and _TENCENT_PREMIUM.search(compact):
        return "duration_spec"
    if base in _STANDARD_VIDEO and _VIDEO_VARIANT.search(compact):
        return "duration_spec"
    return None


def classify(title, row, *, product_key=None):
    """Classify only explicit facts. An absent delivery is never assumed direct."""
    compact = strip_negations(normalize_title(title))
    flags = {f.casefold() for f in row.get("risk_flags") or ()}
    notes: set[Notice] = set()
    if restriction := restricted_terms(compact, product_key or row.get("product_key")):
        notes.add(restriction)
    severe = set()
    red = False
    ordinary = _LOW_REGION.sub(" ", compact)
    if _LOW_REGION.search(compact) or "low_region" in flags:
        notes.add("fund_source")
        severe.add("fund_source")
    if "黑卡" in compact or "代下" in compact or {"black_card", "代下"} & flags:
        notes.add("fund_source")
        red = True
    if (
        _ACCOUNT.search(compact)
        or has_credential_title(ordinary.replace("黑卡", " ").replace("代下", " "))
        or {"shared", "finished_account", "first_login", "account", "high_risk"} & flags
        or (("credential" in flags or row.get("credential")) and not notes)
    ):
        notes.add("account_ownership")
        red = True
    if short_or_trial(compact) or "短卡" in compact or {"short_card", "trial"} & flags:
        notes.add("duration_spec")
        severe.add("duration_spec")
    elif row.get("spec_match", "exact") != "exact" or flags & {
        "variant",
        "nonstandard",
    }:
        notes.add("duration_spec")
    warranty = row.get("warranty_days")
    if (
        "短质保" in compact
        or "无售后" in compact
        or (type(warranty) is int and warranty < 7)
        or {"short_warranty", "no_after_sales"} & flags
    ):
        notes.add("after_sales_delivery")
        severe.add("after_sales_delivery")
    unknown = row.get("delivery") in (None, "", "unknown")
    if unknown:
        notes.add("after_sales_delivery")
    anomaly = bool(flags & _PRICE or row.get("is_outlier"))
    if anomaly and unknown:
        severe.add("price_channel_anomaly")
    if flags & {"bait", "self_pay", "first_month"} or row.get("is_bait"):
        notes.add("price_channel_anomaly")
        red = True
    if (
        anomaly
        or not public_url(row.get("source_url"))
        or row.get("raw_currency") == "KRW"
        or row.get("price_type") == "reference"
        or row.get("trust_tier", "T2") not in ("T1", "T2")
        or "reference" in flags
        or row.get("self_operated")
        or row.get("sponsored")
    ):
        notes.add("price_channel_anomaly")
    color = (
        "red"
        if red or len(severe) > 1
        else "orange"
        if severe
        else "yellow"
        if notes
        else "green"
    )
    return color, sorted(notes)


def annotate(
    values, title, *, currency, redacted, reviewed=False, fx_meta=None, product_key=None
):
    """Persist facts alongside (not instead of) legacy flags and drift baselines."""
    values.update(
        ai_reviewed=int(reviewed),
        redaction_applied=int(redacted),
        raw_currency=currency,
        fx_meta_json=json.dumps(asdict(fx_meta))
        if isinstance(fx_meta, FxEvidence)
        else None,
        price_anchor_source=None,
        price_anomaly_pct=None,
    )
    color, notes = classify(title, values, product_key=product_key)
    values.update(
        risk_level=color, tier=TIERS[color], risk_notices_json=json.dumps(notes)
    )
    if values["tier"] == "tier3":
        values["source_url"] = None


def tier1_deviation(q, witnesses, *, now, group, official_prices=()):
    """Return a verified anomaly basis, never a guessed reference.

    Inputs are rankable observations with an explicit green tier1 at verification
    (not legacy prices reclassified using today's source). One vote per independent
    source in a seven-day window; three sources are required for a peer median.
    A current T1 official anchor is stronger and does not require a peer quorum.
    """
    officials = [
        cents for source_id, cents in official_prices if source_id != q.source_id
    ]
    peers = defaultdict(list)
    for r in witnesses:
        if (
            r.source_id == q.source_id
            or r.tier != "tier1"
            or r.risk_level != "green"
            or not now - 7 * 86400 < r.verified_at <= now
            or r.total_cents <= 0
            or (r.ai_reviewed and not q.ai_reviewed)
        ):
            continue
        if (
            r.trust_tier == "T1"
            and r.price_type == "official"
            and r.ttl_expires_at > now
        ):
            officials.append(r.total_cents)
        if group(r) == group(q):
            peers[r.source_id].append(Decimal(r.total_cents))
    if officials:
        anchor = min(officials)
        if q.total_cents * 10 < anchor * 3:
            return {"anchor": anchor, "basis": "official_t1"}
    if len(peers) >= 3:
        mid = median(median(prices) for prices in peers.values())
        if q.total_cents * 10 <= mid * 7:
            return {"anchor": mid, "basis": "tier1_median_7d"}
    return None


def mark_anomaly(q, *, anchor=None, basis=None):
    """Quarantine even without quantifiable evidence; never invent an anchor."""
    notes = set(json.loads(q.risk_notices_json))
    notes.add("price_channel_anomaly")
    color = max(
        q.risk_level,
        "orange" if q.delivery == "unknown" else "yellow",
        key=LEVELS.index,
    )
    result = {
        "risk_level": color,
        "tier": TIERS[color],
        "risk_notices_json": json.dumps(sorted(notes)),
    }
    if result["tier"] == "tier3":
        result["source_url"] = None
    if (
        anchor
        and anchor > 0
        and basis in {"official_t1", "tier1_median_7d", "official_fx_krw"}
    ):
        pct = ((Decimal(q.total_cents) / anchor - 1) * 100).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        result.update(price_anchor_source=basis, price_anomaly_pct=float(pct))
    return result
