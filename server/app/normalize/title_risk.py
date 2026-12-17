"""Shared credential-title policy for collection and quote normalization."""

import re

_BUYER_TOPUP = re.compile(
    r"(?:账号|帐号|账户)(?:直充|直冲|自动|充值)|"
    r"(?:充到|直充|直冲|代充|填|充)(?:自己|本人)?(?:账号|帐号|账户|号)"
)
_CREDENTIAL_MARKERS = (
    "凭据",
    "成品号",
    "共享",
    "独享号",
    "拼车",
    "合租",
    "代下",
    "黑卡",
    "尼区",
    "尼日利亚区",
    "土区",
    "土耳其区",
    "印区",
    "印度区",
    "菲区",
    "菲律宾区",
    "巴基斯坦区",
    "卖号",
    "号池",
    "国内直连",
    "镜像站",
    "镜像号",
    "共享池",
    "account",
    "shared",
    "credential",
)
_ACCOUNT_WORDS = ("账号", "帐号", "账户")


_NEGATED = re.compile(
    r"(?<![不非])(?:非|不是|不支持|不提供|不含|禁止)(?:共享(?:号|池)?|黑卡|成品号)"
)


def strip_negations(compact: str) -> str:
    return _NEGATED.sub(" ", compact)


def has_credential_title(compact: str, *, allow_topup: bool = True) -> bool:
    """Check a normalized, whitespace-free title without confusing top-up for resale."""
    compact = strip_negations(compact)
    if any(marker in compact for marker in _CREDENTIAL_MARKERS):
        return True
    # Break, rather than join, the surrounding text when ignoring a phrase.
    remaining = _BUYER_TOPUP.sub(" ", compact) if allow_topup else compact
    return any(word in remaining for word in _ACCOUNT_WORDS)


# A short top-up is not proof of account resale. It is still never comparable
# or eligible for the review queue, even when mixed with "月卡" in the title.
_SHORT_OR_TRIAL = re.compile(
    r"试用|体验卡|日抛|周卡|(?<![0-9])(?:1|3|7|一|三|七)[天日]|(?:单|一)日卡"
)


def short_or_trial(compact: str) -> bool:
    return bool(_SHORT_OR_TRIAL.search(compact))
