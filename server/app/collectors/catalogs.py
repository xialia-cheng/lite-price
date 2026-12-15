"""Offline parsers for public model, exchange-rate, compute and game catalogs."""

import csv
import io
import json
import re
from datetime import UTC, date, datetime, time
from decimal import Decimal
from urllib.parse import quote, unquote_to_bytes, urljoin, urlsplit

from app.catalog.registry import PRODUCTS
from app.pricing.kernel import rounded

GAMES = {
    str(p["spec"]["steam_appid"]): p for p in PRODUCTS if p["category_key"] == "games"
}


def number(value):
    n = Decimal(str(value).strip().lstrip("$¥￥"))
    if not n.is_finite() or n < 0:
        raise ValueError("Invalid price")
    return n


def public_link(url, link):
    """Only retain an explicitly supplied same-store public link."""
    if link:
        href = urljoin(url, str(link))
        p = urlsplit(href)
        if (
            p.scheme == "https"
            and p.hostname
            and p.netloc == urlsplit(url).netloc
            and p.username is None
            and not p.fragment
        ):
            return href
    return None


def stock(value):
    n = str(value).strip().casefold()
    if n in {"true", "in_stock", "available", "有货", "充足", "现货"}:
        return "in_stock"
    if n in {"false", "out_of_stock", "sold_out", "售罄", "缺货", "无货"}:
        return "out_of_stock"
    if n.isdecimal():
        return "in_stock" if int(n) else "out_of_stock"
    return "unknown"


def frankfurter(payload):
    if payload["base"] != "USD" or number(payload.get("amount", 1)) != 1:
        raise ValueError("Expected one USD")
    day = date.fromisoformat(payload["date"])
    stamp = int(datetime.combine(day, time(), UTC).timestamp())
    yield "fx", {"rate": number(payload["rates"]["CNY"]), "date": stamp}


def model_price(model, rate):
    # OpenRouter namespaces must match the unprefixed names in LiteLLM and models.dev.
    provider, sep, name = model.strip().partition("/")
    if sep and provider in {"openai", "anthropic", "google", "deepseek", "x-ai", "xai"}:
        model = name
    return "official", dict(
        product_key=model,
        channel="api",
        region="global",
        currency="USD",
        input_per_m=rate,
        price_minor=rounded(rate * 100),
    )


def openrouter(payload):
    for item in payload["data"]:
        value = (item.get("pricing") or {}).get("prompt")
        if not item.get("id") or value is None or str(value).startswith("-"):
            continue  # e.g. dynamically routed models with sentinel -1
        yield model_price(item["id"], number(value) * 1_000_000)


def rows(text):
    """Accept a public JSON array/envelope, keyed model map or header-bearing CSV."""
    text = text.lstrip("\ufeff \n\t\r")
    if text.startswith(("[", "{")):
        data = json.loads(text, parse_float=Decimal)
        if isinstance(data, dict):
            for key in ("data", "items", "models", "list"):
                if key in data:
                    data = data[key]
                    break
        if isinstance(data, dict):
            for key, values in data.items():
                if isinstance(values, dict):
                    yield {"model": key, **values}
        elif isinstance(data, list):
            yield from data
    else:
        yield from csv.DictReader(io.StringIO(text))


def validation(text):
    """Read priced llms.txt rows or synchronized JSON/CSV. Never follow document links."""
    lines = text.splitlines()
    if any(line.strip().startswith("|") for line in lines):
        table = [
            line.strip().strip("|") for line in lines if line.strip().startswith("|")
        ]
        entries = csv.DictReader(table, delimiter="|", skipinitialspace=True)
    elif not text.lstrip().startswith(("[", "{")) and not re.match(
        r"(?i)(?:model|id|模型)[^,]*,", text.lstrip()
    ):
        for line in lines:
            match = re.match(
                r"^\s*[-*]?\s*([\w./-]+)\s*[:：-]?\s*(?:input|输入)\s*[:：]?\s*\$?([\d.]+)\s*/\s*(?:1?M\b|百万)",
                line,
                re.IGNORECASE,
            )
            if match:
                yield model_price(match[1], number(match[2]))
        return
    else:
        entries = rows(text)
    for entry in entries:
        row = {k.strip().casefold(): v for k, v in entry.items() if k}
        model = (
            row.get("model") or row.get("model_id") or row.get("id") or row.get("模型")
        )
        if not model or row.get("currency", "USD") != "USD":
            continue
        if "input_cost_per_token" in row:
            rate = number(row["input_cost_per_token"]) * 1_000_000
        else:
            value = next(
                (
                    v
                    for k, v in row.items()
                    if k
                    in {
                        "input_per_m",
                        "input_price_per_million",
                        "input_usd_per_m",
                        "input ($/1m)",
                        "input ($/1m tokens)",
                        "input ($/m)",
                        "输入 ($/百万)",
                        "输入价格($/百万)",
                    }
                ),
                None,
            )
            if (
                value is None
                or not str(value).strip()
                or str(value).strip().startswith(("-", ":"))
            ):
                continue
            rate = number(value)
        yield model_price(str(model).strip(), rate)


def market(product, currency, minor, status, link, **extra):
    return "market", dict(
        title=product["name"],
        product_key=product["key"],
        currency=currency,
        price_minor=minor,
        stock_status=status,
        source_url=link,
        **extra,
    )


def compute(text, url):
    products = {
        p["spec"]["gpu"].replace(" ", "").upper(): p
        for p in PRODUCTS
        if p["category_key"] == "compute"
    }
    for row in rows(text):
        name = row.get("gpu") or row.get("gpu_model") or row.get("model", "")
        gpu = name.replace(" ", "").upper().removeprefix("NVIDIA")
        product = products.get(gpu)
        if not product or str(row.get("gpu_count", 1)) != "1":
            continue
        if row.get("unit") not in ("gpu_hour", "hour", "h", "元/小时", "卡时"):
            continue
        if "price_cny" in row and row.get("currency", "CNY") != "CNY":
            continue
        currency = row.get("currency") or (
            "CNY" if "price_cny" in row or row.get("unit") == "元/小时" else None
        )
        if currency not in ("CNY", "USD"):
            continue
        value = row.get("price_cny", row.get("price", row.get("hourly_price")))
        if value is None:
            continue
        yield market(
            product,
            currency,
            number(value) * 100 if currency == "USD" else rounded(number(value) * 100),
            stock(row.get("stock", row.get("available"))),
            public_link(url, row.get("url")),
            delivery="gpu_hour",
        )


def steam(payload, url):
    for appid, item in payload.items():
        product = GAMES.get(appid)
        if not product or not item.get("success"):
            continue
        data = item.get("data") or {}
        price = data.get("price_overview") or {}
        if (
            str(data.get("steam_appid", appid)) != appid
            or price.get("currency") != "CNY"
        ):
            continue
        amount = number(price["final"])  # already in cents
        if amount != int(amount):
            raise ValueError("Expected Steam minor units")
        yield market(
            product,
            "CNY",
            int(amount),
            "in_stock",
            public_link(url, f"https://store.steampowered.com/app/{appid}/"),
            delivery="steam_cn",
        )


def cheapshark(payload, url, appid):
    for deal in payload:
        product = GAMES[appid]
        if appid != str(deal.get("steamAppID")) or str(deal.get("storeID")) != "1":
            continue
        # The API may already percent-escape the opaque ID. Encode exactly
        # once and never accept an extra parameter, fragment or arbitrary URL.
        deal_id = deal.get("dealID")
        link = None
        if isinstance(deal_id, str) and deal_id.strip():
            token = quote(unquote_to_bytes(deal_id.strip()), safe="")
            link = public_link(url, f"/redirect?dealID={token}")
        # A US-store offer is not equivalent to a CN-store checkout.
        yield market(
            product,
            "USD",
            rounded(number(deal["salePrice"]) * 100),
            "in_stock",
            link,
            delivery="steam_us",
            spec_match="variant",
            tax_note="美国区美元参考价，按最近有效汇率折算",
        )
