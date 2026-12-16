"""Term and plan evidence shared by anonymous catalog ingestion and AI review."""

import re

from app.catalog.registry import PRODUCTS
from app.normalize.ai_review import normalize_title

# Explicit words only. Figures within 13个月, 21年 or 130天 are not terms.
_PERIODS = {
    "annual": (365, r"年卡|年付|(?<!\d)(?:1年|12个?月|365天)|一年|annual|yearly"),
    "quarterly": (90, r"季卡|季付|(?<!\d)(?:3个?月|90天)|三个月|quarterly"),
    "recurring": (30, r"连续包月|recurring"),
    "monthly": (30, r"单月|月卡|月付|包月|(?<!\d)(?:1个?月|30天)|monthly"),
}
_TERM = re.compile(
    "|".join(f"(?P<{k}>{pattern})" for k, (_, pattern) in _PERIODS.items())
)
_DELIVERY = re.compile(
    r"^(?:账号直充|官方直充|极速直充|直充|卡密|cdk)|(?:账号直充|官方直充|极速直充|直充|卡密|cdk)$"
)
_SAFE_WRAPPER_PREFIX = re.compile(
    r"^(?:【(?:账号直充|官方直充|极速直充|官充|直充|官方正品|自动发货|自动发卡|自动发码|链接兑换|秒充|卡密|现货)】)+"
)
_SAFE_WRAPPER_SUFFIX = re.compile(
    r"(?:[-—丨|]*(?:充手机号|填手机号|直充手机号|接口直充|官方直充|账号直充|官方正品|自动发[货卡码]|秒充))+$"
)
_TERM_BRACKETS = re.compile(
    r"[『【\[（(]("
    + "|".join(f"(?:{pattern})" for _, pattern in _PERIODS.values())
    + r")[』】\]）)]"
)


# Guest adapters already identify the edition by product_key. Only infer a
# missing month when the entire title is itself an approved monthly alias.
IMPLICIT_MONTH = {
    (product["key"], normalize_title("".join(rule["title_keywords"])))
    for product in PRODUCTS
    if product["spec"].get("duration_days") == 30
    for rule in product["bindings"]
    if rule.get("implicit_month")
}


MONTH_PLAN_TITLES = {
    (product["key"], normalize_title(name))
    for product in PRODUCTS
    for rule in product["bindings"]
    for name in rule.get("monthly_plan_titles", ())
}


def period(compact):
    groups = {m.lastgroup for m in _TERM.finditer(compact)}
    # A single SKU cannot establish its period by listing multiple distinct options.
    return next(iter(groups)) if len(groups) == 1 else None


def card_duration(compact):
    unit = period(compact)
    return _PERIODS[unit][0] if unit else None


# Build a closed index instead of guessing a product key from the model's reply.
# Distinct terms, family editions and TV bundles do not inherit monthly bindings.
_BASES = {}
_VARIANTS = {}
for _product in PRODUCTS:
    _spec = _product["spec"]
    if _product["risk_level"] != "normal":
        continue
    if "edition" in _spec:
        _VARIANTS[_spec["edition"], _spec["period"]] = _product["key"]
    elif _spec.get("duration_days") == 30:
        for _name in (_product["name"], *_product.get("review_aliases", ())):
            _BASES.setdefault(normalize_title(_name), set()).add(_product["key"])


def card_title_core(compact):
    cleaned = _SAFE_WRAPPER_SUFFIX.sub("", _SAFE_WRAPPER_PREFIX.sub("", compact))
    return _DELIVERY.sub("", _TERM_BRACKETS.sub(r"\1", cleaned))


def explicit_month_plan(compact):
    """Read one explicit monthly term at either end of a complete plan name."""
    core = card_title_core(compact)
    terms = list(_TERM.finditer(core))
    if len(terms) != 1:
        return None
    term = terms[0]
    if term.lastgroup != "monthly" or (term.start() and term.end() != len(core)):
        return None
    return _DELIVERY.sub("", core[: term.start()] + core[term.end() :])


def exact_card_key(compact):
    """Require one complete title, not a matching substring of an upgrade or bundle."""
    unit = period(compact)
    if not unit:
        return None
    bare = card_title_core(compact)
    plan = _TERM.sub("", bare)
    if not (bare.startswith(plan) or bare.endswith(plan)):
        return None
    keys = _BASES.get(_DELIVERY.sub("", plan), ())
    if len(keys) != 1:
        return None
    key = next(iter(keys))
    return key if unit == "monthly" else _VARIANTS.get((key, unit))
