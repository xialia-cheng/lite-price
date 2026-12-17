"""Read-only triage: python -m app.normalize.unmatched_report (from server/)."""

import json
import re
import unicodedata

from sqlalchemy import select

from app.catalog.registry import PRODUCTS
from app.core.db import transaction
from app.core.schema import raw_offers
from app.normalize.ai_review import normalize_title, safe_title
from app.normalize.card_terms import card_duration
from app.normalize.title_risk import has_credential_title

GROUPS = ("缺时长", "缺档位", "缺交付方式", "疑似新品牌/未建SPU", "其他")
SAMPLE_LIMIT = 3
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


def report():
    """Stream one read transaction, projecting no links, IDs or other raw metadata."""
    groups = {name: {"count": 0, "examples": []} for name in GROUPS}
    r = raw_offers.c
    query = (
        select(
            r.raw_title,
            r.raw_payload["duration_days"].as_integer(),
            r.raw_payload["delivery"].as_string(),
        )
        .where(r.normalize_status == "unmatched")
        .order_by(r.id.desc())
    )
    with transaction(False) as db:
        for title, days, delivery in db.execute(query):
            name = classify(title, days, delivery)
            group = groups[name]
            group["count"] += 1
            examples = group["examples"]
            if len(examples) < SAMPLE_LIMIT:
                sample = _example(title, name)
                if sample and sample not in examples:
                    examples.append(sample)
    return groups


def main():
    print(json.dumps(report(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
