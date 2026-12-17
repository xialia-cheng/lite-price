"""Reject explicit plan conflicts only. Period and credential policy stay separate."""

import re
import unicodedata
from typing import Literal

_CATEGORIES = {"member", "subscription", "media", "office", "storage"}
# Keep the base keys aligned with spu_mapping.yaml. Do not treat a generic
# word like "Plus" as a conflict outside its own family. ASCII boundaries also
# work beside Chinese text ("Pro月卡"), but don't split "Google" or "promo".
_FAMILIES = {
    "chatgpt": (r"(?:chat)?gpt", ("plus", "pro", "team", "go")),
    "claude": ("claude", ("pro", "team", "max", "ultra")),
    "gemini": (r"gemini|googleai", ("plus", "pro", "ultra")),
    "cursor": ("cursor", ("pro", "ultra")),
    "perplexity": (r"perplexity|pplx", ("pro", "max")),
    "midjourney": (r"midjourney|mj", ("basic", "standard", "pro", "mega")),
}
_FLAGS = re.IGNORECASE | re.ASCII
_CONFLICTS = {
    f"{family}-{tier}": re.compile(
        rf"\b(?:{brand})?(?:{'|'.join(t for t in tiers if t != tier)})\b",
        _FLAGS,
    )
    for family, (brand, tiers) in _FAMILIES.items()
    for tier in tiers
}
# Only explicit, catalogued sub-tiers count. A bare number elsewhere in a
# listing might be a price or duration, not a plan name.
_SIZED = {
    "chatgpt-pro": re.compile(r"\b(?:(?:chat)?gpt)?pro\s*(100|200|500)\b", _FLAGS),
    "claude-max": re.compile(r"\b(?:claude)?max\s*(5|20)(?:x\b|倍)", _FLAGS),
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
    base, _, size = key.rpartition("-")
    if base in _SIZED:
        if any(
            match != size.removesuffix("x") for match in _SIZED[base].findall(title)
        ):
            return "different"
        key = base
    # Compact aliases like ClaudeMax5x have no boundary after the tier.
    if key in _CONFLICTS:
        for plan, pattern in _SIZED.items():
            if (
                plan != key
                and plan.partition("-")[0] == key.partition("-")[0]
                and pattern.search(title)
            ):
                return "different"
    conflict = _CONFLICTS.get(key)
    return "different" if conflict and conflict.search(title) else "same"
