"""Opt-in domestic storefronts with the public DIY frontend, not price endorsements."""

import unicodedata

# Independent goods IDs on a known KKAM form-search storefront. Two other
# subdomains shared the original catalog; see domestic-guest-probes.md.
DOMESTIC_POST_HOSTS = {"kbb_dong": "dong.im01.cn"}

DOMESTIC_GUEST_HOSTS = {
    "dbcard": "www.dbcard.cn",
    "ssmvip": "www.ssmvip6.top",
    "lcsup": "vip.lcsup.com",
    "tianysup": "www.tianysup.com",
    "gouyin": "by.ve2.cn",
    "abc101": "abc.101s.cc",
    "suixin": "www.suixin.vip",
    "wanyu": "vip.wanyuw.top",
    "kami10": "10.10kami.com",
    "vxes": "vip.vxes.cn",
}

EXTRA_KEYWORDS = ("115网盘", "喜马拉雅", "百度文库", "美团", "饿了么", "滴滴")

# Synonyms are local checks only; one request per term, never an empty search.
_ALIASES = {
    "哔哩哔哩": ("b站", "bilibili"),
    "爱奇艺": ("iqiyi",),
    "阿里云盘": ("阿里网盘",),
    "百度网盘": ("百度云盘",),
    "网易云": ("网易音乐",),
    "115网盘": ("115云盘", "115会员"),
}


def matches_term(keyword, title):
    compact = "".join(unicodedata.normalize("NFKC", title).casefold().split())
    return any(
        term in compact for term in (keyword.casefold(), *_ALIASES.get(keyword, ()))
    )
