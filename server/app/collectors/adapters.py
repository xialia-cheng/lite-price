"""Public catalogs only. Return typed records, never authenticated sessions."""

import json
import random
import re
import time
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import md5
from threading import Lock
from typing import ClassVar
from urllib.parse import unquote, urljoin, urlsplit

import httpx

from app import life_deals
from app.catalog.card_candidates import DOMESTIC_CANDIDATES
from app.catalog.domestic import (
    DOMESTIC_GUEST_HOSTS,
    DOMESTIC_POST_HOSTS,
    EXTRA_KEYWORDS,
    matches_term,
)
from app.catalog.registry import (
    ACG_FAKA_HOSTS,
    AI_CARD_HOSTS,
    AI_CARD_KEYS,
    CARD_PATHS,
    DIY_HOSTS,
    DIY_PATH,
    DUJIAO_NEXT_HOSTS,
    GUEST_HOSTS,
    GUEST_SOURCES,
    HTML_CARD_HOSTS,
    HTML_CARD_KEYS,
    SHOP16688_SHOPS,
    SHOP16688_URLS,
    TRANSIT_PATH,
    VALIDATORS,
    html_search,
    relay_protocol,
    validate_card_url,
)
from app.collectors.official import OFFICIAL_SITES, US_DIAGNOSTIC_SOURCES, USPageShape
from app.core.config import settings
from app.normalize.card_terms import bare_copilot
from app.pricing.kernel import relay, rounded

from . import card_catalogs, catalogs
from .membership import (
    PublicListingsUnavailable,
    listings,
    membership_rows,
    memberships,
)

KKAM_URLS = {
    key: f"https://{GUEST_HOSTS[key]}/inside/getGoods"
    for key in ("kkam", "kbb_xmang", *DOMESTIC_POST_HOSTS)
}
# Keep channel-specific searches small; a valid empty first page is not a failure.
AI_CARD_KEYWORDS = (
    "GPT",
    "Claude",
    "Gemini",
    "Grok",
    "Cursor",
    "Perplexity",
    "Midjourney",
    "Notion",
)
XMANG_KEYWORDS = (
    "百度网盘",
    "夸克",
    "阿里云盘",
    "迅雷",
    "WPS",
    "哔哩哔哩",
    "爱奇艺",
    "腾讯视频",
    "优酷",
    "芒果",
    "QQ音乐",
    "网易云",
    "365",
    "京东",
    "88VIP",
)
# Historical import retained; all POST shops use a domestic list.
KKAM_KEYWORDS = XMANG_KEYWORDS
# Keep the existing HTML search breadth independent from the JSON shops.
HTML_CARD_KEYWORDS = (
    "GPT",
    "Claude",
    "Gemini",
    "音乐",
    "VPS",
    *XMANG_KEYWORDS[:10],
    "115网盘",
    "百度文库",
    "金山文档",
    "Copilot",
    "Midjourney",
    "Perplexity",
)
DOMESTIC_KEYWORDS = (*XMANG_KEYWORDS, *EXTRA_KEYWORDS)
POST_KEYWORDS = {
    url: DOMESTIC_KEYWORDS if key in DOMESTIC_POST_HOSTS else XMANG_KEYWORDS
    for key, url in KKAM_URLS.items()
}
# Diagnostics use only public product terms, never arbitrary titles, IDs or credentials.
KKAM_TERMS = (
    XMANG_KEYWORDS
    + AI_CARD_KEYWORDS
    + (
        "腾讯音乐",
        "B站",
        "Office",
        "Google",
        "VIP",
        "Plus",
        "Pro",
        "Max",
        "月卡",
        "季卡",
        "年卡",
        "直充",
        "卡密",
        "白金",
        "钻石",
        "连续包月",
        "积分",
        "生图",
        "基础课",
    )
)
DIY_URLS = {f"https://{host}{DIY_PATH}": key for key, host in DIY_HOSTS.items()}
# Sinan's public snapshot is ~20MB; only its fx/models sections are parsed.
MAX_RESPONSE_BYTES = 32 * 1024 * 1024
RETRY_DELAYS = (5, 20, 60, None)


def _kkam_form(keyword):
    return {"NowPage": "1", "EveryPage": "20", "keyWord": keyword}


def _diy_signature(key, epoch):
    # JavaScript Math.round uses half-up rounding for positive Unix timestamps.
    stamp = str(int(epoch + 0.5))
    if len(stamp) != 10:
        raise PublicListingsUnavailable("diy_clock_invalid")

    def digest(value):
        return md5(value.encode(), usedforsecurity=False).hexdigest()

    return digest(digest(digest("front" + key) + stamp)) + stamp


def _diy_time():
    return time.time()


def _diy_query(keyword):
    return {
        "keyword": keyword,
        "sort_type": 1,
        "sort": "",
        "page": 1,
        "limit": 12,
        "pcategory_id": "",
        "category_id": "",
        "gcategory_id": "",
    }


def card_terms(key):
    if key == "dujiao_next" or AI_CARD_HOSTS.get(key) in DOMESTIC_CANDIDATES:
        return XMANG_KEYWORDS
    return AI_CARD_KEYWORDS


_YOUKU_OFFICIAL = "official_ios_youku"


def _youku_storefront(url):
    # Apple's marketing slug can change. Only the same HTTPS CN App Store
    # listing, never a different product, storefront, or arbitrary redirect.
    target = urlsplit(url)
    if (
        target.scheme != "https"
        or target.netloc != "apps.apple.com"
        or target.query
        or target.fragment
    ):
        return False
    match = re.fullmatch(r"/cn/app/(?:(?P<slug>[^/]+)/)?id336141475/?", target.path)
    return bool(
        match
        and (not match["slug"] or re.fullmatch(r"[\w-]{1,160}", unquote(match["slug"])))
    )


class Adapter:
    attempts_per_read = len(RETRY_DELAYS)
    _domains_guard = Lock()
    _domain_locks: ClassVar[dict[str | None, Lock]] = {}
    last: ClassVar[dict[str | None, tuple[float, int]]] = {}

    def __init__(self, client, clock=time.monotonic, sleep=time.sleep, *, guest=False):
        self.client, self.clock, self.sleep = client, clock, sleep
        self.guest = guest
        self.probe = False
        # Guardrail: at least five seconds between requests to one site.
        self.interval = 5
        self.remaining = 50
        self._budget_lock = Lock()

    def _wait_for_domain(self, domain):
        with self._domains_guard:
            lock = self._domain_locks.get(domain)
            if lock is None:
                lock = self._domain_locks[domain] = Lock()
        while True:
            with lock:
                now = self.clock()
                previous = self.last.get(domain)
                wait = (
                    previous[0] + max(previous[1], self.interval) - now
                    if previous is not None
                    else 0
                )
                if wait <= 1e-9:
                    self.last[domain] = now, self.interval
                    return
            # Another waiter may start first while we sleep. Recheck rather than
            # reserving slots that could collapse into a burst after a late wake.
            self.sleep(wait)

    def _read_response(self, request):
        with closing(
            self.client.send(request, stream=True, follow_redirects=False, auth=None)
        ) as response:
            response.raise_for_status()
            # Keep the limit on decoded bytes as well as wire bytes. Request an
            # identity response and reject unexpected encodings before decoding.
            if response.headers.get(
                "content-encoding", "identity"
            ).strip().lower() not in (
                "",
                "identity",
            ):
                raise ValueError("Unsupported collector response encoding")
            # Candidate pages are bounded keyword results, not a bulk export.
            limit = (
                min(MAX_RESPONSE_BYTES, 512 * 1024)
                if request.url.host in AI_CARD_KEYS
                else MAX_RESPONSE_BYTES
            )
            length = response.headers.get("content-length", "")
            if length.isascii() and length.isdecimal() and int(length) > limit:
                raise ValueError("Collector response too large")
            body = bytearray()
            for chunk in response.iter_bytes():
                if len(body) + len(chunk) > limit:
                    raise ValueError("Collector response too large")
                body.extend(chunk)
            return httpx.Response(
                response.status_code,
                headers=response.headers,
                content=bytes(body),
                request=response.request,
                extensions=response.extensions,
                default_encoding=response.default_encoding,
            )

    def read(
        self,
        url,
        *,
        params=None,
        form=None,
        diy_keyword=None,
        card_keyword=None,
        shop16688=None,
        text=False,
        decimal_json=False,
        storefront=False,
        feed=False,
    ):
        # This data-only search is the sole public POST; never post to a detail/order URL.
        if form is not None and (
            not self.guest
            or url not in KKAM_URLS.values()
            or params is not None
            or form.get("keyWord") not in POST_KEYWORDS[url]
            or form != _kkam_form(form["keyWord"])
        ):
            raise ValueError("Expected a public KKAM guest search")
        sign_key = None
        if url in DIY_URLS or diy_keyword is not None:
            if (
                not self.guest
                or url not in DIY_URLS
                or diy_keyword
                not in (
                    DOMESTIC_KEYWORDS
                    if DIY_URLS[url] in DOMESTIC_GUEST_HOSTS
                    else XMANG_KEYWORDS
                )
                or params is not None
                or form is not None
            ):
                raise ValueError("Expected a public DIY keyword search")
            sign_key = getattr(settings, DIY_URLS[url] + "_sign_key").get_secret_value()
            if not sign_key.strip():
                raise PublicListingsUnavailable("diy_key_unavailable")
            params = _diy_query(diy_keyword)
        json_body = None
        if shop16688 is not None:
            # 16688 hosted shops: one public catalog POST per shop, no
            # account, signature or captcha. The shop code in the body must
            # match the approved shop URL; never post anywhere else.
            key16688 = next(
                (k for k, no in SHOP16688_SHOPS.items() if no == shop16688), None
            )
            if (
                not self.guest
                or key16688 is None
                or url != SHOP16688_URLS[key16688]
                or params is not None
                or form is not None
                or card_keyword is not None
            ):
                raise ValueError("Expected a public 16688 shop catalog")
            json_body = {"shop_no": shop16688}
            url = "https://www.16688.com.cn/shopApi/goods/list"
        parsed = urlsplit(url)
        card = next(
            (
                key
                for key, path in CARD_PATHS.items()
                if path == parsed.path.rstrip("/")
            ),
            None,
        )
        host = (parsed.hostname or "").rstrip(".")
        # Resolve the host before the generic ACG path, which is shared by all stores.
        card = AI_CARD_KEYS.get(host, card)
        html_key = HTML_CARD_KEYS.get(host)
        if html_key is not None and card is None:
            search = html_search(html_key)
            if (
                not self.guest
                or not search
                or url != search[0]
                or not card_keyword
                or card_keyword not in HTML_CARD_KEYWORDS
                or form is not None
                or params is not None
            ):
                raise ValueError("Expected a public HTML keyword search")
            params = {search[2]: card_keyword, "page": 1}
            text = True
        elif card is not None or card_keyword is not None:
            if (
                not self.guest
                or card is None
                or card_keyword not in card_terms(card)
                or form is not None
                or params is not None
            ):
                raise ValueError("Expected a public card keyword search")
            validate_card_url(card, url)
            if card == "dujiao_next" or card in DUJIAO_NEXT_HOSTS:
                params = {"search": card_keyword, "page": 1, "page_size": 20}
            elif card == "acg_faka" or card in ACG_FAKA_HOSTS:
                params = {"keywords": card_keyword, "page": 1, "limit": 20}
            else:
                params = {"search": card_keyword, "page": 1, "limit": 20}
        domain = parsed.hostname
        headers = {
            "User-Agent": "LitePrice/1.0 (public price reader)",
            "Accept": "application/json, text/html, text/csv, text/plain"
            if text
            else "application/json",
            "Accept-Encoding": "identity",
        }
        if storefront:
            # Match the complete pinned URL, not just the hostname. E.g.
            # apple.com has both US and Korean storefronts.
            for key, site in OFFICIAL_SITES.items():
                if url == site.url or (
                    key == _YOUKU_OFFICIAL and _youku_storefront(url)
                ):
                    headers["Accept-Language"] = site.accept_language
                    break
        if feed:
            headers["Accept"] = (
                "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"
            )
        for delay in (None,) if self.probe or feed else RETRY_DELAYS:
            with self._budget_lock:
                if not self.remaining:
                    raise ValueError("Request budget exhausted")
                self.remaining -= 1
            try:
                # Build independently of defaults and earlier Set-Cookie responses.
                self._wait_for_domain(domain)
                if sign_key is not None:
                    headers["Sign"] = _diy_signature(sign_key, _diy_time())
                if json_body is not None:
                    headers["visitor_key"] = "liteprice-public-reader"
                    headers["Referer"] = SHOP16688_URLS[key16688]
                request = httpx.Request(
                    "POST" if form is not None or json_body is not None else "GET",
                    url,
                    params=params,
                    data=form,
                    json=json_body,
                    headers=headers,
                    extensions={"timeout": httpx.Timeout(30).as_dict()},
                )
                response = self._read_response(request)
                if storefront:
                    return response
                if text:
                    return response.text
                return (
                    response.json(parse_float=Decimal)
                    if decimal_json
                    else response.json()
                )
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                # Keep immediate 429 circuit breaking on legacy KKAM/xmang.
                if delay is None or not (
                    500 <= status < 600
                    or (
                        status == 429
                        and (
                            not self.guest
                            or sign_key is not None
                            or card is not None
                            or html_key is not None
                        )
                    )
                ):
                    raise
                retry_after = exc.response.headers.get("retry-after", "")
                if retry_after:
                    # Never retry a throttled feed earlier than requested.
                    limit = 60 if self.guest else 120
                    if (
                        retry_after.isascii()
                        and retry_after.isdecimal()
                        and len(retry_after) <= 3
                        and int(retry_after) <= limit
                    ):
                        delay = max(delay, int(retry_after))
                    elif status == 429:
                        raise
            except httpx.TransportError:
                if delay is None:
                    raise
            self.sleep(delay + random.random())


def items(payload):
    if isinstance(payload, dict):
        payload = payload.get("data", payload.get("items"))
    if isinstance(payload, dict):
        payload = payload.get("items")
    if not isinstance(payload, list) or not payload:
        raise ValueError("Missing public rows")
    return payload


def _aiprice_published(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("updated_at"), str):
        raise TypeError("Missing snapshot publication time")
    stamp = datetime.fromisoformat(payload["updated_at"])
    if not stamp.tzinfo or stamp.timestamp() < 1:
        raise ValueError("Invalid snapshot publication time")
    return stamp


def _aiprice_now():
    return datetime.now(UTC)


def _aiprice_feeds(adapter, urls, official_url, params, quality):
    # Preserve the all-or-nothing write. A sibling that was not committed or
    # not attempted has unknown match/inventory counts, not zero fresh quotes.
    specs = [("official" if url == official_url else "kawang", url) for url in urls]
    if len({kind for kind, _ in specs}) != len(specs):
        raise ValueError("Ambiguous AIprice feed URLs")
    feeds = {kind: {"state": "not_attempted"} for kind, _ in specs}
    quality.update(feeds=feeds, fetched=0)
    stamps = {}
    batches = {}
    try:
        for kind, url in specs:
            report = feeds[kind]
            report["state"] = "error"
            payload = adapter.read(url, params=params)
            stamps[kind] = _aiprice_published(payload)
            rows = items(payload)
            if payload.get("count", len(rows)) != len(rows):
                raise ValueError("Incomplete snapshot")
            report["fetched"] = len(rows)
            quality["fetched"] += len(rows)
            batches[kind] = list(aiprice(rows, kind == "official"))
            report["state"] = "not_committed"

        # Use one wall-clock observation for both snapshots. Comparing seconds
        # first would accept later publications within the same UTC second.
        observed_at = _aiprice_now()
        for kind, stamp in stamps.items():
            if stamp > observed_at:
                feeds[kind]["state"] = "error"
                raise ValueError("Future snapshot publication time")
    finally:
        # Diagnostics keep their existing whole-second shape, even on failure.
        for kind, stamp in stamps.items():
            feeds[kind]["published_at"] = int(stamp.timestamp())

    records = []
    for kind, batch in batches.items():
        field = "checked_at" if kind == "official" else "source_timestamp"
        for _, row in batch:
            row[field] = feeds[kind]["published_at"]
        records.extend(batch)
    return records


def aiprice(payload, official=False, *, published_at=None):
    rows = items(payload)
    updated = published_at
    if isinstance(payload, dict):
        if payload.get("count", len(rows)) != len(rows):
            raise ValueError("Incomplete snapshot")
        if "updated_at" in payload:
            updated = int(_aiprice_published(payload).timestamp())
    for row in rows:
        name = (
            row.get("plan" if official else "product")
            or row.get("title")
            or row.get("product_name")
            or row.get("product")
            or row.get("product_key")
        )
        if not name:
            raise ValueError("Missing product")
        url = row.get("url") or row.get("source_url") or ""
        link = urlsplit(url)
        slug = (
            link.path.rstrip("/").split("/")[-1]
            if link.scheme == "https"
            and link.netloc.lower() in {"aiprice.club", "www.aiprice.club"}
            else ""
        )
        key = row.get("product_key") or slug or name.lower().replace(" ", "-")
        if official:
            if bare_copilot(name):
                continue  # A tiered slug under a bare brand is not an anchor.
            amount = row.get(
                "cheapest_cny", row.get("price_cny", row.get("lowest_cny"))
            )
            region = row.get("cheapest_region") or row.get("region", "unknown")
            yield (
                "official",
                {
                    "product_key": key,
                    "region": region,
                    "currency": "CNY",
                    "channel": "app_store"
                    if "app store" in region.lower()
                    else "official",
                    "price_minor": rounded(Decimal(str(amount)) * 100),
                    "checked_at": updated,
                },
            )
        else:
            sensitive = key in {
                "phone-verification",
                "kyc",
                "gmail",
                "outlook",
                "icloud",
                "apple-id",
                "telegram",
                "paypal",
                "tiktok",
                "x",
                "vcc",
                "gpt-free",
                "claude-free",
                "grok-free",
            }
            yield (
                "quote",
                dict(
                    row,
                    title=name,
                    product_key=key,
                    source_url=url,
                    source_timestamp=updated,
                    # This feed aggregates storefront lows, not an official plan
                    # or a verified delivery method, even if a row claims either.
                    price_type="guest_display",
                    delivery="unknown",
                    credential=sensitive or bool(row.get("credential")),
                    price_cents=rounded(Decimal(str(row["lowest_cny"])) * 100),
                ),
            )


def official_models(payload, models_dev):
    if models_dev:
        pairs = (
            (model_id, model["cost"].get("input"))
            for provider in payload.values()
            for model_id, model in provider.get("models", {}).items()
            if provider["id"] in ("openai", "anthropic", "google", "deepseek", "xai")
            if isinstance(model, dict) and isinstance(model.get("cost"), dict)
        )
    else:
        pairs = (
            (k, Decimal(str(m["input_cost_per_token"])) * 1000000)
            for k, m in payload.items()
            if isinstance(m, dict)
            and m.get("input_cost_per_token") is not None
            and m.get("litellm_provider")
            in ("openai", "anthropic", "gemini", "deepseek", "xai")
        )
    for key, value in pairs:
        if value is None:
            continue
        rate = Decimal(str(value))
        if rate < 0:
            continue
        yield (
            "official",
            {
                "product_key": key,
                "region": "global",
                "channel": "api",
                "currency": "USD",
                "input_per_m": rate,
                "price_minor": rounded(rate * 100),
            },
        )


def relay_prices(status, pricing, sub=False):
    info = status.get("data", status)
    if not isinstance(info, dict):
        info = status
    recharge = (
        catalogs.positive_rate(info.get("recharge_price"))
        or catalogs.positive_rate(info.get("price"))
        or Decimal("7.3")
    )
    groups = pricing.get("group_ratio") or {"default": 1}
    for row in items(pricing):
        if not isinstance(row, dict) or row.get("quota_type", 0) not in (0, "0"):
            continue
        model = row.get("model_key" if sub else "model_name") or row.get("model")
        if (
            not isinstance(model, str)
            or not model.strip()
            or not catalogs.positive_rate(row.get("model_ratio"))
        ):
            continue
        enabled = row.get("enable_groups") or [row.get("group_name", "default")]
        completion = catalogs.positive_rate(
            row.get("completion_ratio", 1), allow_zero=True
        )
        if not isinstance(enabled, list) or completion is None:
            continue
        for group in enabled:
            if not isinstance(group, str) or not group.strip():
                continue
            ratio = catalogs.positive_rate(
                row.get("group_ratio", groups.get(group)), allow_zero=True
            )
            if ratio is None:
                continue
            values = {
                "recharge_price": catalogs.positive_rate(row.get("recharge_price"))
                or recharge,
                "group_ratio": ratio,
                "model_ratio": row["model_ratio"],
                "completion_ratio": completion,
                "cache_ratio": catalogs.positive_rate(
                    row.get("cache_ratio"), allow_zero=True
                ),
                "sponsored": bool(row.get("sponsored")),
                "self_operated": bool(row.get("self_operated")),
            }
            result = relay(
                **values,
                mainstream=model.lower().startswith(
                    ("gpt", "claude", "gemini", "deepseek", "o1", "o3", "o4")
                ),
            )
            yield (
                "relay",
                dict(
                    **values,
                    **vars(result),
                    model_key=model,
                    group_name=group,
                    availability=catalogs.positive_rate(
                        row.get("availability"), allow_zero=True
                    ),
                ),
            )


def _new_api(adapter, urls, params):
    # Pricing is the only required endpoint. Fetch it first, so a failed
    # pricing request does not spend extra budget on optional metadata.
    status_url, pricing_url = urls
    pricing = adapter.read(pricing_url, params=params, decimal_json=True)
    status = {}
    try:
        payload = adapter.read(status_url, params=params, decimal_json=True)
        if isinstance(payload, dict) and payload.get("success") is not False:
            status = payload
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (401, 403, 429):
            raise
        # Missing status (404/405), redirects, or bounded upstream failures.
    except (httpx.TransportError, ValueError):
        pass  # Some deployments serve the SPA instead of status JSON.
    return list(relay_prices(status, pricing))


def _budgeted(adapter, terms, quality):
    # A retry storm on earlier terms must not discard successful searches.
    for i, keyword in enumerate(terms):
        if adapter.remaining < adapter.attempts_per_read:
            if quality is not None:
                quality["skipped_keywords"] = len(terms) - i
            return
        yield keyword


def _kkam(adapter, key, url, quality):
    endpoint = KKAM_URLS[key]
    if url.rstrip("/") not in (endpoint, "https://" + GUEST_HOSTS[key]):
        raise ValueError("Unexpected KKAM guest URL")

    # One budget across all searches, including transport and server retries.
    adapter.remaining = min(adapter.remaining, 25)
    entries = {}
    domestic = key in DOMESTIC_POST_HOSTS
    keywords = ("爱奇艺",) if domestic and adapter.probe else POST_KEYWORDS[endpoint]
    for keyword in _budgeted(adapter, keywords, quality):
        response = adapter.read(
            endpoint,
            form=_kkam_form(keyword),
            storefront=True,
        )
        try:
            if domestic:
                # Never interpret an HTML login response or an unrelated catalog
                # as verified public results from a new shop.
                payload = response.json()
                if not isinstance(payload, dict) or "goodsList" not in payload:
                    raise PublicListingsUnavailable("json_no_list")
                page = payload["goodsList"]
                if page is not None and (not isinstance(page, list) or len(page) > 20):
                    raise PublicListingsUnavailable("unfiltered_card_page")
            for entry in listings("kkam", response.text):
                if domestic and not matches_term(keyword, entry["title"]):
                    raise PublicListingsUnavailable("unfiltered_card_page")
                if entry.get("id") not in (None, ""):
                    entries.setdefault(str(entry["id"]), entry)
        except PublicListingsUnavailable as exc:
            exc.describe(response)
            raise

    records = list(membership_rows(key, entries.values(), endpoint))
    if quality is not None:
        matched = {row["raw_id"] for _, row in records}
        terms = Counter()
        for gid, entry in entries.items():
            if gid not in matched:
                title = entry["title"].casefold()
                terms.update(term for term in KKAM_TERMS if term.casefold() in title)
        quality.update(
            fetched=len(entries),
            unmatched_top=[
                {"term": term, "count": count} for term, count in terms.most_common(10)
            ],
        )
    return _guest_results(records, domestic and adapter.probe)


def _guest_results(records, require_public):
    if not records or (
        require_public
        and not any(
            row.get("source_url") and not row.get("credential") for _, row in records
        )
    ):
        raise PublicListingsUnavailable("no_matching_products")
    return records


def _diy(adapter, key, urls, quality):
    if len(urls) != 1 or DIY_URLS.get(urls[0]) != key:
        raise ValueError("Unexpected DIY guest search URL")
    endpoint = urls[0]
    entries = {}
    domestic = key in DOMESTIC_GUEST_HOSTS
    terms = DOMESTIC_KEYWORDS if domestic else XMANG_KEYWORDS
    if domestic and adapter.probe:
        terms = ("爱奇艺",)
    for keyword in _budgeted(adapter, terms, quality):
        response = adapter.read(endpoint, diy_keyword=keyword, storefront=True)
        try:
            envelope = response.json()
        except ValueError as exc:
            raise PublicListingsUnavailable("diy_invalid_response") from exc
        if not isinstance(envelope, dict) or envelope.get("code") != 200:
            raise PublicListingsUnavailable("diy_request_rejected")
        data = envelope.get("data")
        if not isinstance(data, dict) or not isinstance(data.get("list"), list):
            raise PublicListingsUnavailable("diy_invalid_response")
        if domestic and len(data["list"]) > 12:
            raise PublicListingsUnavailable("unfiltered_card_page")
        for entry in listings(key, response.text):
            if domestic and not matches_term(keyword, entry["title"]):
                raise PublicListingsUnavailable("unfiltered_card_page")
            gid = entry.get("id")
            if (
                type(gid) in (int, str)
                and str(gid).isascii()
                and str(gid).isdecimal()
                and 0 < len(str(gid)) <= 19
            ):
                entries.setdefault(str(gid), entry)
    if quality is not None:
        quality["fetched"] = len(entries)
    records = list(membership_rows(key, entries.values(), endpoint))
    return _guest_results(records, domestic and adapter.probe)


def collect(key, urls, client, official_url="", *, quality=None, probe=False):
    adapter = Adapter(client, guest=key in GUEST_SOURCES)
    adapter.probe = probe
    if key in OFFICIAL_SITES:
        if urls != [OFFICIAL_SITES[key].url]:
            raise ValueError("Unexpected official subscription page")
        # The US Gemini page redirects without its canonical language parameter.
        params = {"hl": "en"} if key == "official_google" else None
        try:
            response = adapter.read(urls[0], text=True, params=params, storefront=True)
        except httpx.HTTPStatusError as exc:
            if key != _YOUKU_OFFICIAL or exc.response.status_code != 301:
                raise
            location = exc.response.headers.get("Location")
            if not location:
                raise
            try:
                redirected = urljoin(urls[0], location)
                allowed = redirected != urls[0] and _youku_storefront(redirected)
            except ValueError:
                allowed = False
            if not allowed:
                raise
            # One explicit hop. Reuse the normal Host rate limit, request budget,
            # locale, no-credential request, and bounded body parser.
            response = adapter.read(redirected, text=True, storefront=True)
        evidence = USPageShape() if key in US_DIAGNOSTIC_SOURCES else None
        rows = list(catalogs.official_plans(key, response.text, evidence=evidence))
        if not rows:
            exc = PublicListingsUnavailable("no_matching_official_plans")
            exc.describe(response)
            if evidence is not None:
                exc.summary += " " + evidence.summary()
            raise exc
        return rows
    if key in HTML_CARD_HOSTS:
        return card_catalogs.collect_html(
            adapter, key, urls, HTML_CARD_KEYWORDS, quality
        )
    if key in SHOP16688_SHOPS:
        return card_catalogs.collect_shop16688(adapter, key, urls, quality)
    if key in AI_CARD_HOSTS:
        terms = card_terms(key)
        return card_catalogs.collect_ai(
            adapter, key, urls, terms[:1] if probe else terms, quality
        )
    if key in CARD_PATHS:
        terms = card_terms(key)
        return card_catalogs.collect(adapter, key, urls, terms, quality)
    params = settings.collector_params.get(key, {})
    if key in life_deals.LIFE_URLS:
        return life_deals.collect(adapter, key, urls, quality)
    protocol = relay_protocol(key)
    if protocol == "new_api":
        return _new_api(adapter, urls, params)
    if protocol == "sub2api":
        data = adapter.read(urls[0], params=params, decimal_json=True)
        if urls[0].endswith(TRANSIT_PATH) or "schema_version" in data:
            return list(catalogs.transit_snapshot(data))
        return list(relay_prices(data, data, True))
    if key == "zivv":
        return list(catalogs.zivv(adapter.read(urls[0], decimal_json=True)))
    if key == "onehop":
        query = {"locale": "zh-Hans", "limit": 100}
        return list(
            catalogs.onehop(adapter.read(urls[0], params=query, decimal_json=True))
        )
    if key == "frankfurter":
        return list(
            catalogs.frankfurter(
                adapter.read(
                    urls[0],
                    params={"base": "USD", "symbols": "CNY,KRW"},
                    decimal_json=True,
                )
            )
        )
    if key == "steam":
        rows = []
        appids = list(catalogs.GAMES)
        for i in range(0, len(appids), 50):
            chunk = appids[i : i + 50]
            q = {
                **params,
                "appids": ",".join(chunk),
                "cc": "cn",
                "filters": "price_overview",
            }
            rows.extend(catalogs.steam(adapter.read(urls[0], params=q), urls[0]))
        return rows
    if key == "gog":
        q = {
            **params,
            "ids": ",".join(catalogs.GOG_GAMES),
            "countryCode": "CN",
            "currency": "CNY",
        }
        return list(catalogs.gog(adapter.read(urls[0], params=q), urls[0]))
    if key == "porkbun":
        return list(catalogs.porkbun(adapter.read(urls[0], decimal_json=True)))
    if key == "dnsimple":
        return list(
            catalogs.dnsimple(adapter.read(urls[0], params=params, text=True), urls[0])
        )
    if key == "namecom":
        return list(
            catalogs.namecom(adapter.read(urls[0], params=params, text=True), urls[0])
        )
    if key == "shadeform":
        return list(
            catalogs.shadeform(
                adapter.read(urls[0], params=params, decimal_json=True), urls[0]
            )
        )
    if key == "vast_ai":
        q = {
            **params,
            "q": json.dumps(
                {
                    "verified": {"eq": True},
                    "rentable": {"eq": True},
                    "rented": {"eq": False},
                    "num_gpus": {"eq": 1},
                    "limit": 200,
                }
            ),
        }
        return list(
            catalogs.vast_ai(
                adapter.read(urls[0], params=q, decimal_json=True), urls[0]
            )
        )
    if key == "vultr":
        return list(
            catalogs.vultr(
                adapter.read(urls[0], params=params, decimal_json=True), urls[0]
            )
        )
    if key == "linode":
        return list(
            catalogs.linode(
                adapter.read(urls[0], params=params, decimal_json=True), urls[0]
            )
        )
    if key == "aws_lightsail":
        return list(
            catalogs.aws_lightsail(
                adapter.read(urls[0], params=params, decimal_json=True), urls[0]
            )
        )
    if key == "ovh_vps":
        q = {**params, "ovhSubsidiary": "US"}
        return list(
            catalogs.ovh_vps(
                adapter.read(urls[0], params=q, decimal_json=True), urls[0]
            )
        )
    if key == "tokenprice":
        return list(catalogs.tokenprice(adapter.read(urls[0], text=True), quality))
    if key == "cheapshark":
        # Never carry a stale per-game filter or page number into the top deals page.
        query = {"storeID": "1", "pageSize": 60, "sortBy": "DealRating"}
        payload = adapter.read(urls[0], params=query)
        return list(catalogs.cheapshark(payload, urls[0], quality=quality))
    if key in DIY_HOSTS:
        return _diy(adapter, key, urls, quality)
    if key in KKAM_URLS:
        return _kkam(adapter, key, urls[0], quality)
    if key in GUEST_HOSTS:
        response = adapter.read(urls[0], params=params, text=True, storefront=True)
        try:
            rows = list(memberships(key, response.text, urls[0]))
            if not rows:
                raise PublicListingsUnavailable("no_matching_products")
            return rows
        except PublicListingsUnavailable as exc:
            exc.describe(response)
            raise
    if key in VALIDATORS:
        return list(
            catalogs.validation(adapter.read(urls[0], params=params, text=True))
        )
    if key == "sinan":
        return list(catalogs.sinan(adapter.read(urls[0], params=params, text=True)))
    if key in ("mofcloud", "united_compute"):
        return list(
            catalogs.compute(adapter.read(urls[0], params=params, text=True), urls[0])
        )
    if key in ("otter", "aiapiprice"):
        records = []
        for url in urls:
            records.extend(
                catalogs.subscription(adapter.read(url, params=params, text=True), url)
            )
        return records
    if key == "real_api_pricing":
        return list(
            catalogs.real_api_pricing(
                adapter.read(urls[0], params=params, text=True), urls[0]
            )
        )
    if key == "genai_prices":
        return list(
            catalogs.genai_prices(
                adapter.read(urls[0], params=params, decimal_json=True)
            )
        )
    if key == "aiprice":
        return _aiprice_feeds(
            adapter, urls, official_url, params, quality if quality is not None else {}
        )
    payloads = [
        adapter.read(
            url,
            params=params,
            decimal_json=key in ("openrouter", "litellm", "models_dev"),
        )
        for url in urls
    ]
    if key == "openrouter":
        return list(catalogs.openrouter(payloads[0]))
    if key in ("litellm", "models_dev"):
        return list(official_models(payloads[0], key == "models_dev"))
    raise ValueError("Unknown source")
