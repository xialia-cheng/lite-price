from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Event

import httpx
import pytest

from app.collectors import adapters


def test_domain_wait_does_not_block_other_domains(monkeypatch):
    monkeypatch.setattr(adapters.Adapter, "last", {})
    now = [0]
    waiting, release = Event(), Event()
    seen = []

    def sleep(delay):
        waiting.set()
        assert release.wait(3), "test did not release waiter"
        now[0] += delay

    def send(request):
        seen.append((request.url.host, now[0]))
        return httpx.Response(200, json={"ok": True})

    first = "https://one.example/"
    other = "https://two.example/"
    with (
        httpx.Client(transport=httpx.MockTransport(send)) as client,
        ThreadPoolExecutor(2) as pool,
    ):
        reader = adapters.Adapter(client, lambda: now[0], sleep, guest=True)
        reader.read(first)
        blocked = pool.submit(reader.read, first)
        try:
            assert waiting.wait(2)
            assert pool.submit(reader.read, other).result(timeout=2) == {"ok": True}
            assert not blocked.done()
        finally:
            release.set()
        assert blocked.result(timeout=2) == {"ok": True}

    assert seen == [("one.example", 0), ("two.example", 0), ("one.example", 5)]


class Chunks(httpx.SyncByteStream):
    def __init__(self):
        self.reads = 0
        self.closed = False

    def __iter__(self):
        for part in (b"1234", b"5678", b"9012"):
            self.reads += 1
            yield part

    def close(self):
        self.closed = True


@pytest.mark.parametrize(("headers", "reads"), [({}, 2), ({"content-length": "12"}, 0)])
def test_capped_response_stops_and_closes_stream(monkeypatch, headers, reads):
    monkeypatch.setattr(adapters, "MAX_RESPONSE_BYTES", 6)
    monkeypatch.setattr(adapters.Adapter, "last", {})
    stream = Chunks()

    def send(request):
        assert request.headers["accept-encoding"] == "identity"
        return httpx.Response(200, headers=headers, stream=stream)

    with (
        httpx.Client(transport=httpx.MockTransport(send)) as client,
        pytest.raises(ValueError, match="response too large"),
    ):
        adapters.Adapter(client).read("https://size.example/", text=True)
    assert (stream.reads, stream.closed) == (reads, True)


def test_models_dev_missing_cost_keeps_valid_quotes():
    data = {
        "openai": {
            "id": "openai",
            "models": {
                "unknown": {"cost": None},
                "excluded": {},
                "valid": {"cost": {"input": Decimal("0.125")}},
            },
        },
    }
    [(kind, quote)] = adapters.official_models(data, models_dev=True)
    assert (kind, quote["product_key"], quote["input_per_m"]) == (
        "official",
        "valid",
        Decimal("0.125"),
    )
