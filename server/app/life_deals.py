"""Public community headlines, isolated from pricing, matching and recommendations."""

import re
import unicodedata
from datetime import datetime
from email.utils import parsedate_to_datetime
from html import unescape
from xml.etree import ElementTree

from sqlalchemy import delete, func, insert, select

from app.core.config import Settings
from app.core.schema import ai_review_cache, life_deals, sources
from app.normalize.ai_review import content_hash, normalize_title
from app.normalize.title_risk import has_credential_title, short_or_trial

API = "https://new.xianbao.fun/api/v1/"
RSS = "https://new.xianbao.fun/feed.php"
ATOM = "https://www.v2ex.com/feed/free.xml"
FEED_NAMES = {
    "v2ex_deals": "V2EX 好物",
    "v2ex_share": "V2EX 分享",
    "sspai": "少数派",
    "appinn": "小众软件",
    "iplaysoft": "异次元软件世界",
    "ghxi": "果核剥壳",
    "ithome": "IT之家",
    "ifanr": "爱范儿",
    "xianbaoju": "线报局",
    "kejimiaozai": "科技喵仔",
}
# Keep the allowlist independent of environment overrides. Operators may
# disable a feed but cannot reroute a trusted channel to an arbitrary URL.
LIFE_URLS = {
    "xianbao": {API + "meta", RSS},
    "v2ex_free": {ATOM},
    **{k: {Settings.model_fields[k + "_url"].default} for k in FEED_NAMES},
}
# Public XML channels are fetched once. Only Xianbao's search API receives q.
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
    "打车",
    "水电",
    "水费",
    "电费",
    "咖啡",
    "茶饮",
    "奶茶",
    "饮品",
    "电影票",
    "音乐会员",
    "办公会员",
    "商超",
    "生鲜",
    "超市",
    "牛奶",
    "鸡蛋",
    "小麦粉",
    "水果",
    "食用油",
    "洗衣液",
    "纸巾",
    "卫生巾",
    "矿泉水",
    "天猫",
    "会员",
    "限免",
    "免费领取",
    "免费赠送",
    "限时免费",
    "满减",
    "折扣",
    "半价",
    "优惠",
)
COMMON_OFFER = re.compile(
    r"红包|满减|优惠|立减|减免|直降|返现|折扣|半价|赠送|首发价|限免|免费|"
    r"秒杀|特价|好价|领券|补贴|福利|大促|白嫖|券后|[0-9]折|[0-9]元"
)
OFF_TOPIC = re.compile(
    r"vps|gog|epic|破解|特别版|激活码交易|换号|收购|求购|求助|广告|引流"
)
ACTIVE_LIMIT = 40
DAY = 86400
# Only canonical discussion/article pages. No ads, embedded links or redirects.
V2EX_LINK = re.compile(r"https://www\.v2ex\.com/t/([1-9][0-9]{0,17})(?:#reply[0-9]+)?")
SLUG = r"(?!(?:ad|ads|go|jump|out|redirect|url|link)(?:/|\.))[a-z0-9][a-z0-9_-]{0,119}"
LINKS = {
    "xianbao": re.compile(
        r"https://new\.xianbao\.fun/[a-zA-Z0-9_-]{1,50}/([1-9][0-9]{0,17})\.html"
    ),
    "v2ex_free": V2EX_LINK,
    "v2ex_deals": V2EX_LINK,
    "v2ex_share": V2EX_LINK,
    "xianbaoju": re.compile(r"https://xianbaoju\.com/p/([1-9][0-9]{0,15})"),
    "kejimiaozai": re.compile(
        r"https://www\.kejimiaozai\.com/archives/([1-9][0-9]{0,12})"
    ),
    "sspai": re.compile(r"https://sspai\.com/post/([1-9][0-9]{0,12})"),
    "appinn": re.compile(rf"https://www\.appinn\.com/({SLUG})/"),
    "iplaysoft": re.compile(
        rf"https://www\.iplaysoft\.com/({SLUG}\.html|news/[1-9][0-9]{{0,12}})"
    ),
    "ghxi": re.compile(rf"https://www\.ghxi\.com/({SLUG})\.html"),
    "ithome": re.compile(
        r"https://www\.ithome\.com/([0-9]{1,3}/[0-9]{3}/[0-9]{3})\.htm"
    ),
    "ifanr": re.compile(
        r"https://www\.ifanr\.com/([1-9][0-9]{0,12})(?:\?utm_source=rss&utm_medium=rss&utm_campaign)?"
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
        or OFF_TOPIC.search(compact)
        or (short_or_trial(compact) and ("会员" in compact or "卡" in compact))
        or has_credential_title(compact, allow_topup=False)
    ):
        return None
    return {
        "id": f"{key}:{match[1]}",
        "title": title,
        "source_url": link.partition("#")[0].partition("?")[0],
        "published_at": stamp,
    }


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
        # Reserve the entire retry allowance before starting another term.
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
    atom = key.startswith("v2ex_")
    if root.tag != ("{http://www.w3.org/2005/Atom}feed" if atom else "rss"):
        raise ValueError("Unexpected feed format")
    for item in root.findall("{*}entry" if atom else "channel/item")[:50]:
        try:
            if atom:
                date = datetime.fromisoformat(
                    item.findtext("{*}published") or item.findtext("{*}updated")
                )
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
        yield {"title": item.findtext("{*}title"), "url": link, "published_at": stamp}


def collect(adapter, key, urls, quality=None):
    if len(urls) != 1 or urls[0] not in LIFE_URLS[key]:
        raise ValueError("Unexpected public feed URL")
    url = urls[0]
    xml = url != API + "meta"
    if xml:
        body = adapter.read(url, text=True, storefront=True, feed=True).content
        rows = _xml_rows(key, body)
    else:
        rows = _api_rows(adapter)
    headlines = {}
    last_article = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        if xml and isinstance(row["url"], str) and LINKS[key].fullmatch(row["url"]):
            last_article = max(last_article, row["published_at"])
        item = _headline(key, row)
        if not item:
            continue
        if xml:
            compact = item["title"].replace(" ", "").casefold()
            if not COMMON_OFFER.search(compact) or not any(
                term in compact for term in SEARCH_TERMS
            ):
                continue
        headlines.setdefault(item["id"], ("life", item))
    # A parseable feed with no relevant offers is a successful empty snapshot.
    # A changed feed layout is not: preserve the last unexpired snapshot on error.
    if xml and not last_article:
        raise ValueError("No canonical feed entries")
    if xml and quality is not None:
        quality["latest_publication"] = last_article
    if not xml and not headlines:
        raise ValueError("Empty public search")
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
    # V2EX topics can move between nodes. Collapse links before bounding the
    # pool shared by the API and the review queue.
    live = (
        select(
            c.id,
            c.title,
            sources.c.name.label("source"),
            c.source_url,
            c.published_at,
            func.row_number()
            .over(partition_by=c.source_url, order_by=(c.published_at.desc(), c.id))
            .label("position"),
        )
        .join(sources)
        .where(
            sources.c.enabled == 1,
            sources.c.key.in_(LIFE_URLS),
            c.expires_at > t,
            c.published_at <= t,
        )
        .subquery()
    ).c
    return (
        db.execute(
            select(live.id, live.title, live.source, live.source_url, live.published_at)
            .where(live.position == 1)
            .order_by(live.published_at.desc(), live.id)
            .limit(ACTIVE_LIMIT)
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
