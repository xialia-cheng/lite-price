"""Synthetic prices and transport: neither region nor exchange rate is guessed."""

from dataclasses import replace
from decimal import Decimal

import httpx
import pytest

from app.collectors import adapters, catalogs, official
from app.normalize import pipeline
from app.pricing import fx


def korean(amount):
    return f'<html lang="ko-KR"><li>개인 신규 구독자는 3개월 무료 이용 후 월 {amount}원의 요금 결제.</li></html>'


@pytest.mark.parametrize("amount", ["29,000", "29000", "₩29,000", "KRW 29000"])
def test_won_is_not_hundredths(amount):
    [(kind, row)] = catalogs.official_plans("official_apple_music_kr", korean(amount))
    assert (kind, row["region"], row["currency"], row["price_minor"]) == (
        "official",
        "KR",
        "KRW",
        29000,
    )
    # 29,000 KRW * 0.005 CNY/KRW = 145 CNY, i.e. 14,500 cents.
    assert fx.convert(None, row, 100, fx=(Decimal("0.005"), 80)) == {
        "price_cny_cents": 14500,
        "fx_rate": Decimal("0.005"),
        "fx_date": 80,
        "is_estimated": True,
    }


@pytest.mark.parametrize(
    "amount", ["29,00", "29,000.00", "29000.1", "0", "09", "¥29000", "$29", "USD 29"]
)
def test_no_currency_or_format_guessing(amount):
    assert not list(official.parse("official_apple_music_kr", korean(amount)))


def test_minor_unit_contract_and_rounding():
    assert fx.to_minor(Decimal("20.00"), "USD") == 2000
    assert fx.to_minor(Decimal("20.01"), "CNY") == 2001
    assert fx.to_minor(Decimal(29000), "KRW") == 29000
    assert fx.to_cny_minor(1, "KRW", Decimal("0.005")) == 1
    assert fx.to_cny_minor(4, "USD", Decimal("7.125")) == 29
    with pytest.raises(ValueError):
        fx.to_minor(Decimal("1.10"), "KRW")
    with pytest.raises(ValueError):
        fx.to_cny_minor(Decimal("0.5"), "KRW", Decimal("0.005"))


def test_currency_conflict_and_no_cross_region_inference(monkeypatch):
    us = "official_chatgpt"
    kr = "official_apple_music_kr"
    html = "<h3>Plus</h3>US$20/month"
    assert not list(official.parse(us, html + " ₩29,000/month"))
    assert not list(official.parse(kr, korean("29000") + " $20/month"))
    assert not list(official.parse(kr, korean("29000") + korean("28000")))
    assert not list(official.parse(kr, korean("29000").replace("ko-KR", "en-US")))
    monkeypatch.setitem(
        official.OFFICIAL_SITES,
        us,
        replace(official.OFFICIAL_SITES[us], currency="KRW"),
    )
    assert not list(official.parse(us, html))


@pytest.mark.parametrize(
    "prefix",
    [
        "CA",
        "HK",
        "A",
        "SG",
        "CA</span><span>",
        "<i>CA</i> ",
        "<i>CA</i>\u00a0",
        "<i>CA</i>&nbsp;",
        "ＣＡ&#xA0;",
        "AU ",
    ],
)
def test_prefixed_dollars_are_not_usd(prefix):
    assert not list(
        official.parse("official_chatgpt", f"<h3>Plus</h3>{prefix}$25/month")
    )
    assert not list(
        official.parse(
            "official_netflix_us",
            f"Pricing (US Dollar)<li>Standard: {prefix}$23/month</li>",
        )
    )
    assert not list(
        catalogs.subscription(f"ChatGPT Plus: {prefix}$23/month", "https://example.org")
    )


@pytest.mark.parametrize(
    ("key", "language", "html"),
    [
        ("official_apple_music_kr", "ko-KR", korean("29000")),
        ("official_apple_music_us", "en-US", "Individual trial then $11/month"),
        ("official_apple_music_cn", "zh-CN", "个人 试用随后每月收费 RMB 9"),
    ],
)
def test_language_is_pinned_to_page_not_just_domain(key, language, html, monkeypatch):
    monkeypatch.setattr(adapters.Adapter, "last", {})
    seen = []

    def reply(request):
        seen.append(request.headers.get("Accept-Language"))
        return httpx.Response(200, text=html)

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        assert adapters.collect(key, [official.OFFICIAL_SITES[key].url], client)
        adapters.Adapter(client).read("https://unrelated.example/", text=True)
    assert len(seen) == 2 and seen[0].split(",")[0] == language
    assert seen[1] is None


def test_www_and_bare_copilot_do_not_borrow_a_tier(monkeypatch):
    record = {
        "url": "https://www.aiprice.club/market/category/github-copilot-pro/",
        "product": "Copilot",
        "lowest_cny": 1,
    }
    [(_, row)] = adapters.aiprice([record])
    assert row["product_key"] == "github-copilot-pro"
    # Even a future explicit slug binding must not turn an unqualified brand
    # into a specific purchasable tier.
    product = {"bindings": [{"source": "aiprice", "product_key": "github-copilot-pro"}]}
    monkeypatch.setattr(pipeline, "PRODUCTS", [product])
    for title in (
        "Copilot",
        "GitHub Copilot",
        "【官方直充】ＣｏＰｉｌｏｔ",
        "ＧｉｔＨｕｂ Ｃｏｐｉｌｏｔ",
        "Microsoft Copilot",
        "Ｃｏｐｉｌｏｔ 月卡",
        "GitHub-Copilot 年付",
        "【官方直充】Copilot(月卡)",
    ):
        assert pipeline.match("aiprice", dict(row, title=title)) is None
        assert not list(adapters.aiprice([dict(record, plan=title)], official=True))
        assert not list(
            catalogs.subscription(
                f"[ChatGPT Plus](/plus)\n[{title}](/pro)\n| ¥1 |", "https://example.org"
            )
        )
    assert pipeline.match("aiprice", dict(row, title="GitHub Copilot Pro")) == product
    assert not list(adapters.aiprice([record], official=True))
    [(_, anchor)] = adapters.aiprice(
        [dict(record, plan="GitHub Copilot Pro")], official=True
    )
    assert anchor["product_key"] == "github-copilot-pro"
    assert not list(
        catalogs.subscription(
            "[ChatGPT Plus](/plus)\n[Copilot](/pro)\n| ¥1 |", "https://example.org"
        )
    )
    assert not list(
        catalogs.subscription(
            "[Copilot](https://example.org/github-copilot-pro) | ¥1 |",
            "https://example.org",
        )
    )


@pytest.mark.parametrize(
    "host",
    ["www.aiprice.club.example", "user@www.aiprice.club", "www.aiprice.club:444"],
)
def test_aiprice_does_not_trust_lookalike_urls(host):
    [(_, row)] = adapters.aiprice(
        [
            {
                "url": f"https://{host}/market/category/claude-pro",
                "product": "Unbound brand",
                "lowest_cny": 1,
            }
        ]
    )
    assert row["product_key"] == "unbound-brand"


def test_yuan_amount_after_latin_title_still_works():
    [(_, row)] = catalogs.subscription("ChatGPT Plus¥29/月", "https://example.org")
    assert (row["currency"], row["price_minor"]) == ("CNY", 2900)


def test_chatgpt_and_netflix_pure_won_pages_are_kr_anchors():
    rows = dict(
        (row["product_key"], row)
        for _, row in official.parse(
            "official_chatgpt",
            '<html lang="en-US"><h3>Go</h3>Expanded access ₩13,000 / month '
            "<h3>Plus</h3>Advanced ₩29,000 / month</html>",
        )
    )
    assert {
        k: (r["region"], r["currency"], r["price_minor"]) for k, r in rows.items()
    } == {
        "chatgpt-go": ("KR", "KRW", 13000),
        "chatgpt-plus": ("KR", "KRW", 29000),
    }
    rows = dict(
        (row["product_key"], row)
        for _, row in official.parse(
            "official_netflix_us",
            '<html lang="en-US">Pricing (Korean Won) '
            "<li>Standard with ads : 7,000 KRW / month</li>"
            "<li>Standard : 13,500 KRW / month</li>"
            "<li>Premium : 17,000 KRW / month</li></html>",
        )
    )
    assert {
        k: (r["region"], r["currency"], r["price_minor"]) for k, r in rows.items()
    } == {
        "netflix-standard": ("KR", "KRW", 13500),
        "netflix-premium": ("KR", "KRW", 17000),
    }
    # Mixed currency still fails closed; USD page unchanged.
    assert not list(
        official.parse(
            "official_chatgpt", "<h3>Go</h3>₩13,000 / month <h3>Plus</h3>US$20/month"
        )
    )
    assert not list(
        official.parse(
            "official_netflix_us",
            "Pricing (Korean Won)<li>Standard : 13,500 KRW / month</li>"
            "Pricing (US Dollar)<li>Premium: $26.99 / month</li>",
        )
    )
