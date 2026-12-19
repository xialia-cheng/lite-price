"""Offline summaries, redaction and the optional daily side effect."""

import json
import subprocess
import sys

from sqlalchemy import insert, select, update

from app import worker
from app.catalog.registry import meta, set_meta
from app.core.db import transaction
from app.core.schema import audit_log, raw_offers, sources
from app.core.security import now
from app.normalize import unmatched_report as report
from app.normalize.pipeline import ingest


def _seed(db):
    t = now()
    db.execute(
        update(sources)
        .where(sources.c.key == "kkam")
        .values(enabled=1, health="healthy")
    )
    src = db.execute(select(sources).where(sources.c.key == "kkam")).one()
    other = db.scalar(select(sources.c.id).where(sources.c.key == "steam"))
    secret = "https://seller.invalid/?code=private"
    for title, delivery, source_id in [
        ("ChatGPT Plus 月卡 官方直充", "unknown", src.id),
        ("Claude Pro 月卡 兑换码", None, src.id),
        ("ChatGPT Plus 月卡 卡密+直充", "unknown", src.id),
        ("首登 月卡 直充", None, src.id),
        ("会员半年付月卡 卡密", None, src.id),
        ("Claude Pro 月卡 非卡密", "unknown", src.id),
        ("ChatGPT Plus 月卡 直充", "direct", src.id),
        ("secret-seller-" * 12 + secret, None, other),
    ]:
        db.execute(
            insert(raw_offers).values(
                source_id=source_id,
                raw_title=title,
                raw_payload={
                    "source_url": secret,
                    "delivery": delivery,
                    "private": "seller-private",
                },
                payload_hash="private",
                normalize_status="unmatched",
                fetched_at=t,
            )
        )
    records = [
        (
            "quote",
            {
                "title": "ChatGPT Plus 月卡",
                "product_key": "chatgpt-plus",
                "merchant_key": f"kkam:{i}",
                "raw_id": str(i),
                "delivery": method,
                "price_cents": 1500,
                "stock_status": stock,
                "source_url": link,
            },
        )
        for i, (method, stock, link) in enumerate(
            [
                ("direct", "in_stock", "https://vip.kkam.cn/"),
                ("unknown", "in_stock", "https://vip.kkam.cn/"),
                ("direct", "out_of_stock", "https://vip.kkam.cn/"),
                ("cdk", "in_stock", None),
            ],
            1,
        )
    ]
    ingest(db, src, records, t)
    for action, detail in [
        (
            "ai_review",
            json.dumps(
                {
                    "hashes": ["private"],
                    "verdicts": {"accept": 2, "reject": 1, "private": 101},
                    "promoted": [{"raw_id": 8080, "spu_id": 12, "private": secret}],
                    "rejected_raw": 2,
                    "rule_rejected": 1,
                    "unresolved": 1,
                    "fallback": False,
                }
            ),
        ),
        (
            "ai_review",
            json.dumps(
                {
                    "fallback": True,
                    "unresolved": 3,
                    "timeout": "private",
                    "promoted": [],
                }
            ),
        ),
        ("ai_review", "corrupt-private"),
        ("other", json.dumps({"unresolved": 777})),
    ]:
        db.execute(
            insert(audit_log).values(
                action=action, detail=detail, ip="worker", created_at=t
            )
        )


def _assert_redacted(text):
    assert not any(
        word in text
        for word in (
            "private",
            "seller-",
            "https://",
            "?code",
            "raw_id",
            "spu_id",
            "hashes",
            "timeout",
        )
    )


def test_summary_snapshot_and_funnel(client):
    with transaction() as db:
        _seed(db)
    summary = report.build_summary()
    assert report.load_summary() is None
    assert summary["unmatched_groups"] == report.report()
    assert summary["by_source_type"] == {"kawang": 7, "open_data": 1}
    assert summary["delivery_gaps"] == {
        "total": 8,
        "unknown": 7,
        "unknown_ratio": 7 / 8,
        "recoverable": 2,
        "direct": 1,
        "cdk": 1,
    }
    assert summary["guest_display_funnel"] == {
        "guest_display": 4,
        "linked": 3,
        "ranked": 2,
        "comparable": 1,
        "conversion_ratio": 0.25,
    }
    failed, partial = summary["recent_review_ticks"]
    assert failed["verdicts"] == {"accept": 0, "reject": 0, "review": 0}
    assert failed["fallback"] and failed["unresolved"] == 3
    assert partial["verdicts"] == {"accept": 2, "reject": 1, "review": 0}
    assert partial["promoted"] == 1 and partial["rejected_raw"] == 2
    assert partial["rule_rejected"] == 1 and partial["unresolved"] == 1
    assert not partial["fallback"]
    saved = report.persist_summary()
    assert report.load_summary() == saved
    with transaction(False) as db:
        _assert_redacted(meta(db, "unmatched_report:summary"))


def test_missing_corrupt_and_empty_state(client):
    assert report.load_summary() is None
    for invalid in ("", "bad", "[]", "null", "{}", '{"unexpected": 1}'):
        with transaction() as db:
            set_meta(db, report.SUMMARY_KEY, invalid)
        assert report.load_summary() is None
    result = report.persist_summary()
    assert result["delivery_gaps"]["unknown_ratio"] == 0
    assert result["guest_display_funnel"]["conversion_ratio"] == 0
    assert not result["recent_review_ticks"]
    assert report.load_summary() == result


def test_cli_persist_show_and_read_only_default(client):
    def run(*args):
        process = subprocess.run(
            [sys.executable, "-m", "app.normalize.unmatched_report", *args],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
        _assert_redacted(process.stdout + process.stderr)
        return json.loads(process.stdout)

    assert run("--show") is None
    with transaction() as db:
        _seed(db)
    assert tuple(run()) == report.GROUPS
    assert report.load_summary() is None
    saved = run("--persist")
    assert saved == report.load_summary()
    with transaction() as db:
        db.execute(update(raw_offers).values(normalize_status="rejected"))
    assert run("--show") == saved
    assert report.build_summary()["delivery_gaps"]["total"] == 0


def test_daily_failure_isolated_after_snapshot(client, monkeypatch, caplog):
    committed = []

    def fail():
        with transaction(False) as db:
            committed.append(meta(db, "snapshot-complete"))
        raise RuntimeError("https://private.invalid/?code=leak")

    notified = []
    monkeypatch.setattr(
        worker, "snapshot", lambda db, sid, t: set_meta(db, "snapshot-complete", "yes")
    )
    monkeypatch.setattr(worker, "persist_summary", fail)
    monkeypatch.setattr(
        worker, "library", lambda t: {"perks": [{"key": "example", "stale": True}]}
    )
    monkeypatch.setattr(worker, "notify", lambda *args, **kw: notified.append(args))
    worker.daily()
    assert committed == ["yes"]
    assert notified and "unmatched_report_failed" in caplog.text
    assert "private" not in caplog.text and "leak" not in caplog.text
