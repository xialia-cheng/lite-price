"""Pinned first-party subscription pages. Never fill a missing price from a fallback."""

import re
from dataclasses import dataclass
from decimal import Decimal
from html.parser import HTMLParser
from unicodedata import normalize
from urllib.parse import quote

from app.pricing.fx import to_minor

# Pinned locale, currency and language travel together. Content negotiation
# isn't proof of the response currency; parse() still checks the visible text.
_LOCALES = {
    "US": ("USD", "en-US,en;q=0.9", {"en", "en-us"}),
    "CN": ("CNY", "zh-CN,zh;q=0.9", {"zh", "zh-cn", "zh-hans", "zh-hans-cn"}),
    "KR": ("KRW", "ko-KR,ko;q=0.9", {"ko", "ko-kr"}),
}
# Also reject a currency prefix split from its symbol by inline HTML.
# Foreign dollar prefixes only. US$/USD $ is USD evidence, and the English
# article in "a $0 seat charge" is not an AUD prefix; A$/C$ need no space.
PREFIXED_DOLLAR = re.compile(
    r"(?<![A-Za-z])(?:CA|AU|HK|NZ|SG|CAD|AUD|HKD|NZD|SGD|CNY|KRW|EUR|GBP)\s*\$"
    r"|(?<![A-Za-z])[AC]\$",
    re.IGNORECASE,
)
# No decimals, leading zeros or misplaced thousands separators in won.
_KRW = r"([1-9][0-9]{0,2}(?:,[0-9]{3}){1,3}|[1-9][0-9]{0,9})(?![0-9.,])"


US_DIAGNOSTIC_SOURCES = {"official_chatgpt", "official_netflix_us"}
# These pages regionalize by egress: from Korea they serve won prices on an
# English page. A pure-won page is a KR official anchor (labelled as such);
# a mixed USD/KRW page still fails closed below.
KRW_FALLBACK_SOURCES = US_DIAGNOSTIC_SOURCES

# The global ChatGPT page can be English while showing non-US dollar prices.
# Currency evidence must be adjacent to the specific monthly amount.
_USD_PREFIX = r"(?<![\w$])(?:USD|US)\s*"
_CHATGPT_MONTHLY = re.compile(
    rf"(?:(?P<prefix>{_USD_PREFIX})|(?<![A-Za-z$]))\$\s*"
    r"(?P<amount>[0-9]{1,5}(?:\.[0-9]{1,2})?)(?P<suffix>\s+USD\b)?\s*/\s*month\b"
)
_CHATGPT_USD_PREFIX = re.compile(_USD_PREFIX + r"(?=\$\s*[0-9])")


@dataclass
class USPageShape:
    """Bounded structural evidence only; no remote text escapes the parser."""

    reason: str = "plan_unmatched"
    lang: str = "missing"
    target_labels: int = 0
    dollar_amounts: int = 0  # a literal dollar amount is not itself proof of USD
    won_markers: int = 0
    usd_section: bool = False
    conflicting_plans: int = 0

    def inspect(self, key, text, lang):
        if lang:
            self.lang = lang if lang in {"en", "en-us", "ko", "ko-kr"} else "other"
        labels = r"⟦ (?:Standard|Premium)\s*:"
        if key == "official_chatgpt":
            labels = (
                r"⟪ (?:ChatGPT )?(?:Go|Plus) ⟫" if "⟪" in text else r"\b(?:Go|Plus)\b"
            )
        self.target_labels = sum(1 for _ in re.finditer(labels, text))
        self.dollar_amounts = sum(1 for _ in re.finditer(r"\$\s*[0-9]", text))
        self.won_markers = sum(
            1 for _ in re.finditer(r"₩|\bKRW\b|[0-9]\s*원", text, re.IGNORECASE)
        )
        self.usd_section = "Pricing (US Dollar)" in text
        if key == "official_netflix_us" and not self.usd_section:
            self.reason = "missing_us_pricing_section"
        elif not self.dollar_amounts:
            self.reason = "missing_dollar_amount"

    def summary(self):
        return (
            f"reason={self.reason} lang={self.lang} target_labels={self.target_labels}"
            f" dollar_amounts={self.dollar_amounts} won_markers={self.won_markers}"
            f" usd_section={int(self.usd_section)} conflicting_plans={self.conflicting_plans}"
        )


def _foreign_us_evidence(key, text, evidence):
    # Do not let an English page or a stray US heading turn another regional
    # amount into USD. Retain conservative whole-page rejection on these sources.
    pure_won = (
        key in KRW_FALLBACK_SOURCES
        and evidence.won_markers
        and not evidence.dollar_amounts
    )
    return (
        (evidence.won_markers and not pure_won)
        or re.search(r"\b(?:CAD|AUD|NZD|SGD|HKD)\b", text, re.IGNORECASE)
        or (
            key == "official_netflix_us"
            and not pure_won
            and re.search(
                r"\bPricing\s*\(\s*(?!US Dollar\s*\))[^()]{1,40}\)", text, re.IGNORECASE
            )
        )
    )


@dataclass(frozen=True)
class Site:
    attribution: str
    url: str
    region: str = "US"
    channel: str = "official"
    currency: str = "USD"

    @property
    def accept_language(self):
        return _LOCALES[self.region][1]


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
        currency="CNY",
    ),
    "official_microsoft_us": Site(
        "Microsoft 365 US",
        "https://www.microsoft.com/en-us/microsoft-365/buy/compare-all-microsoft-365-products",
        "US",
    ),
    "official_apple_music_cn": Site(
        "Apple Music 中国区",
        "https://www.apple.com.cn/apple-music/",
        "CN",
        currency="CNY",
    ),
    "official_apple_music_us": Site(
        "Apple Music US", "https://www.apple.com/apple-music/", "US"
    ),
    "official_apple_music_kr": Site(
        "Apple Music 韩国区",
        "https://www.apple.com/kr/apple-music/",
        "KR",
        currency="KRW",
    ),
    "official_spotify_us": Site(
        "Spotify Premium US", "https://www.spotify.com/us/premium/", "US"
    ),
    "official_netflix_us": Site(
        "Netflix · Standard / Premium", "https://help.netflix.com/en/node/24926", "US"
    ),
    **{
        f"official_ios_{key}": Site(
            f"{name} · 中国区 App Store 内购",
            "https://apps.apple.com/cn/app/" + quote(slug),
            "CN",
            "app_store",
            currency="CNY",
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


def _prices(key, text, *, evidence=None, currency="USD"):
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
        qualified = []
        unqualified = set()
        for tier, card in re.findall(cards, text):
            if re.search(
                r"\b(?:trial|introductory|first month|for \d+ months?|billed annually)\b",
                card,
                re.IGNORECASE,
            ):
                continue
            product = "chatgpt-" + tier.lower()
            if currency == "KRW":
                for amount in re.findall(r"₩\s*" + _KRW + r"\s*/\s*month\b", card):
                    qualified.append((product, amount))
                continue
            for price in _CHATGPT_MONTHLY.finditer(card):
                if price["prefix"] or price["suffix"]:
                    qualified.append((product, price["amount"]))
                else:
                    unqualified.add(product)
        if evidence is not None and unqualified:
            evidence.reason = "missing_explicit_usd"
        # Do not pick an explicit amount when the same tier also carries an
        # unqualified monthly amount. Different, clearly priced tiers survive.
        for product, amount in qualified:
            if product not in unqualified:
                yield product, amount
    elif key == "official_chatgpt_pro":
        if re.search(r"Monthly price\s*\(\s*USD\s*\)", text):
            for tier in ("100", "200", "500"):
                yield from rows(
                    r"Pro " + tier + r" (?<![A-Za-z])\$" + money + r"\s",
                    "chatgpt-pro-" + tier,
                )
    elif key == "official_business":
        yield from rows(
            r"Standard seat Monthly plan: (?<![A-Za-z])\$"
            + money
            + r" per user per month\b",
            "chatgpt-team",
        )
    elif key == "official_claude":
        yield from rows(
            r"Pro For everyday work .{1,120}? (?<![A-Za-z])\$"
            + money
            + r" if billed monthly\.",
            "claude-pro",
        )
        if "5x Pro usage" in text:
            yield from rows(
                r"Max For all-day work (?<![A-Za-z])\$" + money + " Per month",
                "claude-max-5x",
            )
        yield from rows(
            r"Ultra For your longest tasks (?<![A-Za-z])\$" + money + " Per month",
            "claude-ultra",
        )
    elif key == "official_copilot":
        for tier, suffix in (("Pro", "pro"), ("Pro+", "pro-plus"), ("Max", "max")):
            yield from rows(
                "Copilot "
                + re.escape(tier)
                + r" (?<![A-Za-z])\$"
                + money
                + r" USD per month\b",
                "github-copilot-" + suffix,
            )
    elif key == "official_google":
        # The US comparison table names both Ultra tiers. The existing
        # gemini-ultra SPU is the 5x tier, not 20x or an unlabelled "from" price.
        for label, product in (("Pro", "gemini-pro"), ("Ultra 5x", "gemini-ultra")):
            yield from rows(
                r"\bGoogle AI "
                + label
                + r" (?<![A-Za-z])\$\s*"
                + money
                + r"\s*/\s*mo\b(?![, ]+(?:for\b|first\b|billed annually))",
                product,
            )
    elif key == "official_perplexity":
        yield from rows(
            r"Perplexity Pro is (?<![A-Za-z])\$"
            + money
            + r"/month or (?<![A-Za-z])\$"
            + money
            + r"/year\b",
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
        yield from rows(
            header + (r" (?<![A-Za-z])\$" + money) * 4 + " Annual Price", *plans
        )
        if header in text:
            # Monthly equivalents in parentheses are not monthly subscriptions.
            annual = r" (?<![A-Za-z])\$([0-9]{1,3}(?:,[0-9]{3})?)\s*\((?<![A-Za-z])\$[0-9]+ / month\)"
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
                + r" (?<![A-Za-z])\$"
                + money
                + r"(?:/month| (?<![A-Za-z])\$[0-9]{1,4}(?:\.[0-9]{1,2})?/first month) (?<![A-Za-z])\$"
                + money
                + r"(?:/year| (?<![A-Za-z])\$[0-9]{1,4}(?:\.[0-9]{1,2})?/first year)",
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
            r"\bIndividual [^.\n]{1,50}?then (?<![A-Za-z])\$"
            + money
            + r"\s*/\s*month\b",
            "apple-music",
        )
        yield from rows(
            r"\bFamily [^.\n]{1,50}?then (?<![A-Za-z])\$" + money + r"\s*/\s*month\b",
            "apple-music-family",
        )
    elif key == "official_apple_music_kr":
        # Use only the regular monthly amount after the free period, tied
        # to an explicit plan. Never use the Apple One bundle or FAQ prices.
        for label, product in (("개인", "apple-music"), ("가족", "apple-music-family")):
            prefix = rf"\b{label} 신규 구독자는 [^⟦⟧.]{{1,44}}?이용 후 월\s*"
            yield from rows(prefix + _KRW + r"\s*원의 요금 결제", product)
            yield from rows(
                prefix + r"(?:₩|KRW)\s*" + _KRW + r"\s*(?:원)?의 요금 결제", product
            )
    elif key == "official_spotify_us":
        yield from rows(
            r"Premium Individual [^$]{0,40}(?<![A-Za-z])\$0 for [0-9]+ months? (?:then )?(?<![A-Za-z])\$"
            + money
            + r"\s*(?:/\s*month|per month)\b",
            "spotify-individual",
        )
        yield from rows(
            r"Premium Individual (?<![A-Za-z])\$"
            + money
            + r"\s*(?:/\s*month|per month)\b",
            "spotify-individual",
        )
        yield from rows(
            r"Premium Family (?<![A-Za-z])\$" + money + r"\s*(?:/\s*month|per month)\b",
            "spotify-family",
        )
    elif key == "official_netflix_us" and "Pricing (US Dollar)" in text:
        yield from rows(
            r"⟦ Standard\s*:\s*(?<![A-Za-z])\$" + money + r"\s*/\s*month\b",
            "netflix-standard",
        )
        yield from rows(
            r"⟦ Premium\s*:\s*(?<![A-Za-z])\$" + money + r"\s*/\s*month\b",
            "netflix-premium",
        )
    elif key == "official_netflix_us" and "Pricing (Korean Won)" in text:
        yield from rows(
            r"⟦ Standard\s*:\s*" + _KRW + r"\s*KRW\s*/\s*month\b",
            "netflix-standard",
        )
        yield from rows(
            r"⟦ Premium\s*:\s*" + _KRW + r"\s*KRW\s*/\s*month\b",
            "netflix-premium",
        )


def parse(key, html, *, evidence=None):
    site = OFFICIAL_SITES[key]
    page = _Text(mark_headings=key == "official_chatgpt")
    page.feed(html)
    page.close()
    text = " ".join(normalize("NFKC", " ".join(page.parts)).split())
    if key in US_DIAGNOSTIC_SOURCES:
        if evidence is None:
            evidence = USPageShape()
        evidence.inspect(key, text, page.lang)
        if _foreign_us_evidence(key, text, evidence):
            evidence.reason = "regional_currency_mismatch"
            return
    region, currency = site.region, site.currency
    if (
        key in KRW_FALLBACK_SOURCES
        and evidence is not None
        and evidence.won_markers
        and not evidence.dollar_amounts
    ):
        # Pure-won regional page: KR anchor, original currency retained.
        region, currency = "KR", "KRW"
    contract = _LOCALES.get(region)
    # The won page is served in English; language alone is not currency proof.
    langs = contract[2] if contract else set()
    if currency == "KRW" and key in KRW_FALLBACK_SOURCES:
        langs = langs | {"en", "en-us"}
    if (
        not contract
        or currency != contract[0]
        or (page.lang and page.lang not in langs)
    ):
        if evidence is not None:
            evidence.reason = "locale_contract_mismatch"
        return
    # A mixed-currency page cannot establish a regional anchor. Account for
    # an ISO prefix split from the dollar sign by inline HTML as well.
    if currency == "USD" and (
        PREFIXED_DOLLAR.search(
            _CHATGPT_USD_PREFIX.sub("", text) if key == "official_chatgpt" else text
        )
        or re.search(
            r"(?:[¥₩€£]|\b(?:CNY|KRW|CAD|AUD|GBP|EUR)\b)\s*[0-9]|[0-9]\s*원",
            text,
        )
    ):
        if evidence is not None:
            evidence.reason = "regional_currency_mismatch"
        return
    if currency == "KRW" and re.search(r"[$¥€£]\s*[0-9]|\b(?:USD|CNY)\b", text):
        return
    if currency == "CNY" and re.search(r"[$₩€£]\s*[0-9]|\b(?:USD|KRW)\b", text):
        return
    prices = {}
    for product, amount in _prices(key, text, evidence=evidence, currency=currency):
        minor = to_minor(Decimal(amount.replace(",", "")), currency)
        prices.setdefault(product, set()).add(minor)
    if evidence is not None:
        evidence.conflicting_plans = sum(
            len(amounts) > 1 for amounts in prices.values()
        )
        if evidence.conflicting_plans:
            evidence.reason = "conflicting_plan_amounts"
    for product, amounts in prices.items():
        # Conflicting intro/standard amounts for one label cannot be disambiguated.
        if len(amounts) == 1 and 0 not in amounts:
            yield (
                "official",
                {
                    "product_key": product,
                    "channel": site.channel,
                    "region": region,
                    "currency": currency,
                    "price_minor": next(iter(amounts)),
                },
            )
