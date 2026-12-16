"""Reject explicit plan conflicts only. Period and credential policy stay separate."""

import re
import unicodedata
from typing import Literal

_CATEGORIES = {"member", "subscription", "media", "office", "storage"}
# ASCII word boundaries also work beside Chinese text ("Pro月卡"), without
# treating "Google" or "promo" as a different plan.
_CONFLICTS = {
    "chatgpt-plus": re.compile(r"\b(pro|team|go)\b", re.IGNORECASE | re.ASCII),
    "claude-pro": re.compile(r"\b(max|ultra)\b", re.IGNORECASE | re.ASCII),
}


def check_variant(row, product) -> Literal["same", "different", "uncertain"]:
    """Missing optional region/warranty or a short duration is not a conflict."""
    if product.get("category_key") not in _CATEGORIES:
        return "same"
    title = row.get("title") or row.get("raw_title")
    if not isinstance(title, str) or not title.strip():
        return "uncertain"
    title = unicodedata.normalize("NFKC", title)
    if product.get("risk_level") != "high":
        compact = "".join(title.split())
        if "租号" in compact or "租用" in compact:
            return "different"
    key = product.get("key", "").removesuffix("-annual").removesuffix("-quarterly")
    conflict = _CONFLICTS.get(key)
    return "different" if conflict and conflict.search(title) else "same"
