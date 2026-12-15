"""Opt-in, anonymous first-page searches; no accounts, checkout or SKU detail calls."""

import re
import unicodedata
from urllib.parse import quote

from app.catalog.registry import validate_card_url

from .membership import PublicListingsUnavailable, membership_rows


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
            if not _public(item) or item.get("is_active") is not True:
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
            yield entry


def collect(adapter, key, urls, keywords, quality):
    if len(urls) != 1:
        raise ValueError("Expected one public card search URL")
    endpoint = urls[0]
    host = validate_card_url(key, endpoint)
    unique = {}
    for keyword in keywords:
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
