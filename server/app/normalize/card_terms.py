"""Term and plan evidence shared by anonymous catalog ingestion and AI review."""

import re

from app.catalog.registry import PRODUCTS
from app.normalize.ai_review import normalize_title
from app.normalize.title_risk import has_credential_title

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
    # 半年付 contains 年付. It is neither an annual SKU nor evidence for 月卡.
    if "半年" in compact:
        return None
    groups = {m.lastgroup for m in _TERM.finditer(compact)}
    # A single SKU cannot establish its period by listing multiple distinct options.
    return next(iter(groups)) if len(groups) == 1 else None


def card_duration(compact):
    unit = period(compact)
    return _PERIODS[unit][0] if unit else None


# Unlike the wrapper patterns (which also trim sales copy), these words
# assert a delivery mechanism. 自动发货 / 秒充 alone prove nothing.
_METHOD = re.compile(
    r"(?P<direct>官方直充|账号直充|直充|官充)|(?P<cdk>卡密|兑换码|激活码)"
)
_NEGATED = re.compile(
    r"(?:非|不是|不支持|不提供|不含|无需|无须|不需要|不能|无法|禁止|不可|不|无|免)"
    r"[【\[(丨:—-]*(?:官方直充|账号直充|极速直充|接口直充|直充|官充|卡密|兑换码|激活码|共享|成品号)"
    r"|(?:直充|官充|卡密|兑换码|激活码)[】\])丨:—-]*(?:暂时?)?(?:无效|失效|不可用|无法使用|不支持|暂停|停用)"
)


def card_credential(compact):
    """Do not relax the shared title policy outside card-specific extraction."""
    return "首登" in compact or has_credential_title(compact)


def card_delivery(compact):
    """Classify explicit, unambiguous words, never the seller or the channel."""
    if card_credential(_NEGATED.sub(" ", compact)):
        return "credential"
    if "半年" in compact or _NEGATED.search(compact):
        return None
    methods = {m.lastgroup for m in _METHOD.finditer(compact)}
    # English markers may contradict explicit Chinese terms, but are not
    # sufficient on their own to establish how a seller delivers the SKU.
    if methods == {"direct"} and "cdk" not in compact:
        return "direct"
    if methods == {"cdk"} and "direct" not in compact:
        return "cdk"
    return None


def extract_explicit_terms(title, payload):
    """Project only term evidence; never mutate or copy arbitrary seller data."""
    compact = normalize_title(title)
    days = payload.get("duration_days")
    delivery = payload.get("delivery")
    if delivery in (None, "unknown"):
        delivery = card_delivery(compact)
    if days is None and delivery != "credential" and not card_credential(compact):
        days = card_duration(compact)
    return {"duration_days": days, "delivery": delivery}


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


def bare_copilot(title):
    """A brand plus a billing period or delivery wrapper is not a paid tier."""
    core = card_title_core(normalize_title(title))
    core = re.sub(r"[-_/·|【】()\[\]:]", "", _TERM.sub("", core))
    return core in {"copilot", "githubcopilot", "microsoftcopilot"}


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
