"""Shared credential-title policy for collection and quote normalization."""

import re

_BUYER_TOPUP = re.compile(
    r"(?:账号|帐号|账户)(?:直充|直冲|自动|充值)|"
    r"(?:充到|直充|填|充)(?:账号|帐号|账户)"
)
_CREDENTIAL_MARKERS = (
    "凭据",
    "成品号",
    "共享",
    "独享号",
    "拼车",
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


def has_credential_title(compact: str, *, allow_topup: bool = True) -> bool:
    """Check a normalized, whitespace-free title without confusing top-up for resale."""
    if any(marker in compact for marker in _CREDENTIAL_MARKERS):
        return True
    # Break, rather than join, the surrounding text when ignoring a phrase.
    remaining = _BUYER_TOPUP.sub(" ", compact) if allow_topup else compact
    return any(word in remaining for word in _ACCOUNT_WORDS)
