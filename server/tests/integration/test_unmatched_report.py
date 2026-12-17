"""Offline full-report checks against the isolated SQLite test database."""

import json
import subprocess
import sys

import pytest
from sqlalchemy import insert, select

from app.core.db import transaction
from app.core.schema import raw_offers, sources
from app.normalize import unmatched_report as report


def _seed(rows):
    with transaction() as db:
        source_id = db.scalar(select(sources.c.id).where(sources.c.key == "kkam"))
        db.execute(
            insert(raw_offers),
            [
                {
                    "source_id": source_id,
                    "raw_title": title,
                    "raw_payload": payload,
                    "payload_hash": "fixture",
                    "normalize_status": state,
                    "fetched_at": 1,
                }
                for title, payload, state in rows
            ],
        )


def test_cli_groups_and_read_only(client):
    _seed(
        [
            ("ChatGPT Plus 直充", {"duration_days": 30}, "unmatched"),
            ("ChatGPT 月卡 直充", {}, "unmatched"),
            ("Claude Pro 季卡", {"delivery": "unknown"}, "unmatched"),
            ("陌生品牌 Plus 月卡 卡密", {}, "unmatched"),
            (
                "百度网盘超级会员 年卡 直充",
                {"source_url": "https://private.test"},
                "unmatched",
            ),
            ("ChatGPT Plus", {"duration_days": 90, "delivery": "cdk"}, "unmatched"),
            ("ChatGPT Plus 直充", {}, "matched"),
            ("Claude Pro 月卡", {}, "rejected"),
            ("Claude Pro 年卡", {}, "pending"),
        ]
    )
    with transaction(False) as db:
        before = db.execute(select(raw_offers)).all()
    run = subprocess.run(
        [sys.executable, "-m", "app.normalize.unmatched_report"],
        capture_output=True,
        check=True,
        text=True,
        timeout=30,
    )
    groups = json.loads(run.stdout)
    assert {name: group["count"] for name, group in groups.items()} == {
        "缺时长": 1,
        "缺档位": 1,
        "缺交付方式": 1,
        "疑似新品牌/未建SPU": 1,
        "其他": 2,
    }
    assert groups["缺时长"]["examples"] == ["ChatGPT Plus 直充"]
    assert groups["缺档位"]["examples"] == ["ChatGPT 月卡 直充"]
    assert groups["疑似新品牌/未建SPU"]["examples"] == ["… Plus 月卡 卡密"]
    assert "陌生品牌" not in run.stdout
    assert "百度网盘超级会员 年卡 直充" in groups["其他"]["examples"]
    assert "private" not in run.stdout + run.stderr
    with transaction(False) as db:
        assert db.execute(select(raw_offers)).all() == before


@pytest.mark.parametrize(
    "title",
    [
        "Google 月卡 直充",
        "ChatGPT promo 月卡 卡密",
        "promo 月卡 卡密",
        "服务 月付 直充",
    ],
)
def test_no_false_tier(title):
    assert report.classify(title, None, None) == "缺档位"


def test_english_terms_and_mixed_script_tiers():
    assert report.classify("ChatGPT Plus monthly direct", None, None) == "其他"
    assert report.classify("XYZ会员月卡直充", None, None) == "疑似新品牌/未建SPU"


def test_title_leak_prevention_and_bounded_samples(client, capsys):
    secret_fragments = [
        "https://private.invalid/query?token=abc",
        "www.example.com",
        "foo.net",
        "ＨＴＴＰＳ：／／私密。中国",
        "user@example.com",
        "token private",
        "Bearer secret",
        "密码 123456",
        "账号直充",
        "sk-secret",
        "https%3A%2F%2Fexample",
        "apiKey private",
        "opaqueSecret",
        "\x1b[31m",
    ]
    payload = {"source_url": "https://secret.org", "merchant_key": "private"}
    plain = ["ChatGPT Plus", "Claude Pro", "Cursor Pro", "Notion Plus", "Notion Plus"]
    _seed(
        [(f"{name} 月卡 直充", payload, "unmatched") for name in plain]
        + [
            (f"ChatGPT Plus 月卡 直充 {fragment}", payload, "unmatched")
            for fragment in secret_fragments
        ]
    )
    report.main()
    out = capsys.readouterr()
    group = json.loads(out.out)["其他"]
    assert group["count"] == len(plain) + len(secret_fragments)
    assert group["examples"] == [
        "Notion Plus 月卡 直充",
        "Cursor Pro 月卡 直充",
        "Claude Pro 月卡 直充",
    ]
    assert all(
        s not in out.out + out.err for s in (*secret_fragments, *payload.values())
    )


@pytest.mark.parametrize("term", ["半年", "半年付"])
def test_half_year_is_explicit_term(term):
    assert report.classify(f"Claude Pro {term} 直充", 30, None) == "其他"
    assert report.classify(f"Claude Pro {term}", None, None) == "缺交付方式"
