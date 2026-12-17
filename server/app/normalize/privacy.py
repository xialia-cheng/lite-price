"""Technical redaction only. No assumptions about what a listing sells."""

import hashlib
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from app.normalize import ai_review

MASK = "[REDACTED]"
# Keep the rest of a title, including identifying risk words, intact. Do not
# retain captures, query strings or provider output in logs on failure.
_PRIVATE = re.compile(
    r"(?:[a-z][a-z0-9+.-]*://|www\.|mailto:|tel:)\S+"
    r"|[a-z0-9_.+%-]+@[\w.-]+"
    r"|(?:[a-z0-9-]+\.)+[a-z]{2,}/\S*"
    r"|(?:\+?\d[\d .()-]{8,}\d)"
    r"|(?:(?<![a-z0-9])sk-[a-z0-9_-]{8,}|[a-z0-9]{24,}|eyJ[\w-]+\.[\w-]+\.[\w-]+)"
    r"|(?:bearer\s+|(?:api[-_ ]?key|access[-_ ]?token|token(?![a-z])|cookie|password|"
    r"密码|口令|验证码|密钥|邀请码|联系方式)\s*[:=：]?\s*"
    r"|(?:微信号?|手机号|(?<![a-z])(?:QQ|VX|TG))\s*(?:[:=：]\s*|(?=[a-z0-9])))"
    r"[^，,;；|\n]*"
    r"|(?P<label>账号|帐号|账户|account|邮箱|电话|联系人|用户名)\s*[:=：]\s*[^，,;；|\n]*"
    r"|[<>@]",
    re.IGNORECASE,
)
_SECRET_QUERY = re.compile(
    r"(?:^|[?&;/])(?:access_?token|token|key|api[_-]?key|auth|password|sig(?:nature)?|"
    r"session(?:id)?|secret|invite(?:_code)?|email|phone)(?:=|/)",
    re.IGNORECASE,
)


def strip_controls(text: str) -> str:
    # Strip controls before matching, so zero-width separators do not defeat
    # detection. Preserve the original display spelling of non-sensitive text.
    return "".join(
        " " if c.isspace() else c
        for c in text
        if c.isspace() or unicodedata.category(c) not in {"Cc", "Cf", "Cs"}
    )


def redact(text: str) -> str:
    clean = strip_controls(text)
    normalized = unicodedata.normalize("NFKC", clean)
    result = _PRIVATE.sub(lambda m: (m["label"] or "") + MASK, normalized)
    if ai_review._PRIVATE.search(ai_review.normalize_title(result)):
        return MASK  # suspicious split token for which no local boundary is safe
    return clean if result == normalized else result


def public_url(url):
    if not isinstance(url, str) or not url.startswith("https://"):
        return None
    try:
        parsed = urlsplit(url)
        if (
            not parsed.hostname
            or parsed.username is not None
            or any(c.isspace() or c in "\\\x7f" or ord(c) < 32 for c in url)
            or _SECRET_QUERY.search(unquote(url))
            or "@" in unquote(parsed.path + parsed.query + parsed.fragment)
        ):
            return None
        _ = parsed.port
    except ValueError:
        return None
    return url


def clean_offer(record):
    """Return a new mapping; local raw evidence must never mutate adapter caches."""
    row = dict(record)
    changed = False
    for key in (
        "title",
        "product_key",
        "stock_status",
        "delivery",
        "merchant_name",
        "tax_note",
        "coupon_note",
        "usdt_price",
        "merchant_key",
        "raw_id",
    ):
        value = row.get(key)
        if isinstance(value, str):
            cleaned = redact(value)
            if cleaned != value:
                changed = True
                # Avoid merging two sellers that happen to redact to one mask.
                if key in {"merchant_key", "raw_id"}:
                    cleaned = "digest:" + hashlib.sha256(value.encode()).hexdigest()
                row[key] = cleaned
    # Restrict flags to bounded machine labels; arbitrary vendor strings
    # must not leak via quotes.risk_flags or publicly exposed quote details.
    flags = row.get("risk_flags", ())
    if not isinstance(flags, (list, tuple, set)) or any(
        not isinstance(f, str) or not re.fullmatch(r"[A-Za-z_]{1,32}|代下", f)
        for f in flags
    ):
        raise ValueError("Invalid risk flag")
    if row.get("source_url") and not public_url(row["source_url"]):
        changed = True
        row["source_url"] = None
    row["redaction_applied"] = changed
    return row
