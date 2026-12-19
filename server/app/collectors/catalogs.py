"""Offline parsers for public model, exchange-rate, compute and game catalogs."""

import csv
import io
import json
import re
from datetime import UTC, date, datetime, time
from decimal import Decimal
from html import unescape
from unicodedata import normalize
from urllib.parse import quote, unquote_to_bytes, urljoin, urlsplit
from zoneinfo import ZoneInfo

from app.catalog.registry import PRODUCTS
from app.collectors import official
from app.normalize.ai_review import normalize_title
from app.pricing.kernel import relay, rounded

GAMES = {
    str(p["spec"]["steam_appid"]): p
    for p in PRODUCTS
    if p["category_key"] == "games" and p["spec"].get("steam_appid")
}


def official_plans(key, html, *, evidence=None):
    """Explicit product identifiers only; no fuzzy match or hidden SPU creation."""
    products = {p["key"]: p for p in PRODUCTS if p["risk_level"] == "normal"}
    for kind, row in official.parse(key, html, evidence=evidence):
        sku = row["product_key"]
        product = products.get(sku)
        expected_days = 365 if sku.endswith("-annual") else 30
        if product and product["spec"].get("duration_days") == expected_days:
            yield kind, row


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
    if isinstance(value, bool):
        return "in_stock" if value else "out_of_stock"
    n = str(value).strip().casefold()
    if n in {
        "true",
        "in_stock",
        "available",
        "low",
        "medium",
        "high",
        "有货",
        "充足",
        "现货",
    }:
        return "in_stock"
    if n in {"false", "out_of_stock", "sold_out", "售罄", "缺货", "无货"}:
        return "out_of_stock"
    if n.isdecimal():
        return "in_stock" if int(n) else "out_of_stock"
    return "unknown"


def external_link(url, link):
    """Retain an https provenance link from an open-data feed (no credentials)."""
    if link:
        href = urljoin(url, str(link).strip())
        p = urlsplit(href)
        if p.scheme == "https" and p.hostname and p.username is None and not p.fragment:
            return href
    return None


def frankfurter(payload):
    if payload["base"] != "USD" or number(payload.get("amount", 1)) != 1:
        raise ValueError("Expected one USD")
    day = date.fromisoformat(payload["date"])
    stamp = int(datetime.combine(day, time(), UTC).timestamp())
    rates = payload["rates"]
    if not isinstance(rates, dict):
        raise TypeError("Expected exchange rates")
    # Both legs must come from exactly one working-day snapshot. Never combine
    # yesterday's KRW with today's CNY or treat a missing leg as parity.
    cny = number(rates["CNY"]) if rates.get("CNY") is not None else None
    krw = number(rates["KRW"]) if rates.get("KRW") is not None else None
    if cny == 0 or krw == 0:
        raise ValueError("Invalid exchange rate")
    row = {"rate": cny, "date": stamp}
    if cny is not None and krw is not None:
        row["krw_rate"] = cny / krw
    yield "fx", row


def model_price(model, rate):
    # OpenRouter namespaces must match the unprefixed names in LiteLLM and models.dev.
    provider, sep, name = model.strip().partition("/")
    if sep and provider in {"openai", "anthropic", "google", "deepseek", "x-ai", "xai"}:
        model = name
    return "official", {
        "product_key": model,
        "channel": "api",
        "region": "global",
        "currency": "USD",
        "input_per_m": rate,
        "price_minor": rounded(rate * 100),
    }


def positive_rate(value, *, allow_zero=False):
    """A missing or nonpositive token rate is not a free model."""
    try:
        n = Decimal(str(value))
        if n.is_finite() and (0 < n <= 1_000_000 or (allow_zero and not n)):
            return n
    except ArithmeticError:
        pass
    return None


def _token_model(model, group_name, multiplier, incoming, outgoing, cache=None):
    incoming, outgoing, multiplier = map(
        positive_rate, (incoming, outgoing, multiplier)
    )
    if not (
        incoming
        and outgoing
        and multiplier
        and isinstance(model, str)
        and model.strip()
        and isinstance(group_name, str)
        and group_name.strip()
    ):
        return None
    cached = positive_rate(cache, allow_zero=True)
    return {
        "model_key": model.strip(),
        "group_name": group_name.strip(),
        "group_ratio": multiplier,
        "model_ratio": incoming / 2,
        "completion_ratio": outgoing / incoming,
        "cache_ratio": cached / incoming if cached is not None else None,
    }


def token_quote(row, recharge, *, fx_expires_at=None):
    """Convert USD-per-million models using the existing relay pricing contract."""
    model = row["model_key"].lower()
    result = relay(
        recharge,
        row["group_ratio"],
        row["model_ratio"],
        row["completion_ratio"],
        row["cache_ratio"],
        mainstream=model.startswith(
            ("gpt", "claude", "gemini", "deepseek", "o1", "o3", "o4")
        ),
    )
    values = {**row, **vars(result), "recharge_price": recharge}
    if fx_expires_at is not None:
        # FX is a dated estimate; it does not verify a site's recharge terms.
        values.update(recharge_verified=False, fx_expires_at=fx_expires_at)
    return "relay", values


def _per_m(price, field):
    value = positive_rate(price.get(field + "_usd_per_token"), allow_zero=True)
    return value * 1_000_000 if value is not None else None


def transit_snapshot(payload):
    """ai-transit.v1 quotes USD per token BEFORE the group's factor."""
    billing = payload.get("billing") or {}
    credit = positive_rate(billing.get("recharge_multiplier"))
    if (
        payload.get("schema_version") != "ai-transit.v1"
        or billing.get("currency") != "CNY"
        or billing.get("credit_currency") != "USD"
        or billing.get("recharge_multiplier_unit") != "USD balance per 1 CNY"
        or not credit
    ):
        raise ValueError("Unexpected transit billing or schema")
    for group in payload.get("groups") or []:
        if not isinstance(group, dict) or group.get("is_exclusive"):
            continue
        for model in group.get("models") or []:
            if not isinstance(model, dict) or model.get("billing_mode") != "token":
                continue
            price = model.get("price")
            if not isinstance(price, dict):
                continue

            row = _token_model(
                model.get("standard_model") or model.get("raw_model"),
                group.get("name"),
                model.get("rate_multiplier", group.get("rate_multiplier")),
                _per_m(price, "input"),
                _per_m(price, "output"),
                _per_m(price, "cache_read"),
            )
            if row:
                # The published multiplier is USD balance per yuan, not yuan per USD.
                yield token_quote(row, 1 / credit)


def zivv(payload):
    for model in payload["data"]:
        if (
            not isinstance(model, dict)
            or model.get("price_currency") != "USD"
            or model.get("deprecated_at")
            or positive_rate(model.get("fixed_price"))
        ):
            continue
        for group in model.get("groups") or [model]:
            if not isinstance(group, dict):
                continue
            # Public group prices already include the multiplier.
            row = _token_model(
                model.get("id"),
                group.get("name", "default"),
                1,
                group.get("input_rate"),
                group.get("output_rate"),
                group.get("cache_read_rate"),
            )
            if row:
                yield "relay_usd", row


def onehop(payload):
    for model in payload["data"]["items"]:
        if (
            not isinstance(model, dict)
            or not model.get("available")
            or model.get("retired")
            or model.get("comingSoon")
            or model.get("currency", "USD") != "USD"
        ):
            continue
        row = _token_model(
            model.get("officialModelId") or model.get("modelSlug"),
            model.get("fullSlug") or "default",
            1,
            model.get("inputPricePer1m"),
            model.get("outputPricePer1m"),
        )
        if row:
            yield "relay_usd", row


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
            for key in ("data", "items", "models", "list", "offers"):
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


def tokenprice(text, quality=None):
    """Read only the CNY/Mtok table; never consume vendor rankings or links."""
    stamp = re.search(r"数据更新：(\d{4}-\d{2}-\d{2} \d{2}:\d{2})（北京时间", text)
    if not stamp:
        raise ValueError("Missing TokenPrice publication time")
    published = int(
        datetime.fromisoformat(stamp[1])
        .replace(tzinfo=ZoneInfo("Asia/Shanghai"))
        .timestamp()
    )
    labels = [
        "模型",
        "官方输入",
        "官方输出",
        "中转最低输入",
        "中转最低输出",
        "中转中位输入",
        "中转中位输出",
    ]
    section = header = False
    prices = {}
    for line in text.splitlines():
        line = line.strip()
        if not section:
            section = line == "## 每百万词元价格（人民币）"
            continue
        if line.startswith("#"):
            break
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if not header:
            if cells != labels:
                raise ValueError("Unexpected TokenPrice columns")
            header = True
            continue
        if all(re.fullmatch(r":?-+:?", cell) for cell in cells):
            continue
        if len(cells) != len(labels) or not re.fullmatch(r"[\w.-]{1,96}", cells[0]):
            continue
        if not all(
            re.fullmatch(r"[¥￥]\d{1,8}(?:\.\d{1,8})?", cell) for cell in cells[1:]
        ):
            continue
        model = cells[0]
        if model in prices or len(prices) >= 100:
            raise ValueError("Invalid TokenPrice model set")
        price = number(cells[1])
        if not price:
            continue
        # Preserve all six values for admin inspection, not as six candidate rates.
        prices[model] = dict(zip(labels[1:], cells[1:], strict=True))
        yield (
            "official",
            {
                "product_key": model,
                "channel": "api",
                "region": "global",
                "currency": "CNY",
                "input_per_m": price,
                "price_minor": rounded(price * 100),
                "checked_at": published,
            },
        )
    if not prices:
        raise ValueError("Missing TokenPrice CNY/Mtok rows")
    if quality is not None:
        quality.update(published_at=published, cny_per_m=prices)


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


def porkbun(payload):
    """Standard, non-premium TLD list price. Ignore coupons and transfers."""
    if payload.get("status") != "SUCCESS" or not isinstance(
        payload.get("pricing"), dict
    ):
        raise ValueError("Invalid public domain price list")
    for product in PRODUCTS:
        if product["category_key"] != "domains":
            continue
        spec = product["spec"]
        tld, operation = spec["tld"], spec["operation"]
        if operation not in {"registration", "renewal"} or spec["years"] != 1:
            continue
        prices = payload["pricing"].get(tld)
        if not isinstance(prices, dict) or prices.get("currency", "USD") != "USD":
            continue
        amount = prices.get(operation)
        if not re.fullmatch(r"\d{1,6}(?:\.\d{1,2})?", str(amount)) or not number(
            amount
        ):
            continue
        yield market(
            product,
            "USD",
            rounded(number(amount) * 100),
            "in_stock",
            f"https://porkbun.com/tld/{tld}",
            delivery=f"domain_{operation}",
            tax_note="普通域名公开年价，不含优惠码；具体名称可注册性及溢价以查询为准",
        )


def _gpu_key(name, memory):
    gpu = str(name or "").upper()
    for token in (
        "NVIDIA",
        "GEFORCE",
        "TESLA",
        "WORKSTATION",
        "MAX-Q",
        "MAXQ",
        "SXM6",
        "SXM5",
        "SXM4",
        "SXM",
        "PCIE",
        "HBM3E",
        "HBM3",
        "-",
        "_",
        " ",
    ):
        gpu = gpu.replace(token, "")
    for bare in ("A6000", "A5000", "A4000"):
        if gpu.startswith(bare):
            gpu = "RTX" + gpu
    if m := re.fullmatch(r"(.+?)(\d{1,3})G", gpu):
        gpu = f"{m[1]}{m[2]}GB"
    if memory not in (None, ""):
        if not re.fullmatch(r"\d{1,4}(?:\.0+)?", str(memory)):
            return None
        vram = f"{int(Decimal(str(memory)))}GB"
        if gpu.endswith("GB"):
            if not gpu.endswith(vram):
                return None
        else:
            gpu += vram
    return gpu


def compute(text, url):
    """Single-GPU hourly offers from MofCloud CSV / United Compute JSON.

    MofCloud rows carry gpu_model + gpu_memory_gib and on_demand_usd_hour
    (with on_demand_native_hour/on_demand_currency as the native leg);
    United Compute offers carry gpu_name + vram_gb, price_per_hour,
    currency, pricing (spot/on_demand) and in_stock/stock_level.
    Rows without a known VRAM size never match a sized SPU.
    """
    products = {
        _gpu_key(p["spec"]["gpu"], None): p
        for p in PRODUCTS
        if p["category_key"] == "compute"
    }
    for row in rows(text):
        if not isinstance(row, dict) or row.get("fresh") is False:
            continue
        if row.get("pricing") not in (None, "on_demand", "spot"):
            continue
        name = (
            row.get("gpu")
            or row.get("gpu_model")
            or row.get("gpu_name")
            or row.get("model", "")
        )
        memory = row.get("gpu_memory_gib", row.get("vram_gb"))
        product = products.get(_gpu_key(name, memory))
        if not product or str(row.get("gpu_count", 1)) != "1":
            continue
        if row.get("unit") not in (None, "gpu_hour", "hour", "h", "元/小时", "卡时"):
            continue
        currency = value = None
        if row.get("on_demand_usd_hour") not in (None, ""):
            currency, value = "USD", row["on_demand_usd_hour"]
        elif row.get("on_demand_native_hour") not in (None, ""):
            currency = row.get("on_demand_currency")
            value = row["on_demand_native_hour"]
        elif row.get("price_per_hour") is not None:
            currency, value = row.get("currency"), row["price_per_hour"]
        elif "price_cny" in row:
            currency, value = row.get("currency", "CNY"), row["price_cny"]
        elif row.get("price") is not None or row.get("hourly_price") is not None:
            currency = row.get("currency") or (
                "CNY" if row.get("unit") == "元/小时" else None
            )
            value = row.get("price", row.get("hourly_price"))
        if currency not in ("CNY", "USD") or value in (None, ""):
            continue
        amount = number(value)
        if amount <= 0:
            continue
        spot = str(row.get("pricing", "")).casefold() == "spot"
        raw_stock = row.get(
            "stock", row.get("available", row.get("in_stock", row.get("stock_level")))
        )
        provider = row.get("provider_name") or row.get("provider")
        merchant = row.get("offer_id") or ":".join(
            str(row[k]) for k in ("provider", "instance_type", "pricing") if row.get(k)
        )
        extra = {}
        if merchant:
            extra["merchant_key"] = merchant[:128]
        if provider:
            extra["merchant_name"] = str(provider)[:128]
        if spot:
            extra["spec_match"] = "variant"
            extra["tax_note"] = "Spot 单卡小时价，与按需价分开比较"
        yield market(
            product,
            currency,
            amount * 100 if currency == "USD" else rounded(amount * 100),
            # Catalog rows without a stock field are orderable instances.
            stock(raw_stock)
            if raw_stock is not None or "in_stock" in row
            else "in_stock",
            external_link(url, row.get("url") or row.get("provider_url")),
            delivery="gpu_hour_spot" if spot else "gpu_hour",
            **extra,
        )


def steam(payload, url):
    for appid, item in payload.items():
        product = GAMES.get(appid)
        if not product or not isinstance(item, dict) or item.get("success") is not True:
            continue
        data = item.get("data") or {}
        if not isinstance(data, dict):
            continue
        price = data.get("price_overview") or {}
        if (
            str(data.get("steam_appid", appid)) != appid
            or not isinstance(price, dict)
            or price.get("currency") != "CNY"
            or price.get("final") is None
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


def cheapshark(payload, url, *, quality=None):
    """One mixed Steam deals page. Never infer an AppID from a title."""
    if not isinstance(payload, list):
        raise TypeError("Invalid CheapShark deals page")
    fetched = 0
    for deal in payload[:60]:
        if not isinstance(deal, dict) or str(deal.get("storeID")) != "1":
            continue
        appid = str(deal.get("steamAppID"))
        price = str(deal.get("salePrice"))
        if not re.fullmatch(r"[1-9][0-9]{0,9}", appid) or not re.fullmatch(
            r"[0-9]{1,6}(?:\.[0-9]{1,2})?", price
        ):
            continue
        fetched += 1
        product = GAMES.get(appid)
        if product is None:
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
            rounded(number(price) * 100),
            "in_stock",
            link,
            delivery="steam_us",
            spec_match="variant",
            tax_note="美国区美元参考价，按最近有效汇率折算",
        )
    if quality is not None:
        quality["fetched"] = fetched


def _json_section(text, key):
    """Decode one top-level section without parsing a multi-MB snapshot."""
    marker = f'"{key}"'
    at = text.find(marker)
    if at < 0:
        raise ValueError(f"Missing {key} section")
    colon = text.index(":", at + len(marker))
    value, _ = json.JSONDecoder(parse_float=Decimal).raw_decode(
        text[colon + 1 :].lstrip()
    )
    return value


def sinan(text):
    """Sinan relay reference: official floor plus cheapest relay rows.

    models[].floor.in/out are USD per million tokens; rows[].in/out are
    CNY per million and rows[].ratio is the effective ratio against the
    floor (input_cny = floor_in * ratio). fx.rate is the snapshot rate
    used only to sanity-check row recharge fields, never as our FX.
    Only the ten cheapest non-held rows per model are kept.
    """
    if isinstance(text, dict):
        fx, models = text.get("fx") or {}, text.get("models") or []
    else:
        fx, models = _json_section(text, "fx"), _json_section(text, "models")
    rate = number(fx["rate"]) if fx.get("rate") else None
    if rate is not None and not Decimal(1) < rate < Decimal(20):
        raise ValueError("Implausible Sinan fx.rate")
    for model in models:
        model_id = model.get("id")
        floor = model.get("floor") or {}
        floor_in, floor_out = floor.get("in"), floor.get("out")
        if not model_id or floor_in is None:
            continue
        yield model_price(str(model_id), number(floor_in))
        if not floor_out or number(floor_in) <= 0:
            continue
        rows_ = [
            r
            for r in model.get("rows") or []
            if not r.get("held") and r.get("ratio") is not None and r.get("in")
        ]
        for row in sorted(rows_, key=lambda r: number(r["ratio"]))[:10]:
            ratio = number(row["ratio"])
            recharge = number(row.get("price_field") or rate or "7.3")
            if ratio <= 0 or recharge <= 0:
                continue
            uptime = row.get("uptime")
            yield (
                "relay",
                {
                    "recharge_price": recharge,
                    "recharge_verified": recharge != Decimal("7.3"),
                    "group_name": str(row.get("vendor") or "sinan")[:128],
                    "group_ratio": ratio / recharge,
                    "model_key": str(model_id),
                    "model_ratio": number(floor_in) / 2,
                    "completion_ratio": number(floor_out) / number(floor_in),
                    "cache_ratio": None,
                    "input_cny_per_m": number(row["in"]),
                    "output_cny_per_m": number(row["out"])
                    if row.get("out") is not None
                    else None,
                    "cache_cny_per_m": None,
                    "effective_ratio": ratio,
                    "availability": number(uptime) / 100
                    if uptime is not None
                    else None,
                    "sponsored": False,
                    "self_operated": False,
                    "rankable": ratio >= Decimal("0.1"),
                },
            )


GENAI_PROVIDERS = {"anthropic", "openai", "google", "deepseek", "x-ai"}


def _genai_input(prices, today):
    """Base input price from a dict, tiered dict, or dated price list."""
    if isinstance(prices, list):
        chosen = None
        for entry in prices:
            constraint = entry.get("constraint") or {}
            if "start_time" in constraint or "end_time" in constraint:
                continue  # time-of-day pricing has no single daily value
            start = constraint.get("start_date")
            if start and date.fromisoformat(start) > today:
                continue
            if chosen is None or (start or "") >= (chosen[0] or ""):
                chosen = (start, entry.get("prices") or {})
        prices = chosen[1] if chosen else {}
    if not isinstance(prices, dict):
        return None
    value = prices.get("input_mtok")
    if isinstance(value, dict):  # tiered: standard tier is the base price
        value = value.get("base")
    return value


def genai_prices(payload, today=None):
    """Official LLM input prices (USD/Mtok) from pydantic/genai-prices."""
    today = today or datetime.now(UTC).date()
    for provider in payload:
        if provider.get("id") not in GENAI_PROVIDERS:
            continue
        for model in provider.get("models") or []:
            value = _genai_input(model.get("prices"), today)
            if not model.get("id") or value is None:
                continue
            rate = number(value)
            if rate < 0:
                continue
            yield model_price(str(model["id"]), rate)


SUBSCRIPTION_ALIASES = {
    "chatgpt-go": ("ChatGPT Go",),
    "chatgpt-plus": ("ChatGPT Plus",),
    "claude-pro": ("Claude Pro",),
    "cursor-pro": ("Cursor Pro",),
    "gemini-pro": ("Google AI Pro", "Gemini Pro", "Gemini Advanced"),
    "gemini-ultra": ("Google AI Ultra", "Gemini Ultra"),
    "perplexity-pro": ("Perplexity Pro",),
}
_PRICE_RE = re.compile(r"([¥￥]|(?<![A-Za-z])\$)\s*([\d,]+(?:\.\d+)?)")
_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+|/[^)\s]+)\)")


def _subscription_product(text):
    folded = text.casefold()
    for product in PRODUCTS:
        if (
            product["category_key"] != "subscription"
            or product["risk_level"] != "normal"
        ):
            continue
        aliases = SUBSCRIPTION_ALIASES.get(product["key"], (product["name"],))
        if any(alias.casefold() in folded for alias in aliases):
            # A higher tier mentioning the base name is not this SPU.
            higher = re.search(r"(?i)\b(max|ultra|team|pro\s*(?:5x|10x|20x))\b", text)
            exact = any(
                alias.casefold() == folded.strip(" []|:-").casefold()
                for alias in aliases
            )
            if higher and "pro" in folded and not exact:
                continue
            return product
    return None


def subscription(text, url):
    """Reference floor prices from llms.txt / Markdown subscription lists.

    Handles list rows (``- ChatGPT Plus: ¥55/月``), table rows and the
    aiapiprice block layout (product link, official 约¥ price, then the
    channel ``| ¥55.00 |`` price). One lowest reference per SPU.
    """
    best = {}
    pending = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        # A bare Copilot row (even a link to a tiered slug) must not inherit
        # the preceding block's product when it has its own channel price.
        visible = normalize("NFKC", unescape(_LINK_RE.sub(r"\1", line)))
        visible = re.sub(r"</?[A-Za-z][^>]{0,128}>", "", visible)
        visible = " ".join(visible.split())
        product = _subscription_product(visible)
        if product is None and "copilot" in normalize_title(visible):
            pending = None
            continue
        link_match = _LINK_RE.search(line)
        # Currency prefixes can be separated from the symbol by inline tags.
        visible = official.PREFIXED_DOLLAR.sub(" ", visible)
        prices = [
            (m[1], number(m[2].replace(",", ""))) for m in _PRICE_RE.finditer(visible)
        ]
        channel = re.search(r"(?:^|\|)\s*([¥￥$])\s*([\d,]+(?:\.\d+)?)\s*\|", visible)
        if product is not None:
            pending = (product, link_match[2] if link_match else None)
            # Inline price on the product line, excluding 约 official prices.
            inline = [
                (cur, val)
                for cur, val in prices
                if not re.search(r"约\s*$", visible[: visible.find(cur)])
            ]
            if channel and product is not None and "约" not in line:
                inline = [(channel[1], number(channel[2].replace(",", "")))]
            candidates = inline
        elif pending is not None and channel:
            product, link = pending
            candidates = [(channel[1], number(channel[2].replace(",", "")))]
            link_match = None
            pending = (product, link)
        else:
            continue
        for currency_sign, value in candidates:
            if value <= 0:
                continue
            currency = "CNY" if currency_sign in "¥￥" else "USD"
            minor = rounded(value * 100)
            key = product["key"]
            link = (link_match[2] if link_match else None) or (
                pending[1] if pending else None
            )
            record = market(
                product,
                currency,
                minor,
                "in_stock"
                if re.search(r"现货|有货|in stock", line, re.IGNORECASE)
                else "unknown",
                external_link(url, link) or url,
                delivery="subscription_reference",
                merchant_key=key,
                tax_note="聚合参考底价，非商家直售报价",
            )
            rank = (currency != "CNY", minor)
            if key not in best or rank < best[key][0]:
                best[key] = (rank, record)
    yield from (record for _, record in best.values())


def real_api_pricing(text, url):
    """Subscription monthly fee + real unit price from derived/points.csv.

    One reference record per mapped plan; the tax note carries the median
    real_usd_per_mtok (monthly fee divided by usable allowance).
    """
    plans = {}
    for row in csv.DictReader(io.StringIO(text)):
        if row.get("billing") != "subscription":
            continue
        product = _subscription_product(row.get("plan") or "")
        if product is None or (row.get("plan") or "").strip() not in (
            SUBSCRIPTION_ALIASES.get(product["key"], ())
        ):
            continue
        try:
            fee = number(row["price_usd"])
            unit = number(row["real_usd_per_mtok"])
        except (KeyError, ValueError, ArithmeticError):
            continue
        if fee <= 0 or unit <= 0:
            continue
        plans.setdefault(product["key"], (product, fee, []))[2].append(unit)
    for product, fee, units in plans.values():
        units.sort()
        median = units[len(units) // 2]
        yield market(
            product,
            "USD",
            rounded(fee * 100),
            "unknown",
            url,
            delivery="subscription_reference",
            merchant_key=product["key"],
            tax_note=f"月费折算真实单价约 ${median}/百万token（额度估算参考）",
        )


GOG_GAMES = {
    # Existing Steam CN SPUs with exact 1:1 GOG catalog IDs
    "2093619782": "1091500",
    "1453375253": "413150",
    "1308320804": "367520",
    "1207665503": "105600",
    "1456460669": "1086940",
    "1237807960": "588650",
    "1950754973": "646570",
    "1453298883": "108600",
    "1094900565": "294100",
    "1456487183": "391540",
    # New Steam CN SPUs (#701-#748) with exact 1:1 GOG catalog IDs
    "1963513391": "268910",
    "1446213994": "275850",
    "1648559910": "323190",
    "1584823040": "435150",
    "1771589310": "632470",
    "1711230643": "489830",
    "1207659210": "219740",
    "1728870436": "1601580",
    "1224800338": "1092790",
    "1558393671": "1030300",
}

_VAST_VRAM_STEPS = (8, 10, 12, 16, 24, 32, 40, 48, 80, 96, 141, 143, 180, 288)


def _products_by_key():
    return {p["key"]: p for p in PRODUCTS}


def _compute_products():
    return {
        _gpu_key(p["spec"]["gpu"], None): p
        for p in PRODUCTS
        if p["category_key"] == "compute"
    }


def _require_catalog_list(items, message):
    """Reject an invalid remote payload as a value error, not a caller type error."""
    if isinstance(items, list):
        return
    raise ValueError(message)


def gog(payload, url):
    items = ((payload or {}).get("_embedded") or {}).get("items")
    _require_catalog_list(items, "Invalid GOG prices payload")
    for item in items:
        if not isinstance(item, dict):
            continue
        href = str((((item.get("_links") or {}).get("self") or {}).get("href")) or "")
        gid_match = re.search(r"/products/(\d+)/prices", href)
        if not gid_match:
            continue
        gid = gid_match[1]
        product = GAMES.get(GOG_GAMES.get(gid, ""))
        if not product:
            continue
        prices = (item.get("_embedded") or {}).get("prices") or []
        for entry in prices:
            if not isinstance(entry, dict):
                continue
            if ((entry.get("currency") or {}).get("code")) != "CNY":
                continue
            amount_match = re.fullmatch(
                r"(\d{1,9}) CNY", str(entry.get("finalPrice", "")).strip()
            )
            if not amount_match:
                continue
            cents = int(amount_match[1])
            if cents <= 0:
                continue
            yield market(
                product,
                "CNY",
                cents,
                "in_stock",
                "https://www.gog.com/en/games",
                delivery="GOG 国区",
                merchant_key=f"gog:{gid}",
                tax_note="GOG 国区人民币官方直购标价",
            )
            break


def shadeform(payload, url):
    items = (payload or {}).get("instance_types")
    _require_catalog_list(items, "Invalid Shadeform catalog")
    products = _compute_products()
    for item in items:
        if not isinstance(item, dict):
            continue
        cfg = item.get("configuration") or {}
        if str(cfg.get("num_gpus")) != "1":
            continue
        raw_price = item.get("hourly_price")
        if not re.fullmatch(r"\d{1,8}(?:\.\d{1,4})?", str(raw_price)):
            continue
        cents = Decimal(str(raw_price))
        if cents <= 0:
            continue
        product = products.get(
            _gpu_key(cfg.get("gpu_type"), cfg.get("vram_per_gpu_in_gb"))
        )
        if not product:
            continue
        cloud = str(item.get("cloud") or "cloud").strip()
        stype = str(item.get("shade_instance_type") or "").strip()
        if not stype:
            continue
        avail = item.get("availability") or []
        status = (
            "in_stock"
            if any(isinstance(a, dict) and a.get("available") for a in avail)
            else "out_of_stock"
        )
        yield market(
            product,
            "USD",
            cents,
            status,
            "https://www.shadeform.ai/",
            delivery="gpu_hour",
            merchant_key=f"shadeform:{cloud}:{stype}"[:128],
            merchant_name=cloud[:128],
        )


def vast_ai(payload, url):
    offers = (payload or {}).get("offers")
    _require_catalog_list(offers, "Invalid Vast.ai bundles payload")
    products = _compute_products()
    grouped = {}
    for row in offers:
        if not isinstance(row, dict):
            continue
        if (
            row.get("verification") != "verified"
            or row.get("rentable") is not True
            or str(row.get("num_gpus")) != "1"
        ):
            continue
        raw_ram = row.get("gpu_ram")
        if not isinstance(raw_ram, (int, float)) or raw_ram <= 0:
            continue
        gb = float(raw_ram) / 1024.0
        best_vram = min(_VAST_VRAM_STEPS, key=lambda v: abs(gb - v))
        if abs(gb - best_vram) / best_vram > 0.08:
            continue
        gpu_name = str(row.get("gpu_name") or "")
        if "NVL" in gpu_name.upper() and 138.0 <= gb <= 145.0:
            best_vram = 143
        product = products.get(_gpu_key(gpu_name, best_vram))
        if not product:
            continue
        try:
            dph = number(row.get("dph_total"))
        except (ValueError, ArithmeticError):
            continue
        if dph <= 0:
            continue
        oid = row.get("id")
        if oid in (None, ""):
            continue
        grouped.setdefault(product["key"], []).append((dph, str(oid), product))
    for entries in grouped.values():
        entries.sort(key=lambda x: (x[0], x[1]))
        for dph, oid, product in entries[:3]:
            yield market(
                product,
                "USD",
                rounded(dph * 100),
                "in_stock",
                "https://vast.ai/",
                delivery="算力市场卡时",
                merchant_key=f"vast_ai:{oid}"[:128],
                merchant_name=f"Vast.ai #{oid}"[:128],
                tax_note="Vast.ai 已认证可租单卡市场实时小时价（不含网络/存储附加费）",
            )


def dnsimple(html, url):
    by_tld_op = {
        (p["spec"]["tld"], p["spec"]["operation"]): p
        for p in PRODUCTS
        if p["category_key"] == "domains"
        and p["spec"].get("years") == 1
        and p["spec"].get("operation") in ("registration", "renewal")
    }
    row_count = 0
    for row_match in re.finditer(r"<tr\b([^>]*)>(.*?)</tr>", html, re.DOTALL):
        attrs, body = row_match[1], row_match[2]
        tld_match = re.search(r'data-tld="([a-z0-9-]+)"', attrs)
        if not tld_match:
            continue
        row_count += 1
        tld = tld_match[1].lower()
        cells = [
            " ".join(re.sub(r"<[^>]+>", " ", cell).split())
            for cell in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", body, re.DOTALL)
        ]
        if len(cells) < 5:
            continue
        for op, cell, delivery in (
            ("registration", cells[2], "域名托管注册"),
            ("renewal", cells[4], "域名托管续费"),
        ):
            product = by_tld_op.get((tld, op))
            if not product:
                continue
            price_match = re.fullmatch(
                r"(?:From\s+)?\$([0-9]{1,5}(?:\.[0-9]{1,2})?)",
                cell,
                re.IGNORECASE,
            )
            if not price_match:
                continue
            amount = number(price_match[1])
            if amount <= 0:
                continue
            yield market(
                product,
                "USD",
                rounded(amount * 100),
                "in_stock",
                f"https://dnsimple.com/tlds/{tld}-domains",
                delivery=delivery,
                tax_note="DNSimple 公开 TLD 列表标准年价（不含溢价域名）",
            )
    if row_count == 0:
        raise ValueError("Invalid DNSimple TLD pricing page")


def namecom(html, url):
    by_tld = {
        p["spec"]["tld"]: p
        for p in PRODUCTS
        if p["category_key"] == "domains"
        and p["spec"].get("years") == 1
        and p["spec"].get("operation") == "registration"
    }
    card_count = 0
    pattern = re.compile(
        r'<a[^>]+href="/[^"]+"[^>]*>\s*'
        r"<p[^>]*colordarkgreen[^>]*>\s*\.([a-z0-9-]+)\s*</p>\s*"
        r"<p[^>]*>\s*<span[^>]*colorblack[^>]*>\s*\$([0-9]{1,5}(?:\.[0-9]{1,2})?)\s*</span>",
        re.DOTALL,
    )
    for m in pattern.finditer(html):
        label_tld, raw_amt = m[1].lower(), m[2]
        card_count += 1
        product = by_tld.get(label_tld)
        if not product:
            continue
        amount = number(raw_amt)
        if amount <= 0:
            continue
        yield market(
            product,
            "USD",
            rounded(amount * 100),
            "in_stock",
            f"https://www.name.com/domains/{label_tld}",
            delivery="Name.com 注册",
            tax_note="Name.com 首页公开首年注册价，不含续费及溢价域名",
        )
    if card_count == 0:
        raise ValueError("Invalid Name.com pricing page")


_VULTR_PLANS = {
    "vc2-1c-1gb": ("vps-vultr-vc2-1c-1gb", "vps-tier-1c-1gb"),
    "vc2-1c-2gb": ("vps-vultr-vc2-1c-2gb", "vps-tier-1c-2gb"),
    "vc2-2c-2gb": ("vps-vultr-vc2-2c-2gb", "vps-tier-2c-2gb"),
    "vc2-2c-4gb": ("vps-vultr-vc2-2c-4gb", "vps-tier-2c-4gb"),
    "vc2-4c-8gb": ("vps-vultr-vc2-4c-8gb", "vps-tier-4c-8gb"),
    "vc2-6c-16gb": ("vps-vultr-vc2-6c-16gb", "vps-tier-6c-16gb"),
    "vc2-8c-32gb": ("vps-vultr-vc2-8c-32gb",),
    "vc2-16c-64gb": ("vps-vultr-vc2-16c-64gb",),
    "vc2-24c-96gb": ("vps-vultr-vc2-24c-96gb",),
}


def vultr(payload, url):
    plans = (payload or {}).get("plans")
    _require_catalog_list(plans, "Invalid Vultr plans catalog")
    by_key = _products_by_key()
    for plan in plans:
        if not isinstance(plan, dict) or plan.get("type") != "vc2":
            continue
        pid = str(plan.get("id") or "")
        spu_keys = _VULTR_PLANS.get(pid)
        if not spu_keys:
            continue
        try:
            cost = number(plan.get("monthly_cost"))
        except (ValueError, ArithmeticError):
            continue
        if cost <= 0:
            continue
        cents = rounded(cost * 100)
        for spu_key in spu_keys:
            if product := by_key.get(spu_key):
                yield market(
                    product,
                    "USD",
                    cents,
                    "in_stock",
                    "https://www.vultr.com/pricing/",
                    delivery="VPS 月付",
                    merchant_key=f"vultr:{pid}",
                    tax_note="Vultr VC2 常规实例官方月付标价",
                )


_LINODE_PLANS = {
    "g6-nanode-1": ("vps-linode-nanode-1gb", "vps-tier-1c-1gb"),
    "g6-standard-1": ("vps-linode-standard-2gb", "vps-tier-1c-2gb"),
    "g6-standard-2": ("vps-linode-standard-4gb", "vps-tier-2c-4gb"),
    "g6-standard-4": ("vps-linode-standard-8gb", "vps-tier-4c-8gb"),
    "g6-standard-6": ("vps-linode-standard-16gb", "vps-tier-6c-16gb"),
    "g6-standard-8": ("vps-linode-standard-32gb",),
    "g6-standard-16": ("vps-linode-standard-64gb",),
    "g6-standard-20": ("vps-linode-standard-96gb",),
}


def linode(payload, url):
    items = (payload or {}).get("data")
    _require_catalog_list(items, "Invalid Linode types catalog")
    by_key = _products_by_key()
    for item in items:
        if not isinstance(item, dict) or item.get("class") not in (
            "nanode",
            "standard",
        ):
            continue
        tid = str(item.get("id") or "")
        spu_keys = _LINODE_PLANS.get(tid)
        if not spu_keys:
            continue
        monthly = (item.get("price") or {}).get("monthly")
        try:
            cost = number(monthly)
        except (ValueError, ArithmeticError):
            continue
        if cost <= 0:
            continue
        cents = rounded(cost * 100)
        for spu_key in spu_keys:
            if product := by_key.get(spu_key):
                yield market(
                    product,
                    "USD",
                    cents,
                    "in_stock",
                    "https://www.linode.com/pricing/",
                    delivery="VPS 月付",
                    merchant_key=f"linode:{tid}",
                    tax_note="Akamai Linode 官方标准实例月付标价",
                )


_LIGHTSAIL_BUNDLES = {
    "USE1-BundleUsage:1GB": ("vps-lightsail-linux-1gb",),
    "USE1-BundleUsage:2GB": ("vps-lightsail-linux-2gb", "vps-tier-2c-2gb"),
    "USE1-BundleUsage:4GB": ("vps-lightsail-linux-4gb", "vps-tier-2c-4gb"),
}


def aws_lightsail(payload, url):
    products_map = (payload or {}).get("products")
    ondemand = ((payload or {}).get("terms") or {}).get("OnDemand")
    if not all(isinstance(section, dict) for section in (products_map, ondemand)):
        raise ValueError("Invalid AWS Lightsail pricing catalog")
    by_key = _products_by_key()
    for sku, item in products_map.items():
        if not isinstance(item, dict):
            continue
        attrs = item.get("attributes") or {}
        usage = str(attrs.get("usagetype") or "")
        desc = str(attrs.get("groupDescription") or "")
        if "Windows" in desc or "IPv6" in desc:
            continue
        spu_keys = _LIGHTSAIL_BUNDLES.get(usage)
        if not spu_keys:
            continue
        term_entry = next(iter((ondemand.get(sku) or {}).values()), None)
        if not isinstance(term_entry, dict):
            continue
        dim = next(iter((term_entry.get("priceDimensions") or {}).values()), None)
        usd_hr = ((dim or {}).get("pricePerUnit") or {}).get("USD")
        try:
            hr = number(usd_hr)
        except (ValueError, ArithmeticError):
            continue
        if hr <= 0:
            continue
        cents = rounded(hr * 744 * 100)
        for spu_key in spu_keys:
            if product := by_key.get(spu_key):
                yield market(
                    product,
                    "USD",
                    cents,
                    "in_stock",
                    "https://aws.amazon.com/lightsail/pricing/",
                    delivery="VPS 月付",
                    merchant_key=f"aws_lightsail:{usage}",
                    tax_note="AWS Lightsail us-east-1 Linux 标准套餐月上限价（744小时封顶）",
                )


_OVH_PLANS = {
    "vps-starter-1-2-20": ("vps-ovh-starter-1c-2gb", "vps-tier-1c-2gb"),
    "vps-essential-2-4-80": ("vps-ovh-essential-2c-4gb", "vps-tier-2c-4gb"),
    "vps-comfort-4-8-160": ("vps-tier-4c-8gb",),
}


def ovh_vps(payload, url):
    plans = (payload or {}).get("plans")
    _require_catalog_list(plans, "Invalid OVH VPS catalog")
    by_key = _products_by_key()
    for plan in plans:
        if not isinstance(plan, dict):
            continue
        code = str(plan.get("planCode") or "")
        spu_keys = _OVH_PLANS.get(code)
        if not spu_keys:
            continue
        monthly_price = None
        for p in plan.get("pricings") or ():
            if not isinstance(p, dict):
                continue
            if (
                p.get("mode") == "default"
                and "renew" in (p.get("capacities") or ())
                and p.get("interval") == 1
                and p.get("intervalUnit") == "month"
            ):
                monthly_price = p.get("price")
                break
        if monthly_price is None:
            continue
        try:
            raw = number(monthly_price)
        except (ValueError, ArithmeticError):
            continue
        if raw <= 0:
            continue
        cents = rounded(raw / Decimal(1000000))
        for spu_key in spu_keys:
            if product := by_key.get(spu_key):
                yield market(
                    product,
                    "USD",
                    cents,
                    "in_stock",
                    "https://us.ovhcloud.com/vps/",
                    delivery="OVHcloud 月付",
                    merchant_key=f"ovh_vps:{code}",
                    tax_note="OVHcloud US 官网月付续费标价",
                )
