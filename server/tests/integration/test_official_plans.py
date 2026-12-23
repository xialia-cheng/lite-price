"""Representative sections of first-party pages. No live network in CI."""

import httpx
import pytest
from sqlalchemy import select

from app.catalog.registry import endpoints, validate_url
from app.collectors import adapters, jobs, official
from app.core.config import settings
from app.core.db import transaction
from app.core.schema import official_prices, sources

PAGES = {
    "official_chatgpt": (
        "<h3>Go</h3>New description <b>US$8</b> / month <h3>Plus</h3>Updated copy $20 USD / month",
        {"chatgpt-go": 800, "chatgpt-plus": 2000},
    ),
    "official_chatgpt_pro": (
        "Monthly price (<a>USD</a>) Pro 100 $100 Low Pro 200 $200 High Pro 500 $500 Highest",
        {"chatgpt-pro-100": 10000, "chatgpt-pro-200": 20000, "chatgpt-pro-500": 50000},
    ),
    "official_business": (
        "<td>Standard seat</td><td>Monthly plan: $25 per user per month<br>Annual plan: $20 per user per month, billed annually</td>",
        {"chatgpt-team": 2500},
    ),
    "official_claude": (
        (
            "Pro For everyday work $17 Per month with annual subscription discount ($200 billed up front). $20 if billed monthly. "
            "Max For all-day work $100 Per month 5x Pro usage Ultra For your longest tasks $200 Per month"
        ),
        {"claude-pro": 2000, "claude-max-5x": 10000, "claude-ultra": 20000},
    ),
    "official_copilot": (
        "Copilot Pro $10 USD per month Copilot Pro+ $39 USD per month. Copilot Max $100 USD per month",
        {
            "github-copilot-pro": 1000,
            "github-copilot-pro-plus": 3900,
            "github-copilot-max": 10000,
        },
    ),
    "official_google": (
        (
            "<th>Google AI<br>Pro <div>$19.99/mo</div></th>"
            "<th>Google AI<br>Ultra&nbsp;5x <div>$99.99/mo</div></th>"
            "<th>Google AI<br>Ultra&nbsp;20x <div>$199.99/mo</div></th>"
        ),
        {"gemini-pro": 1999, "gemini-ultra": 9999},
    ),
    "official_midjourney": (
        (
            "Basic Plan Standard Plan Pro Plan Mega Plan Monthly Price $10 $30 $60 $120 Annual Price "
            "$96 ($8 / month) $288 ($24 / month) $576 ($48 / month) $1,152 ($96 / month)"
        ),
        {
            "midjourney-basic": 1000,
            "midjourney-standard": 3000,
            "midjourney-pro": 6000,
            "midjourney-mega": 12000,
            "midjourney-basic-annual": 9600,
            "midjourney-standard-annual": 28800,
            "midjourney-pro-annual": 57600,
            "midjourney-mega-annual": 115200,
        },
    ),
    "official_perplexity": (
        "Perplexity Pro is $20/month or $200/year",
        {"perplexity-pro": 2000, "perplexity-pro-annual": 20000},
    ),
    "official_microsoft": (
        "Microsoft 365 家庭版 ¥50.00/月 ¥498.00/年 Microsoft 365 个人版 ¥39.00/月 ¥398.00/年",
        {
            "microsoft-365": 3900,
            "microsoft-365-annual": 39800,
            "microsoft-365-family": 5000,
            "microsoft-365-family-annual": 49800,
        },
    ),
    "official_microsoft_us": (
        "Microsoft 365 Personal $9.99 $6.99/first month $99.99 $69.99/first year Microsoft 365 Family $12.99/month $129.99/year",
        {
            "microsoft-365": 999,
            "microsoft-365-annual": 9999,
            "microsoft-365-family": 1299,
            "microsoft-365-family-annual": 12999,
        },
    ),
    "official_apple_music_cn": (
        "个人 新订阅用户免费试听三个月,随后每月收费 RMB 12。 家庭 新订阅用户免费试听三个月,随后每月收费 RMB 20。",
        {"apple-music": 1200, "apple-music-family": 2000},
    ),
    "official_apple_music_us": (
        "Individual 3 months free for new subscribers, then $11.99/month. Family 3 months free for new subscribers, then $19.99/month.",
        {"apple-music": 1199, "apple-music-family": 1999},
    ),
    "official_spotify_us": (
        "Premium Individual $0 for 3 months $12.99 per month after Premium Family $21.99 / month",
        {"spotify-individual": 1299, "spotify-family": 2199},
    ),
    "official_netflix_us": (
        (
            "Pricing (US Dollar) <li>Standard with ads: $8.99 / month</li>"
            "<li>Standard: $19.99 / month</li><li>Premium:$26.99 / month</li>"
        ),
        {"netflix-standard": 1999, "netflix-premium": 2699},
    ),
    "official_ios_tencent": (
        "<li><span>腾讯视频VIP连续包月</span> <span>¥25.00</span></li>",
        {"tencent-video-recurring": 2500},
    ),
    "official_ios_youku": (
        "<li>优酷VIP连续包月 ¥25.00</li><li>月度VIP ¥25.00</li><li>SVIP会员连续包月 ¥35.00</li>",
        {"youku-recurring": 2500, "youku": 2500, "youku-svip-recurring": 3500},
    ),
    "official_ios_bilibili": (
        "<li>连续包月大会员 ¥15.00</li>",
        {"bilibili-recurring": 1500},
    ),
    "official_ios_mango": (
        "<li>连续包月 ¥22.00</li>",
        {"mango-tv-vip-recurring": 2200},
    ),
    "official_ios_qqmusic": (
        "<li>豪华绿钻连续包月 ¥15.00</li>",
        {"qq-music-green-deluxe-recurring": 1500},
    ),
    "official_ios_netease": (
        "<li>黑胶VIP连续包月 ¥15.00</li><li>黑胶VIP首月5元 ¥12.00</li>",
        {"netease-cloud-black-vip-recurring": 1500},
    ),
    "official_ios_baidu": (
        (
            "<li>百度网盘自动续费超级会员（1个月） ¥25.00</li><li>百度网盘超级会员(1个月) ¥40.00</li>"
            "<li>百度网盘超级会员(1个月-自动续费)(首充) ¥18.00</li>"
        ),
        {"baidu-svip-recurring": 2500, "baidu-svip": 4000},
    ),
    "official_ios_wps": (
        "<li>WPS超级会员1个月 ¥28.00</li><li>WPS超级会员连续包月 ¥21.00</li>",
        {"wps-premium": 2800, "wps-premium-recurring": 2100},
    ),
    "official_ios_aliyun": (
        "<li>会员连续包月 ¥16.00</li><li>阿里云盘会员单月 ¥22.00</li><li>阿里云盘超级会员单月 ¥30.00</li><li>超级会员连续包月 ¥35.00</li>",
        {
            "aliyun-vip-recurring": 1600,
            "aliyun-vip": 2200,
            "aliyun-svip": 3000,
            "aliyun-svip-recurring": 3500,
        },
    ),
    "official_ios_xunlei": (
        "<li>白金会员连续包月(1个月) ¥15.00</li><li>1个月白金会员 ¥18.00</li><li>1个月超级会员 ¥40.00</li><li>超级会员连续包月(1个月) ¥30.00</li>",
        {
            "xunlei-vip-recurring": 1500,
            "xunlei-vip": 1800,
            "xunlei-svip": 4000,
            "xunlei-svip-recurring": 3000,
        },
    ),
    "official_ios_115": (
        "<li>月费VIP ¥98.00</li><li>连续包月VIP ¥98.00</li><li>年费VIP ¥555.00</li>",
        {"115-vip": 9800, "115-vip-recurring": 9800, "115-vip-annual": 55500},
    ),
    "official_ios_kugou": (
        "<li>豪华VIP-连续包月 ¥15.00</li><li>一个月豪华VIP¥18.00 ¥18.00</li>",
        {"kugou-deluxe-vip-recurring": 1500, "kugou-deluxe-vip": 1800},
    ),
    "official_ios_kuwo": (
        "<li>豪华VIP-连续包月 ¥15.00</li><li>酷我音乐豪华VIP自动包月 ¥15.00</li>",
        {"kuwo-deluxe-vip-recurring": 1500},
    ),
    "official_ios_ximalaya": (
        "<li>喜马拉雅会员连续包月 ¥20.00</li><li>1个月喜马拉雅VIP ¥25.00</li>",
        {"ximalaya-vip-recurring": 2000, "ximalaya-vip": 2500},
    ),
    "official_ios_baidu_wenku": (
        "<li>连续包月VIP ¥18.00</li><li>12个月VIP ¥98.00</li>",
        {"baidu-wenku-vip-recurring": 1800, "baidu-wenku-vip-annual": 9800},
    ),
    "official_ios_weread": (
        "<li>付费会员卡连续包月 ¥19.00</li><li>付费会员月卡 30天畅读全场出版书和有声内容,尊享付费会员专属特权。 ¥30.00</li>",
        {"weread-vip-recurring": 1900, "weread-vip": 3000},
    ),
    "official_ios_zhihu": (
        "<li>盐选会员月卡(1 个月) ¥19.00</li><li>盐选会员连续月卡(1 个月) ¥19.00</li>",
        {"zhihu-yanxuan": 1900, "zhihu-yanxuan-recurring": 1900},
    ),
}


@pytest.mark.parametrize("key", PAGES)
def test_evidence(key, monkeypatch):
    html, expected = PAGES[key]
    assert key in jobs.DAILY_SOURCES
    if key in {"official_midjourney", "official_perplexity"}:
        assert endpoints()[key] == []
        monkeypatch.setattr(settings, key + "_enabled", True)
    assert endpoints()[key] == [official.OFFICIAL_SITES[key].url]
    with pytest.raises(ValueError):
        validate_url(key, "https://example.org/products")
    assert {
        row["product_key"]: row["price_minor"]
        for kind, row in official.parse(key, html)
        if kind == "official"
    } == expected
    assert not list(official.parse(key, f"<script>{html}</script>"))


def test_usd_prefix_and_article_do_not_reject_us_pages():
    # Live-page copy that previously rejected whole pages: Claude's
    # Enterprise "US$20/seat" and Copilot's "a $0 seat charge".
    claude = PAGES["official_claude"][0] + " Enterprise US$20/seat/month"
    assert {
        row[1]["product_key"]: row[1]["price_minor"]
        for row in official.parse("official_claude", claude)
    } == PAGES["official_claude"][1]
    copilot = "with a $0 seat charge " + PAGES["official_copilot"][0]
    assert {
        row[1]["product_key"]: row[1]["price_minor"]
        for row in official.parse("official_copilot", copilot)
    } == PAGES["official_copilot"][1]
    # Foreign prefixes still fail closed.
    assert not list(
        official.parse("official_copilot", copilot + " AUD $15")
    )
    assert not list(official.parse("official_copilot", copilot + " A$15"))


def test_ambiguous_labels_and_wrong_currency_fail_closed():
    key = "official_ios_tencent"
    html = PAGES[key][0]
    assert not list(official.parse(key, html + html.replace("25.00", "35.00")))
    assert not list(
        official.parse(
            "official_chatgpt", PAGES["official_chatgpt"][0].replace("$", "A$")
        )
    )
    assert not list(official.parse("official_copilot", "Copilot Pro $10 USD per year"))


@pytest.mark.parametrize(
    ("key", "html"),
    [
        (
            "official_netflix_us",
            "Pricing (US Dollar) <li>Standard with ads: $8.99 / month</li>",
        ),
        ("official_netflix_us", "Pricing (US Dollar) Standard: $15 / month"),
        (
            "official_netflix_us",
            "Pricing (Canadian Dollar) <li>Premium: $27 / month</li>",
        ),
        ("official_chatgpt", "<h3>Go</h3><h3>Pro</h3>US$100 / month"),
        ("official_chatgpt", "<h3>Go</h3><h3>Another tier</h3>US$50 / month"),
        ("official_chatgpt", "<h3>Go</h3>US$4/month for 3 months"),
        ("official_chatgpt", "<h3>Plus</h3>US$12 / month, billed annually"),
        ("official_chatgpt", "<html lang='en-AU'><h3>Go</h3>US$14/month</html>"),
        ("official_google", "<html lang='en-CA'>Google AI Pro $27.99/mo</html>"),
        ("official_google", "Google AI Ultra 5x $22.50/mo for 2 months"),
        ("official_chatgpt", "<h3>Plus</h3><li>Benefit worth US$50 / month</li>"),
        ("official_chatgpt", "<h3>Go</h3>US$8 / month USD $9 / month"),
        ("official_chatgpt", "<h3>Go</h3>Explain it to us $8/month"),
        ("official_chatgpt", "<h3>Go</h3>US$8/month<h3>Plus</h3>CA$20/month"),
        ("official_chatgpt", "<h3>Go</h3>$8 USD/month<h3>Plus</h3>$20 CAD/month"),
        (
            "official_google",
            "Google AI Ultra 20x $199.99/mo Google AI Ultra From $99.99/mo",
        ),
        (
            "official_google",
            "Google AI Pro /mo Google AI Ultra From /mo Premium AI chatbots $20/mo",
        ),
        ("official_google", "Google AI Pro A$29.99/mo Google AI Ultra 5x $150/year"),
    ],
)
def test_unrelated_and_ambiguous_prices_fail_closed(key, html):
    assert not list(official.parse(key, html))


@pytest.mark.parametrize(
    "key", ["official_chatgpt", "official_google", "official_netflix_us"]
)
def test_every_plan_rejects_conflicts_independently(key):
    html, expected = PAGES[key]
    first, second = expected
    amount = f"${expected[first] / 100:g}"
    both = html + html.replace(amount, "$15")
    assert [
        (r["product_key"], r["price_minor"]) for _, r in official.parse(key, both)
    ] == [(second, expected[second])]


def test_changed_monthly_prices_come_from_visible_text():
    for key, html, expected in (
        (
            "official_netflix_us",
            "Pricing (US Dollar)<li>Standard : $20.01 / month</li>",
            {"netflix-standard": 2001},
        ),
        (
            "official_chatgpt",
            "<h3>Go</h3><h3>Plus</h3>Go further US$21/month",
            {"chatgpt-plus": 2100},
        ),
        (
            "official_chatgpt",
            "Go More tools USD $9 / month Plus More access $22 USD / month",
            {"chatgpt-go": 900, "chatgpt-plus": 2200},
        ),
        (
            "official_chatgpt",
            '<html lang="en-US"><h3>Go</h3>US<b>$9</b>/month<h3>Plus</h3>$21/month</html>',
            {"chatgpt-go": 900},
        ),
        (
            "official_google",
            "Google AI Pro $21.25/mo Google AI Ultra 5x $101/mo",
            {"gemini-pro": 2125, "gemini-ultra": 10100},
        ),
    ):
        assert {
            r["product_key"]: r["price_minor"] for _, r in official.parse(key, html)
        } == expected


def test_worker_to_official_prices(client, monkeypatch):
    monkeypatch.setattr(settings, "collector_enabled", True)
    seen = []
    for key in ("official_google", "official_ios_baidu"):

        def respond(request, key=key):
            seen.append(request.url)
            assert request.method == "GET"
            assert (
                str(request.url.copy_with(query=None))
                == official.OFFICIAL_SITES[key].url
            )
            if key == "official_google":
                assert request.url == "https://gemini.google/us/subscriptions/?hl=en"
            else:
                assert not request.url.params
            return httpx.Response(200, text=PAGES[key][0])

        for _ in range(2):
            jobs.run(key, httpx.MockTransport(respond))
    assert len(seen) == 2
    with transaction() as db:
        rows = db.execute(
            select(official_prices, sources.c.trust_tier, sources.c.attribution).join(
                sources, official_prices.c.source_id == sources.c.id
            )
        ).all()
        offers = {row.product_key: row for row in rows}
        us = offers["gemini-pro"]
        assert (
            us.trust_tier,
            us.channel,
            us.region,
            us.currency,
            us.price_minor,
            us.price_cny_cents,
        ) == ("T1", "official", "US", "USD", 1999, None)
        cn = offers["baidu-svip"]
        assert (
            cn.trust_tier,
            cn.channel,
            cn.region,
            cn.currency,
            cn.price_cny_cents,
        ) == ("T1", "app_store", "CN", "CNY", 4000)
        assert official.OFFICIAL_SITES["official_ios_baidu"].url in cn.attribution


_YOUKU = "official_ios_youku"
_YOUKU_CANONICAL = "/cn/app/youku-new-campaign/id336141475"


def _fake_storefront_delay(monkeypatch):
    ticks = []
    init = adapters.Adapter.__init__

    def fake_clock(self, client, **kwargs):
        init(self, client, lambda: sum(ticks), ticks.append, **kwargs)

    monkeypatch.setattr(adapters.Adapter, "__init__", fake_clock)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    return ticks


def test_youku_follows_one_cn_same_app_redirect(client, monkeypatch):
    clock = _fake_storefront_delay(monkeypatch)
    monkeypatch.setattr(settings, "collector_enabled", True)
    calls = []
    storefront = official.OFFICIAL_SITES[_YOUKU]

    def reply(req):
        calls.append((str(req.url), sum(clock)))
        assert req.headers["Accept-Language"] == storefront.accept_language
        assert not {"cookie", "authorization"} & set(req.headers)
        if len(calls) == 1:
            assert str(req.url) == storefront.url
            return httpx.Response(
                301, headers={"Location": _YOUKU_CANONICAL, "Set-Cookie": "demo=1"}
            )
        assert req.url.path == _YOUKU_CANONICAL
        return httpx.Response(200, text=PAGES[_YOUKU][0])

    jobs.run(_YOUKU, httpx.MockTransport(reply))
    assert len(calls) == 2 and calls[1][1] - calls[0][1] >= 5
    with transaction(False) as db:
        prices = db.execute(
            select(official_prices).join(sources).where(sources.c.key == _YOUKU)
        ).all()
    assert {row.product_key: row.price_minor for row in prices} == PAGES[_YOUKU][1]
    assert all(row.currency == "CNY" and row.region == "CN" for row in prices)


@pytest.mark.parametrize(
    ("key", "status", "location", "requests"),
    [
        (_YOUKU, 301, "https://elsewhere.example/cn/app/id336141475", 1),
        (_YOUKU, 301, "https://apps.apple.com:443/cn/app/id336141475", 1),
        (_YOUKU, 301, "http://apps.apple.com/cn/app/id336141475", 1),
        (_YOUKU, 301, "https://user@apps.apple.com/cn/app/id336141475", 1),
        (_YOUKU, 301, "https://apps.apple.com/us/app/id336141475", 1),
        (_YOUKU, 301, "/cn/app/id336141476", 1),
        (_YOUKU, 301, _YOUKU_CANONICAL + "?track=1", 1),
        (_YOUKU, 301, _YOUKU_CANONICAL + "#track", 1),
        (_YOUKU, 301, "/cn/app/one%2Ftwo/id336141475", 1),
        (_YOUKU, 302, _YOUKU_CANONICAL, 1),
        (_YOUKU, 301, _YOUKU_CANONICAL, 2),  # second 301 is never followed
        ("official_ios_kuwo", 301, _YOUKU_CANONICAL, 1),
    ],
)
def test_other_redirects_rejected_without_following(
    monkeypatch, key, status, location, requests
):
    _fake_storefront_delay(monkeypatch)
    sent = []

    def redirect(request):
        sent.append(request.url)
        return httpx.Response(status, headers={"Location": location})

    with (
        httpx.Client(
            transport=httpx.MockTransport(redirect), follow_redirects=True
        ) as client,
        pytest.raises(httpx.HTTPStatusError),
    ):
        adapters.collect(key, [official.OFFICIAL_SITES[key].url], client)
    assert len(sent) == requests
