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
