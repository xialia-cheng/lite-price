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
        "chatgpt-go": (800, "chatgpt.com"),
        "chatgpt-plus": (2000, "help.openai.com"),
        "chatgpt-pro-100": (10000, "help.openai.com"),
        "chatgpt-pro-200": (20000, "help.openai.com"),
        "chatgpt-pro-500": (50000, "help.openai.com"),
        "chatgpt-team": (2500, "help.openai.com"),
        "claude-pro": (2000, "support.claude.com"),
        "claude-max-5x": (10000, "claude.com"),
        "claude-ultra": (20000, "claude.com"),
        "cursor-pro": (2000, "cursor.com"),
        "gemini-pro": (1999, "gemini.google"),
        "gemini-ultra": (9999, "gemini.google"),
        "github-copilot-pro": (1000, "docs.github.com"),
        "github-copilot-pro-plus": (3900, "docs.github.com"),
        "github-copilot-max": (10000, "docs.github.com"),
        "midjourney-basic": (1000, "docs.midjourney.com"),
        "midjourney-standard": (3000, "docs.midjourney.com"),
        "midjourney-pro": (6000, "docs.midjourney.com"),
        "midjourney-mega": (12000, "docs.midjourney.com"),
        "perplexity-pro": (2000, "www.perplexity.ai"),
        "notion-plus": (1200, "www.notion.com"),
        "microsoft-365": (999, "www.microsoft.com"),
        "microsoft-365-family": (1299, "www.microsoft.com"),
        "apple-music": (1199, "www.apple.com"),
        "apple-music-family": (1999, "www.apple.com"),
        "spotify-individual": (1299, "www.spotify.com"),
        "spotify-family": (2199, "www.spotify.com"),
        "netflix-standard": (1999, "help.netflix.com"),
        "netflix-premium": (2699, "help.netflix.com"),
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
        if item["key"] in {"gemini-pro", "gemini-ultra"}:
            assert item["source_url"] == "https://gemini.google/us/subscriptions/?hl=en"
        assert date.fromisoformat(item["checked_on"])
        assert item["name"] and item["note"]
    headers = {**client.admin, "If-None-Match": response.headers["ETag"]}
    assert client.get(path, headers=headers).status_code == 304
    with transaction(False) as db:
        for table in (quotes, official_prices):
            assert db.scalar(select(func.count()).select_from(table)) == 0
