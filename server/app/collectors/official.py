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
        "Google One · Google AI Pro / Ultra 入门档",
        "https://one.google.com/about/google-ai-plans/",
    ),
    "official_perplexity": Site("Perplexity", "https://www.perplexity.ai/hub"),
    "official_microsoft": Site(
        "微软中国 Microsoft 365",
        "https://www.microsoft.com/zh-cn/microsoft-365/buy/compare-all-microsoft-365-products",
        "CN",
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

    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = False

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.skip = True
        if tag == "li":
            self.parts.append("⟦")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.skip = False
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
        for label, product in (
            ("Go Expanded access", "chatgpt-go"),
            ("Plus Do more with advanced intelligence", "chatgpt-plus"),
        ):
            yield from rows(label + r" \$\s*" + money + r"\s*/\s*month\b", product)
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
        yield from rows(r"Google AI Pro bundle \$" + money + r"/mo\b", "gemini-pro")
        if "Ultra plans are billed monthly only" in text:
            yield from rows(
                r"Google AI Ultra bundle \$" + money + r"/mo\b", "gemini-ultra"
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


def parse(key, html):
    site = OFFICIAL_SITES[key]
    page = _Text()
    page.feed(html)
    page.close()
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
