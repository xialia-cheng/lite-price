"""Public JSON only. Return typed records, never authenticated sessions."""

import random
import time
from datetime import datetime
from decimal import Decimal
from threading import Lock
from urllib.parse import urlsplit

import httpx

from app.pricing.kernel import relay, rounded


class Adapter:
    lock = Lock()
    last = {}

    def __init__(self, client, clock=time.monotonic, sleep=time.sleep):
        self.client, self.clock, self.sleep = client, clock, sleep

    def read(self, url):
        domain = urlsplit(url).hostname
        for delay in (5, 20, 60, None):
            with self.lock:
                wait = self.last.get(domain, -2) + 2 - self.clock()
                if wait > 0:
                    self.sleep(wait)
                self.last[domain] = self.clock()
            try:
                response = self.client.get(
                    url,
                    timeout=30,
                    follow_redirects=False,
                    headers={
                        "User-Agent": "LitePrice/1.0 (public price reader)",
                        "Accept": "application/json",
                    },
                )
                response.raise_for_status()
                return response.json()
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code < 500 or delay is None:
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


def aiprice(payload, official=False):
    rows = items(payload)
    updated = None
    if isinstance(payload, dict):
        if payload.get("count", len(rows)) != len(rows):
            raise ValueError("Incomplete snapshot")
        if payload.get("updated_at"):
            stamp = datetime.fromisoformat(payload["updated_at"])
            if not stamp.tzinfo:
                raise ValueError("Missing time zone")
            updated = int(stamp.timestamp())
    for row in rows:
        name = (
            row.get("plan" if official else "product")
            or row.get("title")
            or row.get("product_name")
            or row.get("product_key")
        )
        if not name:
            raise ValueError("Missing product")
        url = row.get("url") or row.get("source_url") or ""
        link = urlsplit(url)
        slug = (
            link.path.rstrip("/").split("/")[-1]
            if link.hostname == "aiprice.club"
            else ""
        )
        key = row.get("product_key") or slug or name.lower().replace(" ", "-")
        if official:
            amount = row.get(
                "cheapest_cny", row.get("price_cny", row.get("lowest_cny"))
            )
            region = row.get("cheapest_region") or row.get("region", "unknown")
            yield (
                "official",
                dict(
                    product_key=key,
                    region=region,
                    currency="CNY",
                    channel="app_store"
                    if "app store" in region.lower()
                    else "official",
                    price_minor=rounded(Decimal(str(amount)) * 100),
                    checked_at=updated,
                ),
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
                    credential=sensitive or bool(row.get("credential")),
                    price_cents=rounded(Decimal(str(row["lowest_cny"])) * 100),
                ),
            )


def official_models(payload, models_dev):
    if models_dev:
        pairs = (
            (model_id, model.get("cost", {}).get("input"))
            for provider in payload.values()
            for model_id, model in provider.get("models", {}).items()
            if provider["id"] in ("openai", "anthropic", "google", "deepseek", "xai")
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
            dict(
                product_key=key,
                region="global",
                channel="api",
                currency="USD",
                input_per_m=rate,
                price_minor=rounded(rate * 100),
            ),
        )


def relay_prices(status, pricing, sub=False):
    info = status.get("data", status)
    if not isinstance(info, dict):
        info = status
    recharge = info.get("recharge_price", info.get("price", 7.3))
    groups = pricing.get("group_ratio") or {"default": 1}
    for row in items(pricing):
        model = row.get("model_key" if sub else "model_name") or row.get("model")
        if not model or "model_ratio" not in row:
            continue
        for group in row.get("enable_groups") or [row.get("group_name", "default")]:
            if group not in groups and "group_ratio" not in row:
                continue
            values = dict(
                recharge_price=row.get("recharge_price", recharge),
                group_ratio=row.get("group_ratio", groups.get(group)),
                model_ratio=row["model_ratio"],
                completion_ratio=row.get("completion_ratio", 1),
                cache_ratio=row.get("cache_ratio"),
                sponsored=bool(row.get("sponsored")),
                self_operated=bool(row.get("self_operated")),
            )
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
                    availability=row.get("availability"),
                ),
            )


def collect(key, urls, client, official_url=""):
    adapter = Adapter(client)
    payloads = [adapter.read(url) for url in urls]
    if key == "aiprice":
        return [
            entry
            for url, p in zip(urls, payloads)
            for entry in aiprice(p, url == official_url)
        ]
    if key in ("litellm", "models_dev"):
        return list(official_models(payloads[0], key == "models_dev"))
    if key == "new_api":
        return list(relay_prices(*payloads))
    if key == "sub2api":
        return list(relay_prices(payloads[0], payloads[0], True))
    raise ValueError("Unknown source")
