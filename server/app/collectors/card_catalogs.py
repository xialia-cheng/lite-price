"""Opt-in, anonymous first-page searches; no accounts, checkout or SKU detail calls."""

import re
import unicodedata
from decimal import Decimal
from urllib.parse import quote, urlsplit

from app.catalog.registry import (
    ACG_FAKA_HOSTS,
    DUJIAO_NEXT_HOSTS,
    IKUNLOVE_HOSTS,
    PUBLIC_PRODUCTS_HOSTS,
    SHOP16688_SHOPS,
    SHOP16688_URLS,
    html_search,
    validate_card_url,
)
from app.normalize.ai_review import normalize_title, safe_title
from app.normalize.card_terms import card_duration
from app.normalize.title_risk import has_credential_title

from .catalogs import public_link
from .membership import (
    MONEY,
    VOID_TAGS,
    PublicListingsUnavailable,
    Storefront,
    membership_rows,
)


def matches_keyword(keyword, title):
    needle = normalize_title(keyword)
    compact = normalize_title(title)
    aliases = {
        "哔哩哔哩": ("b站", "bilibili"),
        "百度网盘": ("百度云盘",),
        "阿里云盘": ("阿里网盘",),
    }
    return bool(needle) and any(
        word in compact for word in (needle, *aliases.get(needle, ()))
    )


def _id(value):
    return type(value) in (int, str) and re.fullmatch(r"[1-9][0-9]{0,18}", str(value))


def _public(row):
    return (
        isinstance(row, dict)
        and not row.get("login_required")
        and not row.get("vip_only")
        and row.get("currency", "CNY") == "CNY"
        and row.get("currency_code", "CNY") == "CNY"
        and _id(row.get("id"))
    )


def _label(value):
    # Use the Chinese public storefront, not every translation concatenated.
    if isinstance(value, dict):
        value = (
            value.get("zh-CN")
            or value.get("zh-cn")
            or value.get("zh")
            or value.get("zh_CN")
        )
    return value.strip() if isinstance(value, str) else ""


def _spec(spec):
    if not spec or not isinstance(spec, dict):
        return _label(spec)
    if label := _label(spec):
        return label
    # Some deployments return e.g. {"时长": "月卡", "方式": "直充"}.
    parts = [_label(item) for item in spec.values()]
    return " ".join(parts) if all(parts) else ""


def _dujiao(product):
    if (
        product.get("purchase_type") != "guest"
        or str(product.get("min_purchase_quantity")) not in {"0", "1"}
        or not (title := _label(product.get("title")))
    ):
        return
    slug = product.get("slug")
    if not isinstance(slug, str) or not re.fullmatch(r"[\w-]{1,160}", slug):
        return
    skus = product.get("skus", [])
    if not isinstance(skus, list):
        return
    # Never use the headline/from price in place of an inactive or missing SKU.
    for item in skus or [product]:
        uid = str(product["id"])
        spec = ""
        if skus:
            if (
                not _public(item)
                or not _guest_cny(item, assume_cny=True)
                or item.get("is_active") is not True
            ):
                continue
            uid += ":" + str(item["id"])
            spec = _spec(item.get("spec_values"))
            if not spec and (item.get("spec_values") or len(skus) > 1):
                continue
        state = item.get("stock_status")
        if (
            product.get("is_sold_out") is True
            or product.get("stock_status") == "out_of_stock"
            or item.get("is_sold_out") is True
            or state == "out_of_stock"
        ):
            stock = "out_of_stock"
        elif state in ("in_stock", "low_stock", "unlimited"):
            stock = "in_stock"
        else:
            stock = "unknown"
        yield {
            "id": uid,
            "title": f"{title} {spec}".strip(),
            "price": item.get("price_amount"),
            "stock": stock,
            "url": "/products/" + quote(slug, safe=""),
        }


def _acg(product):
    if (
        str(product.get("status")) != "1"
        or str(product.get("hide", 0)) != "0"
        or not (title := _label(product.get("name")))
    ):
        return
    # The public stock band is sufficient. Do not infer hidden quantities.
    state = str(product.get("stock_state"))
    stock = "unknown"
    if state == "0":
        stock = "out_of_stock"
    elif state in {"1", "2", "3", "4"}:
        stock = "in_stock"
    elif str(product.get("inventory_hidden", 0)) == "0":
        count = str(product.get("stock"))
        if re.fullmatch(r"[0-9]{1,12}", count):
            stock = "in_stock" if int(count) else "out_of_stock"
    yield {
        "id": str(product["id"]),
        "title": title,
        "price": product.get("price"),  # never user_price or wholesale
        "stock": stock,
        "url": f"/item/{product['id']}",
    }


def entries(key, payload):
    field, code, parse = (
        ("status_code", 0, _dujiao) if key == "dujiao_next" else ("code", 200, _acg)
    )
    if (
        not isinstance(payload, dict)
        or type(payload.get(field)) is not int
        or payload[field] != code
        or payload.get("currency", "CNY") != "CNY"
        or payload.get("currency_code", "CNY") != "CNY"
        or not isinstance(payload.get("data"), list)
        or len(payload["data"]) > 20
    ):
        raise PublicListingsUnavailable("invalid_card_page")
    for product in payload["data"]:
        if not _public(product):
            continue
        for entry in parse(product):
            if not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,8})?", str(entry["price"])):
                continue
            title = "".join(
                unicodedata.normalize("NFKC", entry["title"]).casefold().split()
            )
            if len(title) > 256 or re.search(
                r"公告|注意事项|教程|广告|登录|会员价|美元|usd|\$|<|>", title
            ):
                continue
            if re.search(r"售罄|缺货|无货", title):
                entry["stock"] = "out_of_stock"
            # 'delivery_way' and 'fulfillment_type' mean auto/manual fulfillment,
            # not necessarily redemption codes or direct top-ups.
            direct = bool(re.search("直充|直冲|代充", title))
            cdk = bool(re.search("卡密|兑换码|激活码|cdk", title))
            if direct != cdk:
                entry["delivery"] = "direct" if direct else "cdk"
            entry["duration_days"] = card_duration(title)
            yield entry


def collect(adapter, key, urls, keywords, quality):
    if len(urls) != 1:
        raise ValueError("Expected one public card search URL")
    endpoint = urls[0]
    host = validate_card_url(key, endpoint)
    unique = {}
    for index, keyword in enumerate(keywords):
        if adapter.remaining < adapter.attempts_per_read:
            if quality is not None:
                quality["skipped_keywords"] = len(keywords) - index
            break
        payload = adapter.read(endpoint, card_keyword=keyword, decimal_json=True)
        for entry in entries(key, payload):
            unique.setdefault(entry["id"], entry)
    if quality is not None:
        quality["fetched"] = len(unique)
    records = list(membership_rows(key, unique.values(), endpoint))
    if not records:
        raise PublicListingsUnavailable("no_matching_products")
    for _, row in records:
        row["merchant_key"] = f"{key}:{host}:{row['raw_id']}"
    return records


class _SearchCards(Storefront):
    """Classic Hyper-style anchors and Kami product cards, never navigation links."""

    def handle_starttag(self, tag, attrs):
        if len(self.stack) >= 64:
            raise PublicListingsUnavailable("invalid_card_page")
        fields = dict(attrs)
        classes = (fields.get("class") or "").lower().split()
        if (
            fields.get("data-currency", "CNY") != "CNY"
            or fields.get("data-login-required", "0") not in ("0", "false")
            or fields.get("data-vip-only", "0") not in ("0", "false")
        ):
            attrs = [*attrs, ("hidden", "")]
        if tag == "a" and not self.active() and fields.get("href"):
            attrs = [*attrs, ("class", " ".join([*classes, "product-card"]))]
        super().handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.stack[-1]["price_field"] = bool(
                {"price", "goods-price", "product-price", "sale-price"} & set(classes)
            )
        if tag == "a" and fields.get("href"):
            for item in self.active():
                if item.get("url") != fields["href"]:
                    item["child"] = True  # multiple links: no unique product

    def handle_data(self, data):
        # Some Classic themes place a bare number in <div class=price><b>…</b>¥.
        if any(frame.get("price_field") for frame in self.stack) and re.fullmatch(
            r"[0-9]{1,10}(?:[.][0-9]{1,4})?", data.strip()
        ):
            data = "¥" + data.strip()
        super().handle_data(data)


def _html_entries(template, text, endpoint, keyword):
    if len(text) > 1_000_000 or not text.lstrip("\ufeff \t\r\n").startswith("<"):
        raise PublicListingsUnavailable("invalid_card_page")
    if re.search(
        r"<title[^>]*>\s*(?:登录|验证码|安全验证|just a moment|access denied|sign in)"
        r"|cf-chl-|g-recaptcha|请先登录|请完成安全验证",
        text,
        re.IGNORECASE,
    ):
        raise PublicListingsUnavailable("access_restricted")
    parser = _SearchCards()
    parser.feed(text)
    parser.close()
    if not parser.rows and re.search(
        r"暂无商品|没有找到|暂无搜索结果|未找到|no results", text, re.IGNORECASE
    ):
        return
    # A client-side filter over a complete catalog isn't a search API.
    if not parser.rows or len(parser.rows) > 50:
        raise PublicListingsUnavailable("invalid_card_page")
    matched = False
    for item in parser.rows:
        title = item["title"]
        compact = "".join(title.casefold().split())
        if not matches_keyword(keyword, compact):
            continue
        matched = True
        visible = [a or b for a, b in MONEY.findall(title)]
        if (
            len(title) > 256
            or has_credential_title(compact)
            or re.search(
                r"公告|注意事项|教程|广告|登录|批发|起售|起步|起购|元起|联系|密码|微信"
                r"|@|https?:|1[3-9][0-9]{9}|[<>]|港币|日元|欧元|€|hkd|jpy|eur"
                r"|\d,\d|¥[0-9.]+(?:[-~至起]|[.][.])",
                compact,
            )
            or not re.fullmatch(r"[0-9]{1,10}(?:[.][0-9]{1,4})?", str(item["price"]))
            or len(visible) > 1
            or (visible and Decimal(visible[0]) != Decimal(str(item["price"])))
        ):
            continue
        href = public_link(endpoint, item.get("url"))
        if not href or "?" in href or "#" in href:
            continue
        path = urlsplit(href).path
        pattern = (
            r"/buy/([1-9][0-9]{0,18})/?"
            if template == "dujiao_classic"
            else r"/(?:products?|items?|goods)/([A-Za-z0-9_-]{1,100})/?"
        )
        link = re.fullmatch(pattern, path)
        if not link:
            continue
        stock = item["stock"]
        if re.search("售罄|缺货|无货|已售完|已售空|售空|soldout", compact):
            stock = "out_of_stock"
        if len(str(stock)) > 12:
            stock = "unknown"
        direct = bool(re.search("直充|直冲|代充", compact))
        cdk = bool(re.search("卡密|兑换码|激活码|cdk", compact))
        # Keep prices and inventory out of the title used for risk checks and AI cache.
        title = re.sub(r"库存\s*[:：]?\s*[0-9]+|有货|现货", " ", MONEY.sub(" ", title))
        yield {
            "id": link[1],
            "url": href,
            "title": " ".join(title.strip(" ¥").split()),
            "price": item["price"],
            "duration_days": card_duration(compact),
            "stock": stock,
            "delivery": "unknown" if direct == cdk else ("direct" if direct else "cdk"),
        }
    if not matched:
        raise PublicListingsUnavailable("unfiltered_card_page")


def collect_html(adapter, key, urls, keywords, quality):
    search = html_search(key)
    if not search or list(urls) != [search[0]]:
        raise ValueError("Expected one approved HTML search URL")
    endpoint, template, _ = search
    unique = {}
    for index, term in enumerate(keywords):
        if adapter.remaining < adapter.attempts_per_read:
            # Keep collected quotes without starting a search we cannot finish.
            if quality is not None:
                quality["skipped_keywords"] = len(keywords) - index
            break
        text = adapter.read(endpoint, card_keyword=term, text=True)
        for entry in _html_entries(template, text, endpoint, term):
            if unique.setdefault(entry["id"], entry) != entry:
                raise PublicListingsUnavailable("ambiguous_card_listing")
    if quality is not None:
        quality["fetched"] = len(unique)
    records = list(membership_rows(key, unique.values(), endpoint))
    if not records:
        raise PublicListingsUnavailable("no_matching_products")
    return records


def _guest_cny(*layers, assume_cny=False):
    """A conflicting flag in an envelope or product is never overridden."""
    has_currency = assume_cny
    for layer in layers:
        if not isinstance(layer, dict):
            return False
        for flag in (
            "authRequired",
            "requiresAuth",
            "auth_required",
            "requires_auth",
            "isLoginRequired",
            "is_login_required",
            "requiresLogin",
            "requireLogin",
            "loginRequired",
            "login_required",
            "requires_login",
            "require_login",
            "memberOnly",
            "member_only",
            "vipOnly",
            "vip_only",
            "isDeleted",
            "is_deleted",
        ):
            if flag in layer and str(layer[flag]).lower() not in ("false", "0"):
                return False
        for flag in ("isPublic", "is_public", "guestAllowed", "guest_allowed"):
            if flag in layer and str(layer[flag]).lower() not in ("true", "1"):
                return False
        if (
            layer.get("purchase_type", "guest") != "guest"
            or layer.get("purchaseType", "guest") != "guest"
        ):
            return False
        for field in ("currency", "currencyCode", "currency_code"):
            if field in layer:
                if layer[field] != "CNY":
                    return False
                has_currency = True
    return has_currency


def _custom_entry(key, row, endpoint):
    # Keep only a stable public product ID and a small set of public fields.
    uid = row.get("id")
    if (
        type(uid) not in (str, int)
        or not str(uid).strip("0")
        or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", str(uid))
    ):
        return None
    if key in IKUNLOVE_HOSTS:
        amount = row.get("priceCents")
        if (
            row.get("isActive") is not True
            or type(amount) is not int
            or not 0 < amount < 10**12
        ):
            return None
        price = Decimal(amount) / 100
        title = _label(row.get("title"))
        stock = row.get("stockCount")
    else:
        # publicProductsApi guest prices are yuan; never use a member price.
        if row.get("active", True) is not True or row.get("status", "active") not in (
            "active",
            1,
            "1",
        ):
            return None
        title = _label(row.get("name") or row.get("title"))
        price = row.get("price")
        stock = row.get("stock")
    # A public shop root is preferable to a speculative checkout or guide URL.
    href = row.get("url") or "/"
    if not isinstance(href, str) or not re.fullmatch(
        r"/(?:(?:products?|items?|goods)/[A-Za-z0-9_-]{1,100}/?)?",
        href.removeprefix("https://" + urlsplit(endpoint).netloc),
    ):
        return None
    return {"id": str(uid), "title": title, "price": price, "stock": stock, "url": href}


def _candidates(key, payload, endpoint):
    if not isinstance(payload, dict) or payload.get("success", True) is not True:
        raise PublicListingsUnavailable("invalid_card_page")
    data = payload.get("data")
    layers = [payload]
    acg = key in ACG_FAKA_HOSTS
    dujiao = key in DUJIAO_NEXT_HOSTS
    if dujiao:
        if type(payload.get("status_code")) is not int or payload["status_code"] != 0:
            raise PublicListingsUnavailable("invalid_card_page")
        rows = data
    elif acg:
        if type(payload.get("code")) is not int or payload["code"] != 200:
            raise PublicListingsUnavailable("invalid_card_page")
        rows = data
    elif key in IKUNLOVE_HOSTS:
        if payload.get("success") is not True or not isinstance(data, dict):
            raise PublicListingsUnavailable("invalid_card_page")
        layers.append(data)
        rows = data.get("products")
    elif key in PUBLIC_PRODUCTS_HOSTS:
        if type(payload.get("code", 200)) is not int or payload.get(
            "code", 200
        ) not in (0, 200):
            raise PublicListingsUnavailable("invalid_card_page")
        if isinstance(data, dict):
            layers.append(data)
            rows = data.get("products")
        else:
            rows = payload.get("products", data)
    else:
        raise PublicListingsUnavailable("invalid_card_page")
    if not isinstance(rows, list) or len(rows) > 20:
        raise PublicListingsUnavailable("invalid_card_page")
    for row in rows:
        if not isinstance(row, dict):
            raise PublicListingsUnavailable("invalid_card_page")
        # The curated yuan stores omit currency in their list payloads.
        # Explicit conflicts at any level always take precedence.
        if not _guest_cny(*layers, row, assume_cny=acg or dujiao):
            continue
        if dujiao:
            if _public(row):
                yield from _dujiao(row)
        elif acg:
            if _public(row):
                yield from _acg(row)
        else:
            yield _custom_entry(key, row, endpoint)


def _ai_entries(key, payload, endpoint, keyword):
    for entry in _candidates(key, payload, endpoint):
        if not entry or not entry["title"]:
            continue
        compact = normalize_title(entry["title"])
        if not matches_keyword(keyword, compact):
            # A keyword parameter silently ignored by a catalog is NOT search.
            raise PublicListingsUnavailable("unfiltered_card_page")
        tier_matches = re.findall(
            r"(?<![0-9])(20|100|200|500)美[元刀](?:套餐|档位|官方充值|方案)", compact
        )
        tier_checked = (
            re.sub(
                r"(?<![0-9])(?:20|100|200|500)美[元刀](?:套餐|档位|官方充值|方案)",
                "",
                compact,
            )
            if len(tier_matches) == 1
            else compact
        )
        if (
            not safe_title(entry["title"])
            or re.search(
                r"公告|注意事项|教程|广告|登录|会员价|批发|起售|美元|usd|[$€]|欧元|日元|港币|"
                r"邮箱|密码|接码|成品|合租|售号|租号|密钥|token|cookie|api[-_]?key|"
                r"联络|联系方式|客服|微信|扣扣|私聊|加群",
                tier_checked,
            )
            or not re.fullmatch(r"[0-9]{1,10}(?:[.][0-9]{1,8})?", str(entry["price"]))
            or Decimal(str(entry["price"])) <= 0
            or (
                len(tier_matches) == 1
                and Decimal(str(entry["price"])) < Decimal(tier_matches[0]) * 3
            )
        ):
            continue
        if re.search(r"售罄|缺货|无货|售空", compact):
            entry["stock"] = "out_of_stock"
        if len(str(entry["stock"])) > 16:
            entry["stock"] = "unknown"
        direct = bool(re.search("直充|直冲|代充", compact))
        cdk = bool(re.search("卡密|兑换码|激活码|cdk", compact))
        entry["delivery"] = (
            "unknown" if direct == cdk else ("direct" if direct else "cdk")
        )
        entry["duration_days"] = card_duration(compact)
        yield entry


def collect_ai(adapter, key, urls, keywords, quality):
    if len(urls) != 1 or not keywords:
        raise ValueError("Expected a public AI keyword search")
    endpoint = urls[0]
    validate_card_url(key, endpoint)
    unique = {}
    for index, term in enumerate(keywords):
        if adapter.remaining < adapter.attempts_per_read:
            if quality is not None:
                quality["skipped_keywords"] = len(keywords) - index
            break
        payload = adapter.read(endpoint, card_keyword=term, decimal_json=True)
        # Stage each keyword separately: upstream search also matches
        # descriptions, so one keyword can return titles that do not
        # contain it. Discard only that keyword's batch (including any
        # matching rows staged before the unrelated one) and keep the
        # verified keywords. If every keyword is unfiltered, no records
        # remain and the round still fails below.
        batch = {}
        try:
            for entry in _ai_entries(key, payload, endpoint, term):
                if batch.setdefault(entry["id"], entry) != entry:
                    raise PublicListingsUnavailable("ambiguous_card_listing")
        except PublicListingsUnavailable as exc:
            if exc.code != "unfiltered_card_page":
                raise
            if quality is not None:
                # Record round positions, not seller text or response data.
                quality["unfiltered_keyword_index"] = index + 1
                quality.setdefault("unfiltered_keyword_indexes", []).append(
                    index + 1
                )
            continue
        for entry in batch.values():
            if unique.setdefault(entry["id"], entry) != entry:
                raise PublicListingsUnavailable("ambiguous_card_listing")
    if quality is not None:
        quality["fetched"] = len(unique)
    records = list(membership_rows(key, unique.values(), endpoint))
    if quality is not None:
        # Distinguish local listing rules from the downstream SPU matcher.
        quality["normalization_candidates"] = len(records)
    if not records:
        raise PublicListingsUnavailable("no_matching_products")
    return records


# 16688 hosted shops expose the whole catalog in one public POST (no
# server-side keyword search), so relevance filtering happens locally with
# the AI card terms plus the product names those shops actually use.
SHOP16688_TERMS = (
    "gpt",
    "claude",
    "gemini",
    "grok",
    "cursor",
    "perplexity",
    "midjourney",
    "notion",
    "codex",
    "antigravity",
    "sora",
    "copilot",
)


def _shop16688_entries(payload):
    if (
        not isinstance(payload, dict)
        or type(payload.get("code")) is not int
        or payload["code"] != 1
        or not isinstance(payload.get("data"), dict)
        or not isinstance(payload["data"].get("list"), list)
        or len(payload["data"]["list"]) > 5000
    ):
        raise PublicListingsUnavailable("invalid_card_page")
    for row in payload["data"]["list"]:
        if not isinstance(row, dict):
            raise PublicListingsUnavailable("invalid_card_page")
        goods_no = row.get("goods_no")
        title = _label(row.get("name"))
        if (
            not isinstance(goods_no, str)
            or not re.fullmatch(r"G[0-9]{1,18}", goods_no)
            or not title
        ):
            continue
        compact = normalize_title(title)
        if not any(term in compact for term in SHOP16688_TERMS):
            continue
        # Same public-listing safety rules as the keyword card shops:
        # credential/成品/接码 titles never enter as guest display prices.
        tier_matches = re.findall(
            r"(?<![0-9])(20|100|200|500)美[元刀](?:套餐|档位|官方充值|方案)", compact
        )
        tier_checked = (
            re.sub(
                r"(?<![0-9])(?:20|100|200|500)美[元刀](?:套餐|档位|官方充值|方案)",
                "",
                compact,
            )
            if len(tier_matches) == 1
            else compact
        )
        if (
            not safe_title(title)
            or re.search(
                r"公告|注意事项|教程|广告|登录|会员价|批发|起售|美元|usd|[$€]|欧元|日元|港币|"
                r"邮箱|密码|接码|成品|合租|售号|租号|密钥|token|cookie|api[-_]?key|"
                r"联络|联系方式|客服|微信|扣扣|私聊|加群",
                tier_checked,
            )
            or not re.fullmatch(r"[0-9]{1,10}(?:[.][0-9]{1,8})?", str(row.get("price")))
            or Decimal(str(row["price"])) <= 0
            or (
                len(tier_matches) == 1
                and Decimal(str(row["price"])) < Decimal(tier_matches[0]) * 3
            )
        ):
            continue
        state = str(row.get("stock_available_status") or "")
        quantity = str(row.get("stock_available_quantity") or "")
        if state == "out" or quantity == "0" or re.search(r"售罄|缺货|无货|售空", compact):
            stock = "out_of_stock"
        elif state in ("high", "normal", "low"):
            stock = "in_stock"
        else:
            stock = "unknown"
        direct = bool(re.search("直充|直冲|代充", compact))
        cdk = bool(re.search("卡密|兑换码|激活码|cdk", compact))
        yield {
            "id": goods_no,
            "title": title,
            "price": row["price"],
            "stock": stock,
            "url": "/goods/" + goods_no,
            "delivery": "unknown" if direct == cdk else ("direct" if direct else "cdk"),
            "duration_days": card_duration(compact),
        }


def collect_shop16688(adapter, key, urls, quality):
    if list(urls) != [SHOP16688_URLS.get(key)]:
        raise ValueError("Expected one approved 16688 shop URL")
    endpoint = urls[0]
    payload = adapter.read(
        endpoint, shop16688=SHOP16688_SHOPS[key], decimal_json=True
    )
    unique = {}
    for entry in _shop16688_entries(payload):
        if unique.setdefault(entry["id"], entry) != entry:
            raise PublicListingsUnavailable("ambiguous_card_listing")
    if quality is not None:
        quality["fetched"] = len(unique)
    records = list(membership_rows(key, unique.values(), endpoint))
    if quality is not None:
        quality["normalization_candidates"] = len(records)
    if not records:
        raise PublicListingsUnavailable("no_matching_products")
    return records
