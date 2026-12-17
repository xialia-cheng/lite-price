import pytest

from app.catalog.registry import PRODUCTS
from app.normalize.variant_guard import check_variant


def test_catalog_titles_and_aliases_do_not_require_optional_fields():
    for product in PRODUCTS:
        for title in (product["name"], *product.get("review_aliases", ())):
            assert check_variant({"title": title}, product) == "same", (
                product["key"],
                title,
            )


@pytest.mark.parametrize(
    "category", ["member", "subscription", "media", "office", "storage"]
)
def test_rental_guard_only_for_normal_products(category):
    product = {"key": "sample", "category_key": category}
    row = {"raw_title": "会员租 用"}
    assert check_variant(row, product) == "different"
    assert check_variant(row, dict(product, risk_level="high")) == "same"
    assert check_variant({}, product) == "uncertain"


@pytest.mark.parametrize("category", ["games", "vps", "compute", "domains"])
def test_non_membership_products_are_out_of_scope(category):
    assert (
        check_variant(
            {"title": "租用 Pro"}, {"key": "chatgpt-plus", "category_key": category}
        )
        == "same"
    )


@pytest.mark.parametrize("suffix", ["", "-annual", "-quarterly"])
def test_tiers_use_case_insensitive_word_boundaries(suffix):
    def verdict(key, title):
        return check_variant(
            {"raw_title": title, "duration_days": 30},
            {"category_key": "subscription", "key": key + suffix},
        )

    for tier in ("Ｐｒｏ", "Team", "GO"):
        assert verdict("chatgpt-plus", f"ChatGPT {tier}月卡") == "different"
    for tier in ("Max", "ULTRA"):
        assert verdict("claude-pro", f"Claude {tier}年卡") == "different"
    assert verdict("chatgpt-plus", "Google promo 直充") == "same"
    assert verdict("chatgpt-go", "ChatGPT Go 直充") == "same"
    assert verdict("chatgpt-pro", "ChatGPT Pro") == "same"
    assert verdict("claude-pro", "Claude Pro") == "same"
    assert verdict("claude-max-5x", "Claude Max 5x") == "same"


@pytest.mark.parametrize(
    "key,other_title",
    [
        ("chatgpt-pro", "ChatGPT Plus"),
        ("chatgpt-team-annual", "ChatGPT Pro 年卡"),
        ("chatgpt-go", "ChatGPT Team"),
        ("chatgpt-pro-500", "ChatGPT Pro 200"),
        ("chatgpt-pro-100", "GPTPlus"),
        ("claude-team", "Claude Ultra"),
        ("claude-team", "ClaudeMax5x"),
        ("claude-max-5x", "Claude Max 20倍 直充"),
        ("chatgpt-plus", "GPTPro500档"),
        ("claude-pro", "Claude Team"),
        ("claude-max-5x", "Claude Max 20x"),
        ("claude-max-20x-annual", "Claude Pro 年卡"),
        ("claude-ultra", "Claude Max 5x"),
        ("gemini-plus", "Google AI Pro"),
        ("gemini-pro-quarterly", "Gemini Ultra 季卡"),
        ("gemini-ultra", "GeminiPlus"),
        ("cursor-pro-annual", "Cursor ULTRA"),
        ("cursor-ultra", "Cursor Ｐｒｏ"),
        ("perplexity-max", "Perplexity Pro"),
        ("midjourney-pro", "Midjourney Mega"),
    ],
)
def test_sibling_tiers_match_real_catalog_keys(key, other_title):
    product = next(p for p in PRODUCTS if p["key"] == key)
    assert check_variant({"raw_title": other_title}, product) == "different"
    assert (
        check_variant({"title": product["name"] + " Google promo"}, product) == "same"
    )
