"""Shared link eligibility for display, current prices and qualified history."""

import re
from ipaddress import IPv4Address, IPv6Address
from urllib.parse import urlsplit

from app.pricing import kernel

# Match the Android detail mapper: a non-empty string alone does not make a
# purchase link. Malformed URLs in old rows must not break an entire page.
_BLOCKED = {
    "high",
    "high_risk",
    "credential",
    "credentials",
    "shared",
    "account",
    "token",
    "reference",
}
_BAD_URL = re.compile(r'[\s\x00-\x1f\x7f-\x9f<>"{}|\\^\x60]|%(?![0-9a-fA-F]{2})')
_LABEL = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?")


def valid_link(url):
    if not url or not url.startswith("https://") or _BAD_URL.search(url):
        return False
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        if not host or parsed.username is not None or parsed.port == 0:
            return False
        if "#" in parsed.fragment or "[" in parsed.path or "]" in parsed.path:
            return False
        # urlsplit validates bracketed IPv6. A malformed authority can
        # otherwise have a hostname in Python but no java.net.URI.host.
        if parsed.netloc.startswith("["):
            IPv6Address(host)
            return bool(re.fullmatch(r"\[[^\]]+\](?::[0-9]+)?", parsed.netloc))
        labels = host.removesuffix(".").split(".")
        if len(labels) > 1 and labels[-1][0:1].isdigit():
            IPv4Address(host)
        return all(_LABEL.fullmatch(label) for label in labels)
    except ValueError:
        return False


def purchase_link(row, risk):
    if (
        risk == "normal"
        and kernel.trusted(row)
        and not any(f.casefold() in _BLOCKED for f in row.risk_flags)
        and valid_link(row.source_url)
    ):
        return row.source_url
    return None
