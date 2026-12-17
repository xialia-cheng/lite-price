"""Explicit card terms are evidence, not an invitation to guess a method."""

import pytest

from app.normalize.ai_review import normalize_title
from app.normalize.card_terms import (
    card_delivery,
    card_duration,
    extract_explicit_terms,
)


@pytest.mark.parametrize(
    "expected, words",
    [
        (
            "direct",
            [
                "直充",
                "【账号直充】",
                "官方直充",
                "【官充】",
                "官方直充/直充",
                "极速直充",
            ],
        ),
        ("cdk", ["卡密", "【兑换码】", "激活码", "卡密兑换码"]),
        (
            "credential",
            [
                "成品号",
                "拼车",
                "凭据",
                "共享号",
                "账号",
                "首登",
                "首 登直充",
                "非卡密 共享号",
                "非成品号 卖号",
            ],
        ),
        (
            None,
            [
                "非官充",
                "非直充",
                "非卡密",
                "不支持共享",
                "非成品号",
                "无需卡密",
                "非【极速直充】",
                "不能直充",
                "不支持官方直充",
                "不提供账号直充",
                "无法直充",
                "不支持极速直充",
                "直充不可用",
                "卡密无效",
                "非-直充",
                "CDK/直充",
                "direct卡密",
                "卡密+直充",
                "官方直充/激活码",
                "自动发货",
                "自动发卡",
                "秒充",
                "官方正品",
                "",
            ],
        ),
    ],
)
def test_explicit_delivery_only(expected, words):
    for word in words:
        assert (
            card_delivery(normalize_title(f"ChatGPT Plus 月卡 {word}")) == expected
        ), word


@pytest.mark.parametrize(
    "period", ["半年", "半年付", "半年付月卡", "半年月付", "半年卡"]
)
def test_half_year_never_implies_annual_or_monthly(period):
    title = f"Claude Pro {period} 官方直充"
    assert card_duration(normalize_title(title)) is None
    assert card_delivery(normalize_title(title)) is None
    assert extract_explicit_terms(title, {}) == {
        "delivery": None,
        "duration_days": None,
    }


def test_payload_is_authoritative_and_never_copied_or_mutated():
    payload = {"delivery": "cdk", "duration_days": 90, "private": "omit"}
    assert extract_explicit_terms("【官方直充】会员月卡", payload) == {
        "delivery": "cdk",
        "duration_days": 90,
    }
    assert payload == {"delivery": "cdk", "duration_days": 90, "private": "omit"}
    assert extract_explicit_terms("会员季付 官 充", {"delivery": "unknown"}) == {
        "delivery": "direct",
        "duration_days": 90,
    }
    assert extract_explicit_terms("会员首登月卡", {"delivery": "direct"}) == {
        "delivery": "direct",
        "duration_days": None,
    }
    assert extract_explicit_terms("会员月卡 卡密+直充", {}) == {
        "delivery": None,
        "duration_days": 30,
    }
