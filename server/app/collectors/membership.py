"""Read public storefront listings only. No detail-page crawling or order requests."""

import json
import re
import unicodedata
from decimal import Decimal
from html.parser import HTMLParser
from urllib.parse import urlencode

from app.catalog import registry
from app.catalog.registry import CARD_PATHS, DIY_HOSTS, HTML_CARD_HOSTS
from app.normalize.ai_review import normalize_title, safe_title
from app.normalize.card_terms import card_duration, exact_card_key, period
from app.normalize.title_risk import has_credential_title, short_or_trial
from app.pricing.kernel import rounded

from .catalogs import number, public_link, stock

# A match needs a known edition; e.g. Tencent *Music* VIP is not Tencent Video.
BASE_EDITIONS = {
    "iqiyi": ("爱奇艺黄金", "爱奇艺会员", "爱奇艺vip"),
    "tencent-video": ("腾讯视频vip", "腾讯视频会员"),
    "baidu-svip": ("百度网盘超级会员", "百度网盘svip"),
    "bilibili": ("哔哩哔哩大会员", "b站大会员", "bilibili大会员"),
}
# Only KKAM has bindings for all 16 monthly subscriptions. Do not expand
# Quova's official anchors or the other shops by inference.
EDITIONS = {
    **BASE_EDITIONS,
    "baidu-svip": (*BASE_EDITIONS["baidu-svip"], "百度网盘vip升级svip"),
    "chatgpt-plus": ("chatgptplus", "gptplus"),
    "claude-pro": ("claudepro",),
    "cursor-pro": ("cursorpro",),
    "gemini-pro": ("geminipro", "googleaipro"),
    "perplexity-pro": ("perplexitypro",),
    "quark-vip": ("夸克网盘会员", "夸克网盘vip", "夸克会员", "夸克vip"),
    "aliyun-vip": ("阿里云盘会员", "阿里云盘vip"),
    "xunlei-vip": ("迅雷会员", "迅雷vip"),
    "wps-pro": ("wps超级会员pro", "wpspro"),
    "notion-plus": ("notionplus",),
    "microsoft-365": ("microsoft365个人版", "微软365个人版", "office365个人版"),
    "tencent-video": (
        *BASE_EDITIONS["tencent-video"],
        "腾讯视频超级会员",
        "腾讯视频svip",
    ),
    "youku": ("优酷vip", "优酷会员"),
}
KKAM_BARE_GPT = re.compile(r"chatgpt(?:会员|单月|1个?月|30天|月卡|直充|代充|卡密|cdk)*")
KKAM_VARIANT = re.compile(
    r"[两二三四五六七八九十]+个?月|(?:包|[一二两三四五六七八九十0-9])(?:年|季|周)"
    r"|连包|续费包月|自动扣费|联名|联合会员|家庭版|团队版|企业版|pro(?:[+]|plus)|尊享版|代下|解析|升级|补差"
)
ONE_MONTH = re.compile(r"(?<!\d)(?:1个?月|30天)|单月|包月|月卡|首月")
OTHER_TERM = re.compile(
    r"(?:\d{2,}|[2-9])个?月|(?<!\d)(?!30[天日])\d+[天日]|[年季周]卡|半年|季度|年度|连续|自动续|多月|体验|三个月|白金|钻石|超级影视"
    # Keep a genuine "30天 卡密" after whitespace normalization.
    r"|小时|分钟|[单一按][天日次]|次卡|\d+次|(?<!30)[天日]卡"
    r"|[×x*]\d+|\d+[×x*]|(?:[2-9]|\d{2,})(?:份|张)|套装|组合包"
)
MONEY = re.compile(r"[¥￥]\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*元")
CONTAINER = re.compile(
    r"(?:^|\s)(?:goods|product|commodity|item|card|vip|offer)(?:[-_](?:item|card|box|row))?(?:\s|$)"
)


class PublicListingsUnavailable(ValueError):
    """Only diagnostic codes and structural data are safe to persist."""

    def __init__(self, code, detail=None):
        super().__init__(detail or code)
        self.code = code
        self.summary = code

    def describe(self, response):
        mime = response.headers.get("content-type", "").split(";")[0].strip().lower()
        if mime not in {
            "application/json",
            "text/html",
            "text/plain",
            "application/xhtml+xml",
            "text/json",
        }:
            mime = "other"
        self.summary = f"{self.code} HTTP {response.status_code} type={mime} bytes={len(response.content)}"
        if self.code != "access_restricted":
            # Shape only: never persist arbitrary text, HTML attributes or JSON values.
            prefix = response.text.lstrip("\ufeff \t\r\n")[:120]
            tags = re.findall(
                r"<(html|head|body|title|div|span|ul|li|table|tr|article|script|form)\b",
                prefix.lower(),
            )
            shape = (
                " ".join(tags)
                if prefix.startswith("<")
                else re.sub(r"[^{}\[\],:]", "", prefix)
            )
            self.summary += " shape=" + (shape[:120] or "unknown")


SKIP_TAGS = {"style", "script", "del", "s", "template", "noscript", "strike"}
VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
PRODUCT_CLASS = re.compile(
    r"(?:^|[\s_-])(?:goods|product|commodity|offer)(?:[-_](?:item|card|row|box|tile))(?=$|[\s_-])",
    re.IGNORECASE,
)


class Storefront(HTMLParser):
    """Look inside nested wrappers; never combine the prices of multiple products."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.stack = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        parent = self.stack[-1] if self.stack else None
        hidden = bool(
            tag in SKIP_TAGS
            or "hidden" in attrs
            or re.search(
                r"(?:^|\s)(?:hidden|d-none|old-price|original-price|vip-price|member-price)(?:$|\s)",
                attrs.get("class") or "",
                re.IGNORECASE,
            )
            or attrs.get("aria-hidden") == "true"
            or re.search(
                r"(?:display:none|visibility:hidden)",
                (attrs.get("style") or "").replace(" ", "").lower(),
            )
            or (parent and parent["hidden"])
        )
        card = None
        price = first(attrs, ("data-guest-price", "data-sale-price", "data-price"))
        inventory = first(attrs, ("data-stock", "data-inventory", "data-stock-num"))
        if not hidden and (
            tag in {"li", "tr", "article"}
            or (
                price
                and (
                    not self.active()
                    or attrs.get("data-title")
                    or attrs.get("data-goods-id")
                )
            )
            or CONTAINER.search(attrs.get("class") or "")
            or PRODUCT_CLASS.search(attrs.get("class") or "")
        ):
            card = dict(
                text=[],
                price=price,
                stock=inventory,
                id=attrs.get("data-goods-id") or attrs.get("data-id"),
                child=False,
            )
            for parent_card in self.active():
                parent_card["child"] = True
        elif not hidden and self.active():
            container = self.active()[-1]
            for field, value in (("price", price), ("stock", inventory)):
                if value is not None:
                    if container[field] not in (None, value):
                        container["child"] = True
                    container[field] = value
        node = dict(tag=tag, hidden=hidden, card=card)
        self.stack.append(node)
        if not hidden:
            if tag == "a" and attrs.get("href"):
                for candidate in self.active():
                    candidate.setdefault("url", attrs["href"])
            label = first(attrs, ("data-title", "data-name", "data-goods-name"))
            if label:
                self.handle_data(label)
        if tag in VOID_TAGS:
            self.stack.pop()

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def active(self):
        return [frame["card"] for frame in self.stack if frame["card"] is not None]

    def handle_data(self, data):
        if data.strip() and not (self.stack and self.stack[-1]["hidden"]):
            for row in self.active():
                row["text"].append(data.strip())

    def handle_endtag(self, tag):
        i = next(
            (
                i
                for i in range(len(self.stack) - 1, -1, -1)
                if self.stack[i]["tag"] == tag
            ),
            None,
        )
        if i is None:
            return
        while len(self.stack) > i:
            row = self.stack.pop()["card"]
            if row is None or row["child"]:
                continue
            title = unicodedata.normalize("NFKC", " ".join(row["text"]))
            if re.search(
                r"登录后|会员专享价|登录价|登录可见|会员价|美元|USD|\$",
                title,
                re.IGNORECASE,
            ):
                continue
            if row["price"] is None:
                prices = [a or b for a, b in MONEY.findall(title)]
                if len(prices) != 1:
                    continue
                row["price"] = prices[0]
            if row["stock"] is None:
                match = re.search(
                    r"库存\s*[:：]?\s*(\d+)|售罄|缺货|有货|无货|现货", title
                )
                if match:
                    row["stock"] = match[1] or match[0]
            row["title"] = title
            self.rows.append(row)


def cards(text):
    parser = Storefront()
    parser.feed(text)
    parser.close()
    return parser.rows


# Do not assume a logged-in/VIP price is available to the anonymous visitor.
FIELDS = {
    "kbb": (
        ("goods_name", "goodsName", "name"),
        ("tourist_price", "goods_price", "price"),
        ("stock", "inventory", "goods_stock"),
    ),
    "kkam": (
        ("title", "name", "goods_name"),
        ("guest_price", "sale_price", "price"),
        ("stock_num", "stock", "inventory"),
    ),
    "cccsup": (
        ("commodity_name", "name", "title"),
        ("goods_price", "display_price", "retail_price", "price"),
        ("inventory", "card_count", "stock"),
    ),
}


def first(row, keys):
    return next((row[key] for key in keys if row.get(key) not in (None, "")), None)


def _kkam_id(row):
    for field in ("Gid", "GoodsNo"):
        value = row.get(field)
        if type(value) not in (int, str):
            continue
        token = str(value).strip()
        if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", token) and token.strip("0"):
            return token
    return None


def _warranty_days(row):
    # Numeric unit codes (including 0) have no confirmed meaning. Warranty
    # metadata is never evidence of the subscription's billing period.
    unit = str(row.get("WarrantyUnit")).strip().casefold()
    if unit in {"天", "日", "day", "days", "d"}:
        scale = 1
    elif unit in {"小时", "hour", "hours", "h"}:
        scale = 24
    else:
        return None
    try:
        value = number(row.get("WarrantyTime"))
        return int(value / scale) if value <= 36500 * scale else None
    except (ArithmeticError, ValueError):
        return None


def _kkam_listing(row):
    """Normalize a public getGoods row, never using wholesale or account prices."""
    title = row.get("Name")
    uid = _kkam_id(row)
    if not uid or not isinstance(title, str) or not title.strip():
        return None
    compact = "".join(unicodedata.normalize("NFKC", title).casefold().split())
    if (
        str(row.get("IsDelete", 0)).casefold() not in {"0", "false"}
        or row.get("login_required")
        or row.get("vip_only")
        or row.get("currency", "CNY") != "CNY"
        or re.search(r"公告|注意事项|教程|广告|登录后|登录价|会员价|登录可见", compact)
    ):
        return None
    try:
        price = Decimal(str(row.get("SalePrice")))
        if not price.is_finite() or not 0 < price < Decimal("1e16"):
            return None
        if price == 888 and Decimal(str(row.get("FaceValue", -1))) == 0:
            return None
    except (ArithmeticError, ValueError):
        return None

    direct = any(word in compact for word in ("直充", "直冲", "代充"))
    cdk = any(word in compact for word in ("卡密", "兑换码", "激活码", "cdk"))
    credential = has_credential_title(compact)
    return {
        "title": title.strip(),
        "id": uid,
        "price": price,
        "url": None if credential else "/",  # Storefront, not the search POST.
        # In this guest response zero inventory counters and both State values
        # occur on active offers. Only the title supplies a sold-out signal.
        "stock": "out_of_stock"
        if re.search(r"售罄|缺货|无货", compact)
        else "in_stock",
        "delivery": "unknown" if direct == cdk else ("direct" if direct else "cdk"),
        "warranty_days": _warranty_days(row),
        "credential": credential,
    }


def listings(template, text):
    text = text.lstrip("\ufeff \t\r\n")
    if re.search(
        r"<title[^>]*>\s*(?:登录|请登录|验证码|安全验证|just a moment|access denied|sign in)|cf-chl-|g-recaptcha|请先登录|请完成安全验证",
        text,
        re.IGNORECASE,
    ):
        raise PublicListingsUnavailable("access_restricted")
    if text.startswith("<"):
        if not (rows := cards(text)):
            raise PublicListingsUnavailable(
                "html_no_cards", "No public product cards in HTML response"
            )
        yield from rows
        return
    try:
        payload = json.loads(text, parse_float=Decimal)
    except json.JSONDecodeError as exc:
        raise PublicListingsUnavailable("invalid_payload") from exc
    for _ in range(6):
        if not isinstance(payload, dict):
            break
        if template == "kkam" and "goodsList" in payload:
            payload = payload["goodsList"]
            # KKAM uses null instead of [] for searches with no hits.
            if payload is None:
                return
            break
        payload = first(
            payload,
            (
                "data",
                "list",
                "records",
                "goods",
                "commodities",
                "items",
                "rows",
                "goodsList",
                "goods_list",
                "products",
                "productList",
                "result",
            ),
        )
    if not isinstance(payload, list):
        raise PublicListingsUnavailable("json_no_list")
    names, prices, stocks = FIELDS["cccsup" if template in DIY_HOSTS else template]
    for row in payload:
        if not isinstance(row, dict):
            continue
        if template == "kkam" and any(
            field in row
            for field in ("Name", "Gid", "GoodsNo", "SalePrice", "StockPrice")
        ):
            if listing := _kkam_listing(row):
                yield listing
            continue
        name = first(
            row, names + ("goodsName", "goods_name", "title", "commodity_name")
        )
        price = first(
            row,
            (
                "guest_price",
                "tourist_price",
                "guestPrice",
                "touristPrice",
                "salePrice",
                "displayPrice",
            )
            + prices,
        )
        if (
            not isinstance(name, str)
            or row.get("login_required")
            or row.get("vip_only")
        ):
            continue
        if re.search(r"登录后|登录价|会员价|登录可见", name):
            continue
        if not name or price is None or row.get("currency", "CNY") != "CNY":
            continue
        link = first(row, ("url", "link", "goods_url"))
        raw_id = first(row, ("id", "goods_id", "goodsId"))
        inventory = first(
            row, stocks + ("stockNum", "stock_num", "goods_stock", "stock", "inventory")
        )
        if template in DIY_HOSTS:
            if str(row.get("status")) in {"2", "3"}:
                inventory = "out_of_stock"
            if (
                link is None
                and type(raw_id) in (int, str)
                and re.fullmatch(r"[1-9][0-9]{0,18}", str(raw_id))
            ):
                link = "/goods?" + urlencode({"id": raw_id})
        yield dict(
            title=" ".join(
                str(x)
                for x in (
                    name,
                    row.get("spec"),
                    row.get("subtitle"),
                    row.get("remark"),
                    row.get("coupon_note"),
                    row.get("description"),
                )
                if x
            ),
            price=price,
            stock=inventory,
            id=raw_id,
            url=link if isinstance(link, str) else None,
            delivery=row.get("delivery"),
            duration_days=row.get("duration_days"),
        )


def memberships(key, text, url):
    entries = cards(text) if key == "quova" else listings(key.split("_")[0], text)
    yield from membership_rows(key, entries, url)


# Annual shopping offers must state one year and exactly one recognizable
# subscription. A coupon, renewal bundle, trial, or monthly price is not it.
_ANNUAL = re.compile(
    r"(?:(?:账号)?直充|卡密)?(京东plus|(?:淘宝)?88vip)(?:会员)?"
    r"(?:年卡|一年(?:卡)?|1年(?:卡)?|365天)(?:直充|卡密)?"
)


def annual_shopping_key(compact):
    if match := _ANNUAL.fullmatch(compact):
        return "jd-plus" if match[1] == "京东plus" else "taobao-88vip"
    return None


def term_text(compact):
    # A Max tier is not a multibuy. Do not remove other multipliers (e.g. 月卡×2).
    return re.sub(r"claudemax(?:5|20)[x×倍]", "claudeplan", compact)


_REVIEW_NAMES = {
    p["key"]: (normalize_title(p["name"]), *p.get("review_aliases", ()))
    for p in registry.PRODUCTS
    if p["risk_level"] == "normal"
    and p["spec"].get("duration_days") == 30
    and "period" not in p["spec"]
}


def review_editions(compact):
    if key := exact_card_key(compact):
        return {key}
    compact = compact.replace("×", "x")
    return {
        key
        for key, aliases in _REVIEW_NAMES.items()
        if any(word in compact for word in (*aliases, *EDITIONS.get(key, ())))
    }


def membership_rows(key, entries, url):
    """Match normalized listings after any cross-keyword deduplication."""
    official = key == "quova"
    kkam = key in {"kkam", "kkam_tysqu"}
    get_goods = kkam or key == "kbb_xmang" or key in registry.DOMESTIC_POST_HOSTS
    ai_card = key in registry.AI_CARD_HOSTS
    extended = get_goods or key in CARD_PATHS or key in HTML_CARD_HOSTS or ai_card
    editions = EDITIONS if extended else BASE_EDITIONS
    for row in entries:
        title = row["title"]
        compact = "".join(unicodedata.normalize("NFKC", title).casefold().split())
        products = [
            k for k, words in editions.items() if any(w in compact for w in words)
        ]
        # Do not inherit the price binding of a shorter or different edition.
        # KKAM retains its existing observation-only auto-renewal policy.
        exact_key = exact_card_key(compact) if not official else None
        unit = period(compact)
        variant = exact_key and (
            unit in ("annual", "quarterly")
            or unit == "recurring"
            and not get_goods
            or unit == "monthly"
            and exact_key not in EDITIONS
            and (
                products
                or "家庭版" in compact
                or "联合会员" in compact
                or "白金" in compact
                or "钻石" in compact
                or "pro+" in compact
            )
        )
        if variant:
            products = [exact_key]
        bare_gpt = kkam and KKAM_BARE_GPT.fullmatch(compact)
        if bare_gpt:
            # Actual bare listing: match for observation only, not a Plus
            # recommendation. GPT image credits/courses are separate products.
            products = ["chatgpt-plus"]
        if len(products) > 1:
            continue
        days = row.get("duration_days")
        annual = annual_shopping_key(compact) if not official else None
        # Unbound guest editions must reach the review queue without inventing
        # a product binding. Never forward arbitrary KKAM/DIY titles as listings.
        if (
            not products
            and key not in HTML_CARD_HOSTS
            and not ai_card
            and (
                official
                or not safe_title(title)
                or (not annual and len(review_editions(compact)) != 1)
            )
        ):
            continue
        terms = term_text(compact)
        monthly = (
            str(days) == "30"
            if days is not None
            else ONE_MONTH.search(terms) or (not official and "月付" in terms)
        ) and not OTHER_TERM.search(terms)
        if not official and (bare_gpt or KKAM_VARIANT.search(terms)):
            monthly = False
        duration = (
            365
            if annual and (days is None or str(days) == "365")
            else 30
            if monthly
            else None
        )
        if variant:
            expected = card_duration(compact)
            duration = expected if days is None or str(days) == str(expected) else None
        elif (
            not official
            and not annual
            and (
                short_or_trial(compact)
                or unit in ("annual", "quarterly", "recurring")
                or re.search(r"年付|季付", compact)
            )
        ):
            duration = None
        try:
            if "$" in str(row["price"]):
                continue
            price = rounded(number(row["price"]) * 100)
        except (ArithmeticError, ValueError, TypeError):
            continue
        if price <= 0:
            continue
        if official:
            if not monthly or not ("官方旗舰店" in compact or "官方直营" in compact):
                continue
            if any(
                term in compact
                for term in (
                    "非官方",
                    "非直营",
                    "第三方",
                    "代充",
                    "代购",
                    "仿官方",
                    "非旗舰店",
                    "非自营",
                    "不是官方",
                    "首月",
                    "自付",
                    "限新",
                    "新客",
                    "新用户",
                    "新人",
                    "共享",
                    "账号",
                    "拼车",
                    "试用",
                )
            ):
                continue
            yield (
                "official",
                dict(
                    product_key=products[0],
                    region="CN",
                    channel="official",
                    currency="CNY",
                    price_minor=price,
                ),
            )
        else:
            raw_id = str(row["id"]) if row.get("id") is not None else None
            extra = {}
            if get_goods:
                extra["warranty_days"] = row.get("warranty_days")
                extra["credential"] = bool(row.get("credential"))
            if (
                key in DIY_HOSTS
                or key in CARD_PATHS
                or key in HTML_CARD_HOSTS
                or ai_card
            ):
                extra["credential"] = has_credential_title(compact)
            shop = "kkam" if kkam else key
            yield (
                "quote",
                dict(
                    title=title,
                    product_key=products[0] if products else None,
                    price_cents=price,
                    raw_id=raw_id,
                    merchant_key=f"{shop}:{raw_id}" if raw_id else shop,
                    source_url=None
                    if extra.get("credential")
                    else public_link(url, row.get("url")),
                    stock_status=stock(row["stock"]),
                    delivery=row.get("delivery") or "unknown",
                    duration_days=duration,
                    risk_flags=[] if duration else ["nonstandard"],
                    **extra,
                ),
            )
