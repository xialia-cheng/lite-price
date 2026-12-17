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
