from datetime import date
from urllib.parse import urlsplit

from sqlalchemy import func, select

from app.catalog.registry import DATA
from app.core.db import transaction
from app.core.schema import official_prices, quotes


def test_reference_subscriptions_are_private_cached_and_never_ranked(client):
    path = "/v1/benchmarks"
    assert client.get(path).status_code == 401
    response = client.get(path, headers=client.admin)
    assert response.status_code == 200
    items = response.json()
    expected = {
        "chatgpt-plus": (2000, "help.openai.com"),
        "claude-pro": (2000, "support.claude.com"),
        "cursor-pro": (2000, "cursor.com"),
        "gemini-pro": (1999, "one.google.com"),
        "perplexity-pro": (2000, "www.perplexity.ai"),
        "notion-plus": (1200, "www.notion.com"),
        "microsoft-365": (999, "www.microsoft.com"),
    }
    assert {p.stem for p in (DATA / "benchmarks").glob("*.json")} == expected.keys()
    assert len(items) == len(expected)
    assert {row["key"] for row in items} == expected.keys()
    for item in items:
        assert (item["region"], item["currency"], item["period"]) == (
            "US",
            "USD",
            "month",
        )
        url = urlsplit(item["source_url"])
        assert url.scheme == "https" and url.username is None and not url.fragment
        assert (item["price_cents"], url.netloc) == expected[item["key"]]
        assert date.fromisoformat(item["checked_on"])
        assert item["name"] and item["note"]
    headers = {**client.admin, "If-None-Match": response.headers["ETag"]}
    assert client.get(path, headers=headers).status_code == 304
    with transaction(False) as db:
        for table in (quotes, official_prices):
            assert db.scalar(select(func.count()).select_from(table)) == 0
