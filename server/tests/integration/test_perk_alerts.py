from app import worker
from app.collectors import jobs
from app.core.config import settings


def test_daily_perk_alert_fingerprint_and_reminder(client, monkeypatch):
    clock = [1800000000]
    stale = ["one", "two"]
    sent = []
    monkeypatch.setattr(
        worker,
        "library",
        lambda _: {"perks": [{"key": k, "stale": True} for k in stale]},
    )
    monkeypatch.setattr(worker, "persist_summary", lambda: None)
    monkeypatch.setattr(worker, "snapshot", lambda *_: None)
    monkeypatch.setattr(jobs, "now", lambda: clock[0])
    monkeypatch.setattr(settings, "admin_email", "alerts@example.org")
    monkeypatch.setattr(
        jobs.MailSender, "alert", lambda self, email, body: sent.append(body)
    )
    worker.daily()
    stale.reverse()
    clock[0] += 86400
    worker.daily()
    assert len(sent) == 1
    clock[0] += 6 * 86400
    worker.daily()
    assert len(sent) == 2
    stale[:] = ["two", "three"]
    worker.daily()
    assert len(sent) == 3
    stale.clear()
    worker.daily()
    assert len(sent) == 3
    stale.extend(["three", "two"])
    worker.daily()
    assert len(sent) == 4
    assert all("2 项" in body for body in sent)
