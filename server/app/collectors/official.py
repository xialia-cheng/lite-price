"""Pinned first-party subscription pages. Never fill a missing price from a fallback."""

import re
from dataclasses import dataclass
from decimal import Decimal
from html.parser import HTMLParser
from unicodedata import normalize
from urllib.parse import quote


@dataclass(frozen=True)
class Site:
    attribution: str
    url: str
    region: str = "US"
    channel: str = "official"


# Each app's developer lists their own in-app purchases. Keep these separate
# from ordinary monthly cards and from web prices, even when amounts coincide.
# SKU labels and developer IDs reviewed 2026-12-16; prices always come from HTML.
STORE_APPS = {
    "tencent": (
        "腾讯视频",
        "腾讯视频-雪中悍刀行-独播/id458318329",
        {
            "腾讯视频VIP连续包月": "tencent-video-recurring",
        },
    ),
    "youku": (
        "优酷",
        "优酷视频-无声的回响-独播/id336141475",
        {
            "优酷视频连续包月VIP会员": "youku-recurring",
            "优酷VIP连续包月": "youku-recurring",
            "月度VIP": "youku",
            "SVIP会员连续包月": "youku-svip-recurring",
        },
    ),
    "bilibili": (
        "哔哩哔哩",
        "哔哩哔哩-弹幕番剧直播高清视频/id736536022",
        {
            "连续包月大会员": "bilibili-recurring",
        },
    ),
    "mango": (
        "芒果TV",
        "芒果tv/id629774477",
        {
            "连续包月": "mango-tv-vip-recurring",
        },
    ),
    "qqmusic": (
        "QQ音乐",
        "qq音乐-听我想听/id414603431",
        {
            "豪华绿钻连续包月": "qq-music-green-deluxe-recurring",
        },
    ),
    "netease": (
        "网易云音乐",
        "网易云音乐-数亿音乐畅听/id590338362",
        {
            "连续包月黑胶VIP": "netease-cloud-black-vip-recurring",
            "黑胶VIP连续包月": "netease-cloud-black-vip-recurring",
        },
    ),
    "baidu": (
        "百度网盘",
        "百度网盘/id547166701",
        {
            "百度网盘超级会员(1个月)": "baidu-svip",
            "百度网盘自动续费超级会员(1个月)": "baidu-svip-recurring",
        },
    ),
    "wps": (
        "金山办公 WPS",
        "wps-office-智能ai办公助手/id599852710",
        {
            "WPS超级会员1个月": "wps-premium",
            "WPS超级会员连续包月": "wps-premium-recurring",
        },
    ),
    "aliyun": (
        "阿里云盘",
        "阿里云盘/id1494661473",
        {
            "会员连续包月": "aliyun-vip-recurring",
            "阿里云盘会员单月": "aliyun-vip",
            "阿里云盘超级会员单月": "aliyun-svip",
            "超级会员连续包月": "aliyun-svip-recurring",
        },
    ),
    "xunlei": (
        "迅雷",
        "迅雷-高速传输-网盘-4k原画/id1503466530",
        {
            "白金会员连续包月(1个月)": "xunlei-vip-recurring",
            "白金会员连续包月": "xunlei-vip-recurring",
            "1个月白金会员": "xunlei-vip",
            "1个月超级会员": "xunlei-svip",
            "超级会员连续包月(1个月)": "xunlei-svip-recurring",
        },
    ),
    "115": (
        "115生活",
        "115生活/id1446829613",
        {
            "月费VIP": "115-vip",
            "连续包月VIP": "115-vip-recurring",
            "年费VIP": "115-vip-annual",
        },
    ),
    "kugou": (
        "酷狗音乐",
        "酷狗音乐-就是歌多/id472208016",
        {
            "豪华VIP-连续包月": "kugou-deluxe-vip-recurring",
            "连续包月豪华VIP": "kugou-deluxe-vip-recurring",
            "一个月豪华VIP¥18.00": "kugou-deluxe-vip",
        },
    ),
    "kuwo": (
        "酷我音乐",
        "酷我音乐-好音质用酷我/id588673713",
        {
            "豪华VIP-连续包月": "kuwo-deluxe-vip-recurring",
            "酷我音乐豪华VIP自动包月": "kuwo-deluxe-vip-recurring",
        },
    ),
    "ximalaya": (
        "喜马拉雅",
        "喜马拉雅-听书社区-电台有声小说相声评书/id876336838",
        {
            "喜马拉雅会员连续包月": "ximalaya-vip-recurring",
            "会员连续包月": "ximalaya-vip-recurring",
            "1个月喜马拉雅VIP": "ximalaya-vip",
        },
    ),
    "baidu_wenku": (
        "百度文库",
        "百度文库-全能ai内容获取及创作/id426340811",
        {
            "连续包月VIP": "baidu-wenku-vip-recurring",
            "12个月VIP": "baidu-wenku-vip-annual",
        },
    ),
    "weread": (
        "微信读书",
        "微信读书/id952059546",
        {
            "付费会员卡连续包月": "weread-vip-recurring",
            "付费会员月卡 30天畅读全场出版书和有声内容,尊享付费会员专属特权。": "weread-vip",
        },
    ),
    "zhihu": (
        "知乎",
        "知乎/id432274380",
        {
            "盐选会员月卡(1 个月)": "zhihu-yanxuan",
            "盐选会员连续月卡(1 个月)": "zhihu-yanxuan-recurring",
        },
    ),
}

OFFICIAL_SITES = {
    "official_chatgpt": Site(
        "OpenAI ChatGPT · Go / Plus", "https://chatgpt.com/pricing/"
    ),
    "official_chatgpt_pro": Site(
        "OpenAI ChatGPT · Pro 分档",
        "https://help.openai.com/en/articles/9793128-about-chatgpt-pro-tiers",
    ),
    "official_business": Site(
        "OpenAI ChatGPT Business · 原 Team，标准席位/人",
        "https://help.openai.com/en/articles/8792828-chatgpt-business-overview",
    ),
    "official_claude": Site("Anthropic Claude", "https://claude.com/pricing"),
    "official_copilot": Site(
        "GitHub Copilot", "https://docs.github.com/en/copilot/get-started/plans"
    ),
    "official_midjourney": Site(
        "Midjourney",
        "https://docs.midjourney.com/hc/en-us/articles/27870484040333-Comparing-Midjourney-Plans",
    ),
    "official_google": Site(
        "Google Gemini · Google AI Pro / Ultra 5x",
        "https://gemini.google/us/subscriptions/",
    ),
    "official_perplexity": Site("Perplexity", "https://www.perplexity.ai/hub"),
    "official_microsoft": Site(
        "微软中国 Microsoft 365",
        "https://www.microsoft.com/zh-cn/microsoft-365/buy/compare-all-microsoft-365-products",
        "CN",
    ),
    "official_microsoft_us": Site(
        "Microsoft 365 US",
        "https://www.microsoft.com/en-us/microsoft-365/buy/compare-all-microsoft-365-products",
        "US",
    ),
    "official_apple_music_cn": Site(
        "Apple Music 中国区", "https://www.apple.com.cn/apple-music/", "CN"
    ),
    "official_apple_music_us": Site(
        "Apple Music US", "https://www.apple.com/apple-music/", "US"
    ),
    "official_spotify_us": Site(
        "Spotify Premium US", "https://www.spotify.com/us/premium/", "US"
    ),
    "official_netflix_us": Site(
        "Netflix US", "https://help.netflix.com/en/node/24926", "US"
    ),
    **{
        f"official_ios_{key}": Site(
            f"{name} · 中国区 App Store 内购",
            "https://apps.apple.com/cn/app/" + quote(slug),
            "CN",
            "app_store",
        )
        for key, (name, slug, _) in STORE_APPS.items()
    },
}


class _Text(HTMLParser):
    """Ignore embedded JS, styles and non-visible application state."""

    HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")

    def __init__(self, *, mark_headings=False):
        super().__init__()
        self.parts = []
        self.skip = False
        self.mark_headings = mark_headings
        self.lang = ""

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.skip = True
        if tag == "html":
            self.lang = (dict(attrs).get("lang") or "").strip().lower()
        if self.mark_headings and tag in self.HEADINGS:
            self.parts.append("⟪")
        if tag == "li":
            self.parts.append("⟦")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.skip = False
        if self.mark_headings and tag in self.HEADINGS:
            self.parts.append("⟫")
        if tag == "li":
            self.parts.append("⟧")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def _prices(key, text):
    # Capture only explicit amounts with a matching billing period. Never
    # multiply an annualized monthly equivalent or infer a missing tier.
    money = r"([0-9]{1,5}(?:[.][0-9]{1,2})?)"
    if key.startswith("official_ios_"):
        labels = STORE_APPS[key.removeprefix("official_ios_")][2]
        for label, amount in re.findall(r"⟦ ([^⟦⟧]{1,65}?) ¥\s*" + money + " ⟧", text):
            if label in labels:
                yield labels[label], amount
        return

    def rows(pattern, *products):
        for match in re.finditer(pattern, text):
            yield from zip(products, match.groups(), strict=True)

    if key == "official_chatgpt":
        # Bound each price to its plan heading, not words in marketing copy.
        # Flat layouts must stop at the next tier too. Keep every matching
        # amount so parse() can reject conflicts independently per plan.
        cards = (
            r"⟪ (?:ChatGPT )?(Go|Plus) ⟫ ([^⟪⟦⟧]{1,128})"
            if "⟪" in text
            else r"\b(Go|Plus)\b((?:(?!\b(?:Free|Go|Plus|Pro|Team|Business|Enterprise)\b)[^⟦⟧]){1,128})"
        )
        for tier, card in re.findall(cards, text):
            if re.search(
                r"\b(?:trial|introductory|first month|for \d+ months?|billed annually)\b",
                card,
                re.IGNORECASE,
            ):
                continue
            for amount in re.findall(
                r"(?<![A-Za-z])\$\s*" + money + r"\s*/\s*month\b", card
            ):
                yield "chatgpt-" + tier.lower(), amount
    elif key == "official_chatgpt_pro":
        if re.search(r"Monthly price\s*\(\s*USD\s*\)", text):
            for tier in ("100", "200", "500"):
                yield from rows(
                    r"Pro " + tier + r" \$" + money + r"\s", "chatgpt-pro-" + tier
                )
    elif key == "official_business":
        yield from rows(
            r"Standard seat Monthly plan: \$" + money + r" per user per month\b",
            "chatgpt-team",
        )
    elif key == "official_claude":
        yield from rows(
            r"Pro For everyday work .{1,120}? \$" + money + r" if billed monthly\.",
            "claude-pro",
        )
        if "5x Pro usage" in text:
            yield from rows(
                r"Max For all-day work \$" + money + " Per month", "claude-max-5x"
            )
        yield from rows(
            r"Ultra For your longest tasks \$" + money + " Per month", "claude-ultra"
        )
    elif key == "official_copilot":
        for tier, suffix in (("Pro", "pro"), ("Pro+", "pro-plus"), ("Max", "max")):
            yield from rows(
                "Copilot " + re.escape(tier) + r" \$" + money + r" USD per month\b",
                "github-copilot-" + suffix,
            )
    elif key == "official_google":
        # The US comparison table names both Ultra tiers. The existing
        # gemini-ultra SPU is the 5x tier, not 20x or an unlabelled "from" price.
        for label, product in (("Pro", "gemini-pro"), ("Ultra 5x", "gemini-ultra")):
            yield from rows(
                r"\bGoogle AI "
                + label
                + r" \$\s*"
                + money
                + r"\s*/\s*mo\b(?![, ]+(?:for\b|first\b|billed annually))",
                product,
            )
    elif key == "official_perplexity":
        yield from rows(
            r"Perplexity Pro is \$" + money + r"/month or \$" + money + r"/year\b",
            "perplexity-pro",
            "perplexity-pro-annual",
        )
    elif key == "official_microsoft":
        for label, product in (
            ("个人版", "microsoft-365"),
            ("家庭版", "microsoft-365-family"),
        ):
            yield from rows(
                "Microsoft 365 " + label + r" ¥" + money + r"/月 ¥" + money + "/年",
                product,
                product + "-annual",
            )
    elif key == "official_midjourney":
        plans = (
            "midjourney-basic",
            "midjourney-standard",
            "midjourney-pro",
            "midjourney-mega",
        )
        header = "Basic Plan Standard Plan Pro Plan Mega Plan Monthly Price"
        yield from rows(header + (r" \$" + money) * 4 + " Annual Price", *plans)
        if header in text:
            # Monthly equivalents in parentheses are not monthly subscriptions.
            annual = r" \$([0-9]{1,3}(?:,[0-9]{3})?)\s*\(\$[0-9]+ / month\)"
            yield from rows(
                "Annual Price" + annual * 4, *(plan + "-annual" for plan in plans)
            )
    elif key == "official_microsoft_us":
        for label, product in (
            ("Personal", "microsoft-365"),
            ("Family", "microsoft-365-family"),
        ):
            yield from rows(
                "Microsoft 365 "
                + label
                + r" \$"
                + money
                + r"(?:/month| \$[0-9]{1,4}(?:\.[0-9]{1,2})?/first month) \$"
                + money
                + r"(?:/year| \$[0-9]{1,4}(?:\.[0-9]{1,2})?/first year)",
                product,
                product + "-annual",
            )
    elif key == "official_apple_music_cn":
        yield from rows(r"个人 [^。]{1,40}?随后每月收费 RMB\s*" + money, "apple-music")
        yield from rows(
            r"家庭 [^。]{1,40}?随后每月收费 RMB\s*" + money, "apple-music-family"
        )
    elif key == "official_apple_music_us":
        yield from rows(
            r"\bIndividual [^.\n]{1,50}?then \$" + money + r"\s*/\s*month\b",
            "apple-music",
        )
        yield from rows(
            r"\bFamily [^.\n]{1,50}?then \$" + money + r"\s*/\s*month\b",
            "apple-music-family",
        )
    elif key == "official_spotify_us":
        yield from rows(
            r"Premium Individual [^$]{0,40}\$0 for [0-9]+ months? (?:then )?\$"
            + money
            + r"\s*(?:/\s*month|per month)\b",
            "spotify-individual",
        )
        yield from rows(
            r"Premium Individual \$" + money + r"\s*(?:/\s*month|per month)\b",
            "spotify-individual",
        )
        yield from rows(
            r"Premium Family \$" + money + r"\s*(?:/\s*month|per month)\b",
            "spotify-family",
        )
    elif key == "official_netflix_us" and "Pricing (US Dollar)" in text:
        yield from rows(
            r"⟦ Standard\s*:\s*\$" + money + r"\s*/\s*month\b", "netflix-standard"
        )
        yield from rows(
            r"⟦ Premium\s*:\s*\$" + money + r"\s*/\s*month\b", "netflix-premium"
        )


def parse(key, html):
    site = OFFICIAL_SITES[key]
    page = _Text(mark_headings=key == "official_chatgpt")
    page.feed(html)
    page.close()
    if key in {"official_chatgpt", "official_google"} and page.lang not in {
        "",
        "en",
        "en-us",
    }:
        # A bare dollar sign on a localized page does not establish USD.
        return
    text = " ".join(normalize("NFKC", " ".join(page.parts)).split())
    prices = {}
    for product, amount in _prices(key, text):
        minor = int(Decimal(amount.replace(",", "")) * 100)
        prices.setdefault(product, set()).add(minor)
    for product, amounts in prices.items():
        # Conflicting intro/standard amounts for one label cannot be disambiguated.
        if len(amounts) == 1 and 0 not in amounts:
            yield (
                "official",
                {
                    "product_key": product,
                    "channel": site.channel,
                    "region": site.region,
                    "currency": "CNY" if site.region == "CN" else "USD",
                    "price_minor": next(iter(amounts)),
                },
            )
