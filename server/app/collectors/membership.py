"""Read public storefront listings only. No detail-page crawling or order requests."""

import json
import re
import unicodedata
from decimal import Decimal
from html.parser import HTMLParser

from app.pricing.kernel import rounded

from .catalogs import number, public_link, stock

# A match needs a known edition; e.g. Tencent *Music* VIP is not Tencent Video.
EDITIONS = {
    "iqiyi": ("爱奇艺黄金", "爱奇艺会员", "爱奇艺vip"),
    "tencent-video": ("腾讯视频vip", "腾讯视频会员"),
    "baidu-svip": ("百度网盘超级会员", "百度网盘svip"),
    "bilibili": ("哔哩哔哩大会员", "b站大会员", "bilibili大会员"),
}
ONE_MONTH = re.compile(r"(?<!\d)(?:1个?月|30天)|单月|包月|月卡|首月")
OTHER_TERM = re.compile(
    r"(?:\d{2,}|[2-9])个?月|(?<!\d)(?!30天)\d+天|[年季周日]卡|半年|季度|年度|连续|自动续|多月|体验|三个月|白金|钻石|超级影视"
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
    re.I,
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
                re.I,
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
                r"登录后|会员专享价|登录价|登录可见|会员价|美元|USD|\$", title, re.I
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
        ("display_price", "retail_price", "price"),
        ("inventory", "card_count", "stock"),
    ),
}


def first(row, keys):
    return next((row[key] for key in keys if row.get(key) not in (None, "")), None)


def listings(template, text):
    text = text.lstrip("\ufeff \t\r\n")
    if re.search(
        r"<title[^>]*>\s*(?:登录|请登录|验证码|安全验证|just a moment|access denied|sign in)|cf-chl-|g-recaptcha|请先登录|请完成安全验证",
        text,
        re.I,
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
    names, prices, stocks = FIELDS["cccsup" if template == "dayu" else template]
    for row in payload:
        if not isinstance(row, dict):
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
            stock=first(
                row,
                stocks + ("stockNum", "stock_num", "goods_stock", "stock", "inventory"),
            ),
            id=first(row, ("id", "goods_id", "goodsId")),
            url=link if isinstance(link, str) else None,
            delivery=row.get("delivery"),
            duration_days=row.get("duration_days"),
        )


def memberships(key, text, url):
    official = key == "quova"
    entries = cards(text) if official else listings(key.split("_")[0], text)
    for row in entries:
        title = row["title"]
        compact = "".join(unicodedata.normalize("NFKC", title).casefold().split())
        products = [
            k for k, words in EDITIONS.items() if any(w in compact for w in words)
        ]
        if len(products) != 1:
            continue
        days = row.get("duration_days")
        monthly = (
            str(days) == "30" if days is not None else ONE_MONTH.search(compact)
        ) and not OTHER_TERM.search(compact)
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
            yield (
                "quote",
                dict(
                    title=title,
                    product_key=products[0],
                    price_cents=price,
                    raw_id=raw_id,
                    merchant_key=f"{key}:{raw_id}" if raw_id else key,
                    source_url=public_link(url, row.get("url")),
                    stock_status=stock(row["stock"]),
                    delivery=row.get("delivery") or "unknown",
                    duration_days=30 if monthly else None,
                    risk_flags=[] if monthly else ["nonstandard"],
                ),
            )
