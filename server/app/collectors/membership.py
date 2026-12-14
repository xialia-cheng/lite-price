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


class Storefront(HTMLParser):
    """Keep price, stock and edition within the same visible card or table row."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.card = None
        self.skip = None

    def handle_starttag(self, tag, attrs):
        if self.skip:
            return
        attrs = dict(attrs)
        if tag in {"style", "script", "del", "s", "template", "noscript", "strike"}:
            self.skip = tag
            return
        if not self.card:
            if tag not in {"li", "tr", "article"} and not (
                attrs.get("data-price") or CONTAINER.search(attrs.get("class") or "")
            ):
                return
            self.card = dict(
                tag=tag,
                depth=0,
                text=[],
                price=attrs.get("data-price"),
                stock=attrs.get("data-stock"),
                id=attrs.get("data-id"),
            )
        if tag == self.card["tag"]:
            self.card["depth"] += 1
        if tag == "a" and attrs.get("href"):
            self.card.setdefault("url", attrs["href"])
        if attrs.get("data-title"):
            self.card["text"].append(attrs["data-title"])

    def handle_data(self, data):
        if self.card and not self.skip:
            self.card["text"].append(data.strip())

    def handle_endtag(self, tag):
        if self.skip:
            if self.skip == tag:
                self.skip = None
            return
        if not self.card or self.card["tag"] != tag:
            return
        self.card["depth"] -= 1
        if self.card["depth"]:
            return
        row, self.card = self.card, None
        title = unicodedata.normalize("NFKC", " ".join(row["text"]))
        if row["price"] is None:
            prices = [a or b for a, b in MONEY.findall(title)]
            if len(prices) != 1:
                return
            row["price"] = prices[0]
        if row["stock"] is None:
            match = re.search(r"库存\s*[:：]?\s*(\d+)|售罄|缺货|有货|无货|现货", title)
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
    if template == "dayu" or text.lstrip().startswith("<"):
        yield from cards(text)
        return
    payload = json.loads(text, parse_float=Decimal)
    for _ in range(4):
        if not isinstance(payload, dict):
            break
        payload = first(
            payload, ("data", "list", "records", "goods", "commodities", "items")
        )
    if not isinstance(payload, list):
        raise ValueError("Missing public listings")
    names, prices, stocks = FIELDS[template]
    for row in payload:
        name = first(row, names)
        price = first(row, prices)
        if not name or price is None or row.get("currency", "CNY") != "CNY":
            continue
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
            stock=first(row, stocks),
            id=first(row, ("id", "goods_id", "goodsId")),
            url=first(row, ("url", "link", "goods_url")),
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
        price = rounded(number(row["price"]) * 100)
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
