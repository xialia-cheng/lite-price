import json
import logging
import re
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert

from app.catalog.card_candidates import ACG_CANDIDATES, DUJIAO_CANDIDATES
from app.catalog.domestic import DOMESTIC_GUEST_HOSTS, DOMESTIC_POST_HOSTS
from app.collectors.official import OFFICIAL_SITES
from app.core.config import Settings, settings, valid_review_base
from app.core.schema import app_meta, categories, sources, spu
from app.core.security import now
from app.life_deals import FEED_NAMES, LIFE_URLS

logger = logging.getLogger(__name__)
DATA = Path(__file__).resolve().parents[2] / "data"
CATEGORIES = yaml.safe_load((DATA / "categories.yaml").read_text())
PRODUCTS = yaml.safe_load((DATA / "spu_mapping.yaml").read_text())["spus"]
LIBRARY = json.loads((DATA / "student_perks.json").read_text())


def library(t):
    return {
        **LIBRARY,
        "perks": [
            {
                **p,
                "stale": p["status"] == "unverified"
                or t > p["checked_at"] + 86400 * p["maintain_cycle_days"],
            }
            for p in LIBRARY["perks"]
        ],
    }


DIY_OPTIONAL_HOSTS = {
    **DOMESTIC_GUEST_HOSTS,
    "qy91": "qy.91qy.cn",
    "xmfaka": "vip.xmfaka.vip",
    "yichuang": "shop.yichuangquanyi.com",
    "qcqcq": "qc.qcqcq.com",
}

DIY_HOSTS = {
    **DIY_OPTIONAL_HOSTS,
    "cccsup": "vip.cccsup.com",
    "dayu": "vip.dayu22.cn",
    "wyhao68": "vip.wyhao68.cn",
    "yike": "shop.yikequanyi.com",
}

DIY_PATH = "/front/goods/goods_list"

# One source per shop so leases, daily limits and failures stay independent.
GUEST_HOSTS = {
    "kbb_xmang": "xmang.cc",
    "kkam": "vip.kkam.cn",
    **DIY_HOSTS,
    **DOMESTIC_POST_HOSTS,
}
# Unlike the fixed DIY shops these templates have no verified deployment by default.
CARD_PATHS = {
    "dujiao_next": "/api/v1/public/products",
    "acg_faka": "/user/api/index/commodity",
}
# These former HTML sources retain their historical rows and foreign keys;
# only one keyword-search protocol per shop can be scheduled.
MIGRATED_CARD_HOSTS = (
    "aisou.pro",
    "caowo.store",
    "douyiner.cn",
    "feifei.shop",
    "fk.gptcz.cc",
    "fk.gptkt.pro",
    "gemini91.shop",
    "nikoers.com",
    "shop.bmoplus.com",
    "shihuiai.cn",
    "tehuio.com",
    "zhanghao66.com",
    "zzshu.com",
)
# No filtered guest HTML search verified for these shops. Do not allow a stale
# CARD_HTML_SEARCHES entry to re-activate the old URL alongside a JSON collector.
RETIRED_HTML_HOSTS = (
    "98-xj.com",
    "ac-card.org",
    "burstpro-ai.online",
    "card.kxandyou.com",
    "fk.txspvip.xyz",
    "geekaihub.com",
    "kapay.shop",
    "morimm.com",
    "shop.auto-subscribe.com",
)
MIGRATED_HTML_KEYS = frozenset(
    "card_" + host.replace(".", "_").replace("-", "_")
    for host in (*MIGRATED_CARD_HOSTS, *RETIRED_HTML_HOSTS)
)
ACG_FAKA_HOSTS = {
    "acg_faka_" + host.replace(".", "_").replace("-", "_"): host
    for host in (
        *MIGRATED_CARD_HOSTS,
        *ACG_CANDIDATES,
        "123456787kelie.top",
        "acg.nbcode.xyz",
        "ai666.dnxb.cc",
        "ai666.id",
        "faka.redeemai.me",
        "faka.redeemgpt.com",
        "fk.ybkjs.top",
        "gmail1888.com",
        "hiemail.store",
        "shop.558686.xyz",
        "shop.gpt365.wiki",
        "shopcardai.click",
        "talkai.cyou",
        "web3chirou.com",
        "wiki123.top",
        "yh-mo.xyz",
        "lynnzee.myweb999.cfd",
    )
}
DUJIAO_NEXT_HOSTS = {
    "dujiao_next_" + host.replace(".", "_").replace("-", "_"): host
    for host in DUJIAO_CANDIDATES
}
PUBLIC_PRODUCTS_HOSTS = {
    "public_products_academicgate_org": "academicgate.org",
    "public_products_catcard_uk": "catcard.uk",
}
IKUNLOVE_HOSTS = {"ikunlove_best": "ikunlove.best"}
AI_CARD_HOSTS = {
    **DUJIAO_NEXT_HOSTS,
    **ACG_FAKA_HOSTS,
    **PUBLIC_PRODUCTS_HOSTS,
    **IKUNLOVE_HOSTS,
}
AI_CARD_KEYS = {host: key for key, host in AI_CARD_HOSTS.items()}
AI_CARD_PATHS = {
    **dict.fromkeys(DUJIAO_NEXT_HOSTS, CARD_PATHS["dujiao_next"]),
    **dict.fromkeys(ACG_FAKA_HOSTS, CARD_PATHS["acg_faka"]),
    **dict.fromkeys(PUBLIC_PRODUCTS_HOSTS, "/api/products"),
    **dict.fromkeys(IKUNLOVE_HOSTS, "/api/shop/products"),
}
AI_CARD_URLS = {
    key: f"https://{host}{AI_CARD_PATHS[key]}" for key, host in AI_CARD_HOSTS.items()
}
# 16688 is a hosted card-shop platform: many shops share one host, so the
# shop code (not the host) identifies a source. One source per shop keeps
# leases, daily limits and failures independent, as with self-hosted shops.
SHOP16688_HOST = "www.16688.com.cn"
SHOP16688_SHOPS = {
    "shop16688_aizuidijia": "AIZUIDIJIA",
    "shop16688_s229772": "S229772",
    "shop16688_s531753": "S531753",
    "shop16688_aidp": "AIDP",
    "shop16688_mengze": "MENGZE",
}
SHOP16688_URLS = {
    key: f"https://{SHOP16688_HOST}/shop/{shop_no}"
    for key, shop_no in SHOP16688_SHOPS.items()
}
# HTML storefronts require positive evidence of anonymous server-side filtering.
# No current HTML deployment qualifies. Preserve support for future vetted shops.
HTML_CARD_HOSTS: dict[str, str] = {}
HTML_CARD_KEYS = {host: key for key, host in HTML_CARD_HOSTS.items()}
GUEST_SOURCES = (
    frozenset(GUEST_HOSTS)
    | frozenset(CARD_PATHS)
    | frozenset(HTML_CARD_HOSTS)
    | frozenset(AI_CARD_HOSTS)
    | frozenset(SHOP16688_SHOPS)
)


def html_search(key):
    """No inferred routes, unfiltered homepages, arbitrary URLs or query overrides."""
    host = HTML_CARD_HOSTS[key]
    try:
        config = json.loads(settings.card_html_searches)
    except (ValueError, RecursionError) as exc:
        raise ValueError("Invalid HTML search configuration") from exc
    if not isinstance(config, dict):
        raise TypeError("Invalid HTML search configuration")
    if host not in config:
        return None
    spec = config[host]
    if (
        not isinstance(spec, dict)
        or set(spec) != {"template", "path", "keyword", "currency"}
        or spec["template"] not in ("dujiao_classic", "kami_web")
        or spec["currency"] != "CNY"
        or spec["keyword"]
        not in ("q", "s", "keyword", "keywords", "search", "query", "name")
        or not isinstance(spec["path"], str)
        or not re.fullmatch(
            r"/(?:(?:goods|products?|items?|shop)/)?(?:search|goods|products?|items?)(?:[.]html)?/?",
            spec["path"],
        )
    ):
        raise ValueError("Expected a public CNY HTML search")
    return "https://" + host + spec["path"], spec["template"], spec["keyword"]


def validate_card_url(key, url):
    """Require one operator-approved public HTTPS search URL; no credentials or overrides."""
    host = urlsplit(url).hostname or ""
    if key in SHOP16688_URLS:
        if url != SHOP16688_URLS[key]:
            raise ValueError("Unexpected public 16688 shop URL")
        return host
    if key in AI_CARD_URLS:
        if url != AI_CARD_URLS[key]:
            raise ValueError("Unexpected public AI search URL")
        return host
    if (
        key not in CARD_PATHS
        or url != getattr(settings, key + "_url")
        or url != f"https://{host}{CARD_PATHS[key]}"
        or len(host) > 253
        or not re.fullmatch(
            r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host
        )
        or host.endswith(
            (".localhost", ".local", ".internal", ".lan", ".home", ".arpa")
        )
        or host in GUEST_HOSTS.values()
        or host in AI_CARD_KEYS
        and url != AI_CARD_URLS[AI_CARD_KEYS[host]]
        or getattr(settings, key + "_currency") != "CNY"
    ):
        raise ValueError("Expected verified public CNY card search URL")
    return host


VALIDATORS = {"otter_github", "tokenprice"}
# Aggregated reference floors and community headlines: visible for inspection, never rankable.
REFERENCE = {"otter", "aiapiprice", "real_api_pricing", *LIFE_URLS}
# Relay prices expire in three hours. Keep the worker and source table in sync.
CUSTOM_RELAYS = {"zivv", "onehop"}
TIER_B_SOURCES = frozenset({"new_api", "sub2api", "sinan", *CUSTOM_RELAYS})
TRANSIT_PATH = "/api/public/transit/v1/snapshot"


def relay_protocol(key):
    for protocol in ("new_api", "sub2api"):
        if key == protocol or key.startswith(protocol + "_"):
            return protocol
    return None


def hourly_source(key):
    return key in TIER_B_SOURCES or relay_protocol(key) is not None


def relay_endpoints():
    """One stable key per host, independent of list order. Preserve legacy IDs."""
    base = settings.new_api_base.rstrip("/")
    out = {
        "new_api": [base + "/api/status", base + "/api/pricing"] if base else [],
        "sub2api": [settings.sub2api_pricing_url]
        if settings.sub2api_pricing_url
        else [],
    }
    used = {
        urlsplit(paths[0]).hostname
        for paths in out.values()
        if paths and valid_review_base(paths[0])
    }
    for protocol, hosts in (
        ("new_api", settings.new_api_bases),
        ("sub2api", settings.sub2api_bases),
    ):
        for n, entry in enumerate(hosts.split(",")):
            if not entry.strip():
                continue
            host = entry.strip().lower().removeprefix("https://").removesuffix("/")
            # Reject URL components, IP literals and private domain suffixes.
            origin = "https://" + host
            if not re.fullmatch(
                r"[a-z0-9.-]+\.[a-z]{2,63}", host
            ) or not valid_review_base(origin):
                # Never persist or log a malformed entry (may contain credentials).
                out[f"{protocol}_invalid_{n}"] = [""]
                continue
            if host in used:
                continue
            used.add(host)
            paths = (
                ("/api/status", "/api/pricing")
                if protocol == "new_api"
                else (TRANSIT_PATH,)
            )
            out[protocol + "_" + host.replace(".", "_")] = [
                origin + path for path in paths
            ]
    return out


_NEW_OPEN_PUBLIC = (
    "gog",
    "shadeform",
    "vast_ai",
    "dnsimple",
    "namecom",
    "vultr",
    "linode",
    "aws_lightsail",
    "ovh_vps",
)

OPEN = {
    *OFFICIAL_SITES,
    "frankfurter",
    "openrouter",
    "litellm",
    "models_dev",
    "sinan",
    "mofcloud",
    "united_compute",
    "genai_prices",
    "steam",
    "cheapshark",
    "porkbun",
    *_NEW_OPEN_PUBLIC,
}


def validate_url(key, url):
    """Reject unsafe or obsolete paths before the scheduler sees them."""
    u = urlsplit(url)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.username is not None
        or u.password is not None
        or u.port == 0
        or "?" in url
        or "#" in url
        or "\\" in url
        or "%" in u.netloc
        or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url)
    ):
        raise ValueError("Expected public HTTPS URL without credentials")
    if (
        key in {"porkbun", "tokenprice", *CUSTOM_RELAYS, *_NEW_OPEN_PUBLIC}
        and url != Settings.model_fields[key + "_url"].default
    ):
        raise ValueError("Unexpected public pricing URL")
    if key in OFFICIAL_SITES and url != OFFICIAL_SITES[key].url:
        raise ValueError("Unexpected official subscription page")
    if relay_protocol(key) and not valid_review_base(url):
        raise ValueError("Invalid public relay URL")
    if key in HTML_CARD_HOSTS:
        search = html_search(key)
        if not search or url != search[0]:
            raise ValueError("Unexpected HTML search URL")
    elif key in CARD_PATHS or key in AI_CARD_HOSTS or key in SHOP16688_SHOPS:
        validate_card_url(key, url)
    elif (
        u.hostname.rstrip(".") in HTML_CARD_KEYS
        or u.hostname.rstrip(".") in AI_CARD_KEYS
    ):
        raise ValueError("Shop endpoints require a rate-limited guest adapter")
    if key in LIFE_URLS and url not in LIFE_URLS[key]:
        raise ValueError("Unexpected public feed URL")
    if key in DIY_HOSTS and url != "https://" + DIY_HOSTS[key] + DIY_PATH:
        raise ValueError("Unexpected DIY guest search URL")
    if key in GUEST_HOSTS and u.hostname != GUEST_HOSTS[key]:
        raise ValueError("Unexpected shop host")
    if key in ("kkam", "kbb_xmang", *DOMESTIC_POST_HOSTS) and url.rstrip("/") not in (
        "https://" + GUEST_HOSTS[key],
        "https://" + GUEST_HOSTS[key] + "/inside/getGoods",
    ):
        raise ValueError("Unexpected KKAM guest search URL")
    if u.hostname.rstrip(".") in GUEST_HOSTS.values() and key not in GUEST_HOSTS:
        raise ValueError("Shop endpoints require a rate-limited guest adapter")
    if key == "aiprice" and u.hostname not in (
        "aiprice.club",
        "www.aiprice.club",
        "raw.githubusercontent.com",
    ):
        raise ValueError("Invalid AI price host")


def endpoints(*, invalid=None):
    optional_official = {
        "official_midjourney": settings.official_midjourney_enabled,
        "official_perplexity": settings.official_perplexity_enabled,
    }
    urls = {
        **{
            key: [site.url] if optional_official.get(key, True) else []
            for key, site in OFFICIAL_SITES.items()
        },
        **{
            key: [url] if (url := getattr(settings, key + "_url")) else []
            for key in (
                "frankfurter",
                "zivv",
                "onehop",
                "openrouter",
                "sinan",
                "mofcloud",
                "united_compute",
                "genai_prices",
                "real_api_pricing",
                *LIFE_URLS,
                "steam",
                "cheapshark",
                "porkbun",
                *_NEW_OPEN_PUBLIC,
                "otter",
                "otter_github",
                "tokenprice",
                *GUEST_HOSTS,
                *CARD_PATHS,
            )
        },
        "aiapiprice": [
            x
            for x in (settings.aiapiprice_url, settings.aiapiprice_subscriptions_url)
            if x
        ],
        "aiprice": [
            x for x in (settings.aiprice_lowest_url, settings.aiprice_official_url) if x
        ],
        "litellm": [
            "https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json"
        ],
        "models_dev": ["https://models.dev/api.json"],
        **relay_endpoints(),
    }
    # A public default URL alone never activates a signed source. A missing
    # per-shop key is a configuration choice, not a failed network probe.
    for key in DIY_HOSTS:
        if not getattr(settings, key + "_sign_key").get_secret_value().strip():
            urls[key] = []
    # Suppress a duplicate legacy URL for a built-in site. Its old row is
    # disabled by sync; attempts still share the same persisted domain quota.
    for legacy in CARD_PATHS:
        if urls[legacy] and urls[legacy][0] in AI_CARD_URLS.values():
            urls[legacy] = []
    urls.update({key: [url] for key, url in AI_CARD_URLS.items()})
    urls.update({key: [url] for key, url in SHOP16688_URLS.items()})
    for key in HTML_CARD_HOSTS:
        try:
            search = html_search(key)
            if search:
                urls[key] = [search[0]]
        except (ValueError, TypeError):
            urls[key] = []
            if invalid is not None:
                invalid.add(key)
    # Keep invalid keys visible to the dashboard and their history intact.
    # An invalid member of a multi-part feed quarantines the whole source.
    for key, paths in urls.items():
        try:
            for url in paths:
                validate_url(key, url)
        except ValueError:
            urls[key] = []
            if invalid is not None:
                invalid.add(key)
    return urls


def upsert(db, table, keys, values):
    stmt = insert(table).values(**values)
    db.execute(
        stmt.on_conflict_do_update(
            index_elements=keys, set_={k: v for k, v in values.items() if k not in keys}
        )
    )


def meta(db, key, default=None):
    return db.scalar(select(app_meta.c.value).where(app_meta.c.key == key)) or default


def set_meta(db, key, value):
    upsert(db, app_meta, ["key"], {"key": key, "value": str(value)})


def sync_catalog(db):
    existing_categories = {r.key: r for r in db.execute(select(categories))}
    pending = {row["key"]: row for row in CATEGORIES}
    done = set()
    while pending:
        level = [
            k
            for k, v in pending.items()
            if v["parent_key"] is None or v["parent_key"] in done
        ]
        if not level:
            raise ValueError("Invalid category hierarchy")
        for k in level:
            values = pending.pop(k)
            old = existing_categories.get(k)
            if old is None or any(
                getattr(old, field) != value for field, value in values.items()
            ):
                upsert(db, categories, ["key"], values)
            done.add(k)
    existing_products = {r.id: r for r in db.execute(select(spu))}
    t = now()
    for product in PRODUCTS:
        fields = {
            k: product[k] for k in ("id", "category_key", "spec", "name", "risk_level")
        }
        row = existing_products.get(product["id"])
        if (
            row
            and all(getattr(row, k) == v for k, v in fields.items())
            and row.status == "active"
        ):
            continue
        upsert(
            db,
            spu,
            ["id"],
            dict(
                **fields,
                is_standard=1,
                status="active",
                created_at=row.created_at if row else t,
                updated_at=t,
            ),
        )
    db.execute(
        update(spu)
        .where(spu.c.id.not_in([p["id"] for p in PRODUCTS]), spu.c.status != "archived")
        .values(status="archived")
    )
    if meta(db, "manual_version") != str(LIBRARY["version"]):
        set_meta(db, "manual_version", LIBRARY["version"])


def sync(db, source_key=None):
    if source_key is None:
        sync_catalog(db)
    notes = {
        **{
            key: (
                f"{site.attribution} · 韩区官方价（KRW 原币，换算仅供参考）/ US 公开订阅价 · {site.url}"
                if key in ("official_chatgpt", "official_netflix_us")
                else f"{site.attribution} · {site.region} 公开订阅价 · {site.url}"
            )
            for key, site in OFFICIAL_SITES.items()
        },
        "aiprice": "AI价网 · https://aiprice.club/ · CC BY-NC 4.0 · https://creativecommons.org/licenses/by-nc/4.0/ （筛选、价格换算与统计）",
        "litellm": "BerriAI/LiteLLM · 只读价格数据文件",
        "models_dev": "models.dev · MIT",
        "zivv": "Zivv · 公开模型单价（USD）",
        "onehop": "OneHop · 公开模型单价（USD）",
        "new_api": "New API · 公开定价",
        "sub2api": "Sub2API · 公开定价",
        "frankfurter": "Frankfurter · USD/CNY、KRW/CNY 公开参考汇率",
        "openrouter": "OpenRouter · 模型公开输入价",
        "sinan": "Sinan Compute · 中转模型参考价（fx/floor/rows）",
        "mofcloud": "MofCloud · 单卡小时价",
        "united_compute": "United Compute · https://unitedcompute.ai/gpu-price-tracker · CC BY 4.0 · 单卡小时价",
        "genai_prices": "pydantic/genai-prices · MIT · 官方模型输入价",
        "aiapiprice": "别买贵 aiapiprice.com · llms.txt 订阅参考底价",
        "real_api_pricing": (
            "Fei-Craft/real-api-pricing · MIT，含 CC BY 4.0 上游"
            "（mahonzhan@gmail.com）· 订阅真实单价参考"
        ),
        "xianbao": "线报酷 · 生活优惠线索，来源及发布时间见原文",
        "v2ex_free": "V2EX · 免费赠送节点，社区帖子非商品报价",
        **{k: f"{name} · 公开优惠线索，非商品报价" for k, name in FEED_NAMES.items()},
        "steam": "Steam · 商店地区价",
        "cheapshark": "CheapShark · Steam 美元商店价",
        "gog": "GOG · 国区人民币官方直购价",
        "shadeform": "Shadeform · GPU 云市场单卡按量小时价",
        "vast_ai": "Vast.ai · 已认证可租单卡市场实时小时价",
        "otter": "水獭 shuita.xyz · llms.txt 订阅参考底价（署名引用）",
        "otter_github": "水獭 GitHub 同步 · 仅校验",
        "tokenprice": "TokenPrice · https://tokenprice.cc/relay/gpt · 人民币/百万词元，仅校验",
        "porkbun": "Porkbun · 非溢价域名公开注册及续费年价（不含优惠码）",
        "dnsimple": "DNSimple · 公开 TLD 列表标准注册及续费年价",
        "namecom": "Name.com · 公开标准域名注册年价",
        "vultr": "Vultr · 常规云主机官方月付价",
        "linode": "Akamai Linode · 标准云主机官方月付价",
        "aws_lightsail": "AWS Lightsail · Linux 套餐月上限价",
        "ovh_vps": "OVHcloud US · VPS 官方月付续费价",
        "dujiao_next": "Dujiao-Next · 会员游客展示价",
        "acg_faka": "acg-faka · 会员游客展示价",
        **{key: f"{host} · 会员游客展示价" for key, host in GUEST_HOSTS.items()},
        **{key: f"{host} · 会员游客展示价" for key, host in AI_CARD_HOSTS.items()},
        **{
            key: f"16688 {shop_no} · 会员游客展示价"
            for key, shop_no in SHOP16688_SHOPS.items()
        },
        **{
            key: f"{host} · 公开网页游客展示价" for key, host in HTML_CARD_HOSTS.items()
        },
    }
    invalid = set()
    registered = endpoints(invalid=invalid)
    # Retain source IDs for historical quote/run foreign keys.
    retired = update(sources).where(
        sources.c.key.not_in(registered),
        (sources.c.enabled != 0) | (sources.c.health != "disabled"),
    )
    if source_key is not None:
        retired = retired.where(sources.c.key == source_key)
    db.execute(retired.values(enabled=0, health="disabled"))

    for key, urls in registered.items():
        if source_key is not None and key != source_key:
            continue
        # Removing a key disables scheduling, not the identity on historical
        # quotes. Use the registry's allow-listed origin, never an invalid URL.
        if urls:
            host = urlsplit(urls[0]).netloc
        elif key == "aiprice":
            host = "aiprice.club"
        else:
            host = DIY_HOSTS.get(key, key.replace("_", "-") + ".invalid")
        enabled = bool(urls) and settings.collector_enabled
        old = db.execute(select(sources).where(sources.c.key == key)).first()
        relay = relay_protocol(key)
        if relay and key != relay:
            notes[key] = f"{host} · {notes[relay]}"
        values = {
            "key": key,
            "name": notes[key].split(" ·")[0],
            "type": relay
            if relay
            else "kawang"
            if key in GUEST_SOURCES
            else "open_data",
            "trust_tier": "T1"
            if key in OPEN
            else "T4"
            if key in VALIDATORS | REFERENCE
            else "T2",
            "price_type": "guest_display"
            if key in GUEST_SOURCES
            else "reference"
            if key in VALIDATORS | REFERENCE
            else "official",
            "base_url": "https://" + host,
            "license_note": notes[key],
            "attribution": f"{notes[key]} ({host})",
            "schedule_tier": "B" if hourly_source(key) else "A",
            "enabled": enabled,
            "health": (old.health if old and old.enabled else "degraded")
            if enabled
            else "disabled",
        }
        if old and old.last_error == "probe_unavailable":
            # This persisted opt-out is stronger than a routine refresh, even
            # if COLLECTOR_ENABLED was toggled off and on between restarts.
            values.update(
                enabled=False, health="disabled", last_error="probe_unavailable"
            )
            if meta(db, "pending:" + key) == "1":
                set_meta(db, "pending:" + key, 0)
        elif key in invalid:
            # Do not persist the offending URL or echo potentially sensitive values.
            if source_key is None or not old or old.last_error != "invalid_source_url":
                logger.warning(
                    json.dumps({"event": "invalid_source_url", "source": key})
                )
            values.update(
                health="degraded", enabled=False, last_error="invalid_source_url"
            )
            if meta(db, "pending:" + key) == "1":
                set_meta(db, "pending:" + key, 0)
        elif old and old.last_error == "invalid_source_url":
            values["last_error"] = None
        if key in DIY_HOSTS and not urls and key not in invalid:
            # Drop an old manual request, otherwise dispatch retries it every 15s.
            if meta(db, "pending:" + key) == "1":
                set_meta(db, "pending:" + key, 0)
            if old and old.last_error == "diy_key_unavailable":
                values["last_error"] = None
        # Catalog refresh is not authorization to promote a quarantined feed.
        if old and old.trust_tier in ("T3", "T4", "T5"):
            values["trust_tier"] = max(old.trust_tier, values["trust_tier"])
        if old and old.price_type == "reference":
            values["price_type"] = "reference"
        if old is None or any(
            getattr(old, field) != value for field, value in values.items()
        ):
            upsert(db, sources, ["key"], values)
