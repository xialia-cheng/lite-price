"""Offline examples; synthetic amounts and identifiers are not price defaults."""

import json
from secrets import token_hex

import pytest
from pydantic import ValidationError

from app.normalize.privacy import MASK, clean_offer, public_url, redact
from app.normalize.risk_tiers import TIERS, annotate
from app.normalize.shadow_review import Decision, Sample, _parse, veto


@pytest.mark.parametrize(
    ("title", "extra", "risk", "notice"),
    [
        ("【账号直充】月卡", {}, "green", None),
        ("非共享，非黑卡，账号直充", {}, "green", None),
        ("非共享，另有共享", {}, "red", "account_ownership"),
        ("月卡", {"delivery": "unknown"}, "yellow", "after_sales_delivery"),
        ("参考价", {"raw_currency": "KRW"}, "yellow", "price_channel_anomaly"),
        ("卡密", {"source_url": None}, "yellow", "price_channel_anomaly"),
        ("卡密", {"risk_flags": ["below_anchor"]}, "yellow", "price_channel_anomaly"),
        (
            "卡密",
            {"risk_flags": ["below_median"], "delivery": "unknown"},
            "orange",
            "price_channel_anomaly",
        ),
        ("月卡", {"spec_match": "variant"}, "yellow", "duration_spec"),
        ("试用卡", {}, "orange", "duration_spec"),
        ("月卡", {"warranty_days": 2}, "orange", "after_sales_delivery"),
        ("无售后", {}, "orange", "after_sales_delivery"),
        ("尼日利亚区", {}, "orange", "fund_source"),
        ("黑卡", {}, "red", "fund_source"),
        ("代下", {}, "red", "fund_source"),
        ("共享", {"risk_flags": ["below_anchor"]}, "red", "account_ownership"),
        ("成品号", {}, "red", "account_ownership"),
        ("首登", {}, "red", "account_ownership"),
        ("月卡", {"risk_flags": ["bait"]}, "red", "price_channel_anomaly"),
    ],
)
def test_risk_and_tier(title, extra, risk, notice):
    values = {
        "delivery": "direct",
        "source_url": "https://catalog.example/item",
    } | extra
    annotate(values, title, currency=extra.get("raw_currency", "CNY"), redacted=False)
    assert (values["risk_level"], values["tier"]) == (risk, TIERS[risk])
    notes = json.loads(values["risk_notices_json"])
    assert (notice in notes) if notice else not notes
    if values["tier"] == "tier3":
        assert values["source_url"] is None


def test_redaction_is_local_and_separate_from_business_logic():
    part = token_hex(7)
    listing = "共享号/月卡"
    hidden = f"{listing} 邮箱:{part}@example.org; 密码:{part}；售后"
    cleaned = redact(hidden)
    assert listing in cleaned and "售后" in cleaned and cleaned.count(MASK) == 2
    assert part not in cleaned
    assert redact(cleaned) == cleaned
    for ordinary in ("ChatGPT Plus", "QQ音乐", "【充手机号】爱奇艺", "账号直充"):
        assert redact(ordinary) == ordinary
    for text in (
        "Bearer " + part,
        "ＱＱ：" + part,
        "微信号：" + part,
        "https://x.example/" + part,
    ):
        assert part not in redact(text)
    original = {
        "title": listing,
        "coupon_note": hidden,
        "source_url": "https://x.example/?token=" + part,
    }
    cleaned = clean_offer(original)
    assert cleaned["redaction_applied"] and part not in str(cleaned)
    assert cleaned["source_url"] is None and part in str(original)
    assert public_url("https://name@x.example/") is None
    assert public_url("https://example.org/path?goods_id=23") is not None


def _decision(**changes):
    return {
        "suggested_risk_level": "green",
        "suggested_tier": "tier1",
        "risk_notices": [],
        "delivery": "direct",
        "confidence": 0.9,
        "reasoning": "clear",
    } | changes


@pytest.mark.parametrize(
    "change",
    [
        {"official": True},
        {"trust_tier": "T1"},
        {"suggested_tier": "tier3"},
        {"risk_notices": ["fund_source", "fund_source"]},
        {"risk_notices": ["unknown"]},
        {"delivery": "official"},
        {"reasoning": "a" * 401},
        {"confidence": True},
        {"confidence": "0.95"},
        {"confidence": -0.1},
        {"confidence": 1.01},
        {"confidence": float("nan")},
    ],
)
def test_strict_shadow_schema(change):
    with pytest.raises(ValidationError):
        Decision.model_validate(_decision(**change))


def test_duplicate_ids_fail_closed_and_veto_is_not_just_a_tier_comparison():
    sample = Sample(1, None, 2, "v", "首登", "red", ("account_ownership",))
    downgrade = Decision.model_validate(
        _decision(suggested_tier="tier3", suggested_risk_level="orange")
    )
    assert veto(sample, downgrade) == "rule_downgrade"
    removed = Decision.model_validate(
        _decision(suggested_tier="tier3", suggested_risk_level="red")
    )
    assert veto(sample, removed) == "rule_notice_removed"
    retained = removed.model_copy(update={"risk_notices": ["account_ownership"]})
    assert veto(sample, retained) is None
    repeated = {"id": "0", "decision": _decision()}
    invalid = {"id": "1", "decision": _decision(official=True)}
    good = {"id": "2", "decision": _decision(reasoning="provider text")}
    text = json.dumps({"items": [repeated, invalid, good, repeated]})
    parsed = _parse(json.dumps({"choices": [{"message": {"content": text}}]}), 3)
    assert set(parsed) == {2} and "provider text" not in str(parsed)


@pytest.mark.parametrize(
    ("product_key", "title", "note"),
    [
        (
            "bilibili",
            "【官方直充】哔哩哔哩大会员1个月【新用户】",
            "price_channel_anomaly",
        ),
        (
            "iqiyi",
            "【链接直充】爱奇艺黄金会员1个月-限移动手机号",
            "price_channel_anomaly",
        ),
        (
            "tencent-video",
            "【链接直充】腾讯视频会员1个月-限移动手机号",
            "price_channel_anomaly",
        ),
        ("iqiyi", "【官方直充】创维酷开影视会员1个月-爱奇艺VIP", "duration_spec"),
        ("youku", "【官方直充】创维酷开影视会员1个月-优酷VIP", "duration_spec"),
        ("tencent-video", "【账号直充】腾讯视频SVIP会员『1个月』", "duration_spec"),
        ("tencent-video-annual", "腾讯视频家庭版年卡", "duration_spec"),
        ("tencent-video-quarterly", "腾讯视频超级会员季卡", "duration_spec"),
        ("tencent-video", "腾讯视频 ＳＶＩＰ 直充", "duration_spec"),
        ("iqiyi", "爱奇艺黄金会员月卡仅限中国联通用户", "price_channel_anomaly"),
        ("bilibili", "哔哩哔哩大会员 新老用户均可", None),
        ("bilibili", "哔哩哔哩大会员 新用户及老用户均可", None),
        ("bilibili-tv-joint-annual", "哔哩哔哩电视大会员联合会员年卡", None),
        ("youku-svip", "优酷 SVIP", None),
        ("tencent-video", "腾讯视频 VIP 直充", None),
        ("iqiyi", "爱奇艺黄金会员月卡 不限运营商", None),
    ],
)
def test_title_restrictions_only_affect_eligible_editions(product_key, title, note):
    values = {"delivery": "direct", "source_url": "https://catalog.example/item"}
    annotate(values, title, currency="CNY", redacted=False, product_key=product_key)
    assert values["tier"] == ("tier2" if note else "tier1")
    assert json.loads(values["risk_notices_json"]) == ([note] if note else [])
