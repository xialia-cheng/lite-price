"""Check the boundary between empty parser output and collector run failures."""

import json

import httpx
import pytest
from sqlalchemy import select

from app.collectors import adapters, jobs, official
from app.core.config import settings
from app.core.db import transaction
from app.core.schema import collector_runs, official_prices, sources


@pytest.mark.parametrize(
    ("key", "status"),
    [("official_netflix_us", 200), ("official_chatgpt", 203), ("official_google", 200)],
)
def test_no_official_plans_reports_shape_not_content(
    client, monkeypatch, caplog, key, status
):
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    html = '<html><body data-token="private-value">暂无价格</body></html>'
    assert not list(official.parse(key, html))

    def respond(request):
        return httpx.Response(
            status, html=html, headers={"Set-Cookie": "session=private-value"}
        )

    jobs.run(key, httpx.MockTransport(respond))

    [event] = [
        json.loads(record.getMessage())
        for record in caplog.records
        if record.name == jobs.logger.name
    ]
    assert event["event"] == "collection_failed"
    assert event["source"] == key
    assert event["error"] == "PublicListingsUnavailable"
    with transaction(False) as db:
        run = db.execute(
            select(collector_runs, sources.c.health, sources.c.last_error)
            .join(sources, sources.c.id == collector_runs.c.source_id)
            .where(sources.c.key == key)
        ).one()
        assert (run.status, run.health, run.last_error) == (
            "failed",
            "degraded",
            "ValueError",
        )
        assert "no_matching_official_plans" in run.error_summary
        assert f"HTTP {status}" in run.error_summary
        assert f"bytes={len(html.encode())}" in run.error_summary
        assert not db.scalar(
            select(official_prices.c.source_id).where(
                official_prices.c.source_id == run.source_id
            )
        )
    for sensitive in ("private-value", "暂无价格", official.OFFICIAL_SITES[key].url):
        assert sensitive not in run.error_summary + caplog.text


def test_collection_failure_does_not_log_exception_message(client, monkeypatch, caplog):
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(adapters.Adapter, "last", {})

    def fail(request):
        raise ValueError("not-for-logs")

    jobs.run("official_google", httpx.MockTransport(fail))
    assert "not-for-logs" not in caplog.text
    with transaction(False) as db:
        assert db.scalar(select(collector_runs.c.error_summary)) == "ValueError"


@pytest.mark.parametrize(
    (
        "key",
        "lang",
        "body",
        "reason",
        "labels",
        "dollars",
        "won",
        "section",
        "conflicts",
    ),
    [
        (
            "official_chatgpt",
            "en-US",
            "<h3>Go</h3>₩13,000 / month<h3>Plus</h3>₩29,000 / month",
            "regional_currency_mismatch",
            2,
            0,
            2,
            0,
            0,
        ),
        (
            "official_chatgpt",
            "en-US",
            "<h3>Go</h3><h3>Plus</h3><script>$1234/month</script>",
            "missing_dollar_amount",
            2,
            0,
            0,
            0,
            0,
        ),
        (
            "official_chatgpt",
            "en-US",
            "<h3>Go</h3>US$8/month $11 USD/month",
            "conflicting_plan_amounts",
            1,
            2,
            0,
            0,
            1,
        ),
        (
            "official_chatgpt",
            "en-US",
            "<p>All billing information: USD</p><h3>Go</h3>$9/month<h3>Plus</h3>$21/month",
            "missing_explicit_usd",
            2,
            2,
            0,
            0,
            0,
        ),
        (
            "official_chatgpt",
            "en-US",
            "<h3>Go</h3>US$9/month $11/month",
            "missing_explicit_usd",
            1,
            2,
            0,
            0,
            0,
        ),
        (
            "official_chatgpt",
            "sensitive-locale",
            "<h3>Plus</h3>USD $20/month",
            "locale_contract_mismatch",
            1,
            1,
            0,
            0,
            0,
        ),
        (
            "official_netflix_us",
            "en",
            "<h2>Plans</h2><table><tr><td>Standard</td></tr></table>",
            "missing_us_pricing_section",
            0,
            0,
            0,
            0,
            0,
        ),
        (
            "official_netflix_us",
            "en",
            "<h2>Pricing (US Dollar)</h2><li>Standard:</li>",
            "missing_dollar_amount",
            1,
            0,
            0,
            1,
            0,
        ),
        (
            "official_netflix_us",
            "en",
            "Pricing (US Dollar)<li>Standard with ads: $4/month</li>",
            "plan_unmatched",
            0,
            1,
            0,
            1,
            0,
        ),
        (
            "official_netflix_us",
            "en",
            "Pricing (US Dollar)<li>Standard: $10/month</li><li>Standard: $20/month</li>",
            "conflicting_plan_amounts",
            2,
            2,
            0,
            1,
            1,
        ),
        (
            "official_netflix_us",
            "en",
            "Pricing (US Dollar) Pricing (Canadian Dollar)<li>Premium: $33/month</li>",
            "regional_currency_mismatch",
            1,
            1,
            0,
            1,
            0,
        ),
    ],
)
def test_regional_failures_are_actionable_without_body_or_prices(
    client,
    monkeypatch,
    caplog,
    key,
    lang,
    body,
    reason,
    labels,
    dollars,
    won,
    section,
    conflicts,
):
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    html = f'<html lang="{lang}"><body>{body}<a href="?token=private-marker">private-marker</a></body></html>'
    seen = []

    def respond(request):
        seen.append(str(request.url))
        return httpx.Response(200, html=html, headers={"Set-Cookie": "private-marker"})

    jobs.run(key, httpx.MockTransport(respond))
    assert seen == [official.OFFICIAL_SITES[key].url]  # no fallback requests
    with transaction(False) as db:
        run = db.execute(select(collector_runs)).one()
        assert (run.status, run.matched_count) == ("failed", 0)
        assert not db.execute(select(official_prices)).first()
    safe_lang = "other" if lang == "sensitive-locale" else lang.lower()
    for field in (
        f"reason={reason}",
        f"lang={safe_lang}",
        f"target_labels={labels}",
        f"dollar_amounts={dollars}",
        f"won_markers={won}",
        f"usd_section={section}",
        f"conflicting_plans={conflicts}",
    ):
        assert field in run.error_summary.split()
    for secret in ("private-marker", "sensitive-locale", "$", "₩", "<h3>", "29,000"):
        assert secret not in run.error_summary + caplog.text


@pytest.mark.parametrize(
    ("key", "body", "expected"),
    [
        (
            "official_chatgpt",
            "<h3>Go</h3>US$9/month<h3>Plus</h3>$21 USD/month",
            {"chatgpt-go": 900, "chatgpt-plus": 2100},
        ),
        (
            "official_netflix_us",
            (
                "<h2>Pricing (US Dollar)</h2><li>Standard with ads: $7/month</li>"
                "<li>Standard: $16/month</li><li>Premium: $23/month</li>"
            ),
            {"netflix-standard": 1600, "netflix-premium": 2300},
        ),
    ],
)
def test_unambiguous_us_prices_still_reach_worker(
    client, monkeypatch, key, body, expected
):
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    jobs.run(
        key,
        httpx.MockTransport(
            lambda request: httpx.Response(
                200, html=f'<html lang="en-US">{body}</html>'
            )
        ),
    )
    with transaction(False) as db:
        run = db.execute(select(collector_runs)).one()
        assert (run.status, run.matched_count) == ("ok", 2)
        rows = db.execute(select(official_prices)).all()
        assert {(r.region, r.currency) for r in rows} == {("US", "USD")}
        assert {r.product_key: r.price_minor for r in rows} == expected
