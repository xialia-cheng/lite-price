"""Public community headlines, isolated from pricing, matching and recommendations."""

import re
import unicodedata
from datetime import datetime
from email.utils import parsedate_to_datetime
from html import unescape
from xml.etree import ElementTree

from sqlalchemy import delete, insert, select

from app.core.schema import ai_review_cache, life_deals, sources
from app.normalize.ai_review import content_hash, normalize_title
from app.normalize.title_risk import has_credential_title

API = "https://new.xianbao.fun/api/v1/"
RSS = "https://new.xianbao.fun/feed.php"
ATOM = "https://www.v2ex.com/feed/free.xml"
LIFE_URLS = {"xianbao": {API + "meta", RSS}, "v2ex_free": {ATOM}}
# Keep the general membership fallback last; dedicated daily terms take priority.
SEARCH_TERMS = (
    "外卖",
    "话费",
    "充值",
    "网盘",
    "视频会员",
    "京东",
    "淘宝",
    "优惠券",
    "云盘",
    "VPS",
    "会员",
)
DAY = 86400
# Only canonical discussion/article pages. No ads, embedded links or redirects.
LINKS = {
    "xianbao": re.compile(
        r"https://new\.xianbao\.fun/[a-zA-Z0-9_-]{1,50}/([1-9][0-9]{0,17})\.html"
    ),
    "v2ex_free": re.compile(
        r"https://www\.v2ex\.com/t/([1-9][0-9]{0,17})(?:#reply[0-9]+)?"
    ),
}
UNSAFE = re.compile(r"[<>@]|://|www\.|\b(?:cookie|password|token)\s*[:=]|1[3-9]\d{9}")


def _headline(key, row):
    title, link, stamp = (row.get(field) for field in ("title", "url", "published_at"))
    if not isinstance(title, str) or not isinstance(link, str):
        return None
    match = LINKS[key].fullmatch(link)
    if not match or type(stamp) is not int or not 0 < stamp < 10**10:
        return None
    if "id" in row and str(row["id"]) != match[1]:
        return None
    if not 0 < len(title) <= 512:
        return None
    title = " ".join(unicodedata.normalize("NFKC", unescape(title)).split())
    compact = title.replace(" ", "").casefold()
    if (
        not 0 < len(title) <= 180
        or any(unicodedata.category(c) in ("Cc", "Cf", "Cs") for c in title)
        or UNSAFE.search(compact)
        or has_credential_title(compact, allow_topup=False)
    ):
        return None
    return dict(
        id=f"{key}:{match[1]}",
        title=title,
        source_url=link.partition("#")[0],
        published_at=stamp,
    )


def _data(payload):
    if (
        not isinstance(payload, dict)
        or type(payload.get("code")) is not int
        or payload["code"] != 0
        or not isinstance(payload.get("data"), dict)
    ):
        raise ValueError("Invalid public feed envelope")
    return payload["data"]


def _api_rows(adapter):
    # Don't follow any URL in the provider's response, including metadata.
    if not _data(adapter.read(API + "meta")).get("abilities"):
        raise ValueError("Missing feed capabilities")
    for path, params in (
        ("feed", {"cate": "haodan", "limit": 20}),
        *(("search", {"q": term, "page": 1, "limit": 20}) for term in SEARCH_TERMS),
    ):
        # 13 normal calls. Even if every read retries three times, stop
        # before the optional last term instead of exhausting the 50-call cap.
        if adapter.remaining < adapter.attempts_per_read:
            break
        items = _data(adapter.read(API + path, params=params)).get("items")
        if not isinstance(items, list):
            raise TypeError("Invalid public feed list")
        yield from items[:20]


def _xml_rows(key, body):
    # Decode as UTF-8 first: no alternative encoding can evade the DTD check.
    if len(body) > 1024 * 1024:
        raise ValueError("Feed too large")
    text = body.decode("utf-8-sig")
    if "\0" in text or re.search(r"<!\s*(?:DOCTYPE|ENTITY)", text, re.IGNORECASE):
        raise ValueError("Unsupported feed declarations")
    root = ElementTree.fromstring(text)
    atom = key == "v2ex_free"
    if root.tag != ("{http://www.w3.org/2005/Atom}feed" if atom else "rss"):
        raise ValueError("Unexpected feed format")
    for item in root.findall("{*}entry" if atom else "channel/item")[:50]:
        try:
            if atom:
                date = datetime.fromisoformat(item.findtext("{*}published"))
                link = next(
                    (
                        e.get("href")
                        for e in item.findall("{*}link")
                        if e.get("rel", "alternate") == "alternate"
                    ),
                    None,
                )
            else:
                date = parsedate_to_datetime(item.findtext("pubDate"))
                link = item.findtext("link")
            if not date.tzinfo:
                continue
            stamp = int(date.timestamp())
        except (ValueError, TypeError, OverflowError, OSError):
            continue
        yield dict(title=item.findtext("{*}title"), url=link, published_at=stamp)


def collect(adapter, key, urls):
    if len(urls) != 1 or urls[0] not in LIFE_URLS[key]:
        raise ValueError("Unexpected public feed URL")
    url = urls[0]
    rows = (
        _api_rows(adapter)
        if url == API + "meta"
        else _xml_rows(key, adapter.read(url, text=True, storefront=True).content)
    )
    headlines = {}
    for row in rows:
        if isinstance(row, dict) and (item := _headline(key, row)):
            headlines.setdefault(item["id"], ("life", item))
    return list(headlines.values())


def replace_snapshot(db, source, records, t):
    # A complete daily snapshot per provider. A failed fetch leaves the previous
    # one available only until its original expiry; re-fetching cannot renew age.
    rows = [
        dict(
            **item,
            source_id=source.id,
            expires_at=min(t + 2 * DAY, item["published_at"] + 7 * DAY),
        )
        for kind, item in records
        if kind == "life" and t - 7 * DAY < item["published_at"] <= t + 300
    ]
    db.execute(delete(life_deals).where(life_deals.c.source_id == source.id))
    if rows:
        db.execute(insert(life_deals), rows)
    return len(rows)


def active(db, t):
    c = life_deals.c
    return (
        db.execute(
            select(
                c.id,
                c.title,
                sources.c.name.label("source"),
                c.source_url,
                c.published_at,
            )
            .join(sources)
            .where(
                sources.c.enabled == 1,
                sources.c.key.in_(LIFE_URLS),
                c.expires_at > t,
                c.published_at <= t,
            )
            .order_by(c.published_at.desc(), c.id)
            .limit(100)
        )
        .mappings()
        .all()
    )


def review_key(title):
    # Deliberately separate from open_data offers; a headline has no currency.
    return content_hash(title, "life_deal", "XXX")


def latest(db, t):
    """Apply cached rejections to the current title, even after a re-fetch.

    The endpoint is read-only: no model calls, and no waiting for uncached rows.
    """
    items = [
        (review_key(row["title"]), row)
        for row in active(db, t)
        if not has_credential_title(normalize_title(row["title"]), allow_topup=False)
    ]
    if not items:
        return []
    c = ai_review_cache.c
    denied = set(
        db.scalars(
            select(c.content_hash).where(
                c.verdict == "reject", c.content_hash.in_([k for k, _ in items])
            )
        )
    )
    return [row for k, row in items if k not in denied]
