"""The public top deals and rentable hosts are rotating samples, not inventories."""

import httpx
import pytest
from sqlalchemy import select

from app.catalog.registry import set_meta
from app.collectors import adapters, catalogs, jobs
from app.core.config import settings
from app.core.db import engine
from app.core.schema import collector_runs, quotes, sources
from app.pricing.kernel import TTL_SECONDS


@pytest.mark.parametrize("key", ["cheapshark", "vast_ai"])
def test_rotating_rounds_preserve_partial_and_failure(client, monkeypatch, key):
    day = 86400
    start = 1797379200
    notices = []
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(jobs, "notify", lambda source, reason: notices.append(reason))
    with engine.begin() as db:
        set_meta(db, "usd_cny_date", start)
        set_meta(db, "usd_cny_rate", "7")

    def run(age, identities):
        monkeypatch.setattr(jobs, "now", lambda: start + age * day)
        monkeypatch.setattr(adapters.Adapter, "last", {})
        if key == "cheapshark":
            apps = list(catalogs.GAMES)
            payload = [
                {
                    "storeID": "1",
                    "steamAppID": apps[n] if n >= 0 else "999999999",
                    "salePrice": "1.23",
                    "dealID": str(n),
                }
                for n in identities
            ]
        else:
            payload = {
                "offers": [
                    {
                        "id": 100 + n,
                        "gpu_name": "RTX 4090",
                        "gpu_ram": 24564,
                        "num_gpus": 1,
                        "dph_total": "0.42",
                        "verification": "verified",
                        "rentable": True,
                    }
                    for n in identities
                ]
            }
        jobs.run(
            key, httpx.MockTransport(lambda req: httpx.Response(200, json=payload))
        )
        with engine.connect() as db:
            src = db.execute(select(sources).where(sources.c.key == key)).one()
            run = db.execute(
                select(collector_runs)
                .where(collector_runs.c.source_id == src.id)
                .order_by(collector_runs.c.id.desc())
            ).first()
            expiry = db.scalars(
                select(quotes.c.ttl_expires_at).where(quotes.c.source_id == src.id)
            ).all()
        return src, run, expiry

    _, first, _ = run(0, [0, 1, 2])
    assert first.quality["freshness"]["total"] == 3
    batch = [3, 3] + ([-1] if key == "cheapshark" else [])
    src, second, expiry = run(3, batch)
    quality = second.quality["freshness"]
    assert quality["basis"] == "current_round"
    assert (quality["fresh"], quality["total"]) == (1, 1)
    assert (quality["candidates"], quality["matched"]) == (2, 2)
    assert second.status == ("partial" if key == "cheapshark" else "ok")
    assert src.health == "healthy" and notices == []
    # Old identities remain persisted and expired. Their absence from the
    # sampled feed is not a request to delete or revive them.
    assert len(expiry) == 4 and sum(v <= start + 3 * day for v in expiry) == 3

    # The current batch contains known offers, but the FX clock is now stale.
    src, fx_loss, _ = run(8, [4])
    quality = fx_loss.quality["freshness"]
    assert (quality["candidates"], quality["matched"], quality["total"]) == (1, 0, 0)
    assert (src.health, fx_loss.status) == ("degraded", "partial")
    assert notices == ["本轮候选报价入库不足一半"]

    src, empty, _ = run(9, [])
    assert empty.status == "failed" and src.health == "degraded"


def test_rotating_feed_with_stale_current_evidence_still_alerts(client, monkeypatch):
    # Feed replay at the adapter boundary: preserve an explicit older evidence
    # timestamp if a current producer starts supplying it. HTTP run / normalize /
    # dedup / persisted TTL / alert code below are all real.
    t = 1797379200
    monkeypatch.setattr(settings, "collector_enabled", True)
    monkeypatch.setattr(jobs, "now", lambda: t)
    notices = []
    monkeypatch.setattr(jobs, "notify", lambda key, reason: notices.append(reason))

    records = []
    for i, product in enumerate(list(catalogs.GAMES.values())[:3]):
        kind, row = catalogs.market(
            product,
            "CNY",
            100,
            "in_stock",
            "https://www.cheapshark.com/",
            source_timestamp=t if i == 0 else t - TTL_SECONDS["open_data"],
        )
        records.append((kind, row))
    monkeypatch.setattr(jobs, "collect", lambda *a, **kw: records)
    jobs.run(
        "cheapshark", httpx.MockTransport(lambda req: pytest.fail("unexpected request"))
    )
    with engine.connect() as db:
        run = db.execute(select(collector_runs)).one()
        assert run.status == "ok", run.error_summary
        q = run.quality["freshness"]
        assert (q["fresh"], q["total"], run.matched_count) == (1, 3, 3)
    assert notices == ["新鲜报价不足一半"]
