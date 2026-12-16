"""Local evidence required before an AI classification can affect prices."""

import re
from urllib.parse import urlsplit

from app.catalog.registry import GUEST_SOURCES
from app.collectors.membership import (
    KKAM_VARIANT,
    ONE_MONTH,
    OTHER_TERM,
    annual_shopping_key,
    review_editions,
    term_text,
)
from app.normalize.ai_review import normalize_title, safe_title
from app.normalize.card_terms import card_duration, exact_card_key

REVIEW_FLAG = "ai_reviewed"
_INVALID = re.compile(
    r"日抛|拼团|车位|试用|功能受限|短质保|不含|自付|首月|限新|新人|新客|新用户|"
    r"售罄|无货|缺货|广告|教程|公告|登录|起售|起步|体验|永久|终身|代下|"
    r"首单|仅限|学生版|折扣码|优惠券|兑换券|赠品|pro\+|proplus|多人|合租|"
    r"一年|半年|半年付|年付|季付|按时|按量|(?:\d+|一|两|三)周|邀请|席位|单人位|supergrokheavy|supergrok重度"
)


def _link(source, url):
    if not isinstance(url, str) or not url or len(url) > 1024:
        return False
    if any(c.isspace() or ord(c) < 32 or c in "\\#\x7f" for c in url):
        return False
    try:
        parsed = urlsplit(url)
        return (
            parsed.scheme == "https"
            and parsed.netloc
            and parsed.username is None
            and "https://" + parsed.netloc == source.base_url
            and not parsed.path.startswith("//")
            and not (set(parsed.path.split("/")) & {".", ".."})
            and (
                not parsed.query
                or re.fullmatch(r"(?:goods_)?id=[1-9]\d{0,18}", parsed.query)
            )
        )
    except ValueError:
        return False


def _merchant(source, raw_id):
    # Legacy URLs are configurable, so their identities include the verified
    # host. Static multi-shop sources already identify it in the source key.
    if source.key in {"acg_faka", "dujiao_next"}:
        return f"{source.key}:{urlsplit(source.base_url).hostname}:{raw_id}"
    return f"{source.key}:{raw_id}"


def eligible(source, row):
    """Only in-stock public listings with locally verified terms."""
    if (
        source.key not in GUEST_SOURCES
        or source.type != "kawang"
        or source.trust_tier != "T2"
        or source.price_type != "guest_display"
        or not source.enabled
        or row.get("currency", "CNY") != "CNY"
        or not _link(source, row.get("source_url"))
        or not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,128}", str(row.get("raw_id") or ""))
        or row.get("merchant_key") != _merchant(source, row["raw_id"])
        or row.get("stock_status") != "in_stock"
        or "in_stock_offers" in row
        or row.get("spec_match", "exact") != "exact"
        or any(
            row.get(k)
            for k in (
                "risk_flags",
                "credential",
                "sponsored",
                "self_operated",
                "is_bait",
                "is_outlier",
                "coupon_note",
                "fx_expires_at",
            )
        )
        or not isinstance(row.get("title"), str)
        or len(row["title"]) > 256
        or not safe_title(row["title"])
        or row.get("delivery") not in (None, "unknown", "direct", "cdk")
    ):
        return False
    cents = [row.get(k, 0) for k in ("price_cents", "fee_cents", "shipping_cents")]
    warranty = row.get("warranty_days")
    if (
        any(type(x) is not int or x < 0 for x in cents)
        or cents[0] <= 0
        or sum(cents) >= 2**63
        or warranty is not None
        and (type(warranty) is not int or warranty < 7)
    ):
        return False
    title = normalize_title(row["title"])
    if key := exact_card_key(title):
        return row.get("product_key") in (None, key) and card_duration(
            title
        ) == row.get("duration_days", 30)
    compact = term_text(title)
    if row.get("duration_days") == 365:
        return bool(annual_shopping_key(compact))
    return (
        not OTHER_TERM.search(compact)
        and not KKAM_VARIANT.search(compact)
        and not _INVALID.search(compact)
        and (
            row.get("duration_days") == 30
            or row.get("duration_days") is None
            and bool(ONE_MONTH.search(compact) or "月付" in compact)
        )
    )


def same_edition(row, product):
    """A classifier may resolve a missing binding, not contradict the listing."""
    duration = product["spec"].get("duration_days")
    if duration != row.get("duration_days") or row.get("product_key") not in (
        None,
        product["key"],
    ):
        return False
    title = normalize_title(row["title"])
    if key := exact_card_key(title):
        return duration == card_duration(title) and product["key"] == key
    if duration == 365:
        return annual_shopping_key(title) == product["key"]
    return duration == 30 and review_editions(title) == {product["key"]}
