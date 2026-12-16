from pathlib import Path

import yaml
from openapi_spec_validator import validate

from app.main import app


def test_contract():
    spec = yaml.safe_load(Path("../docs/openapi.yaml").read_text())
    validate(spec)
    actual = app.openapi()
    expected = {
        (p, m)
        for p, ops in spec["paths"].items()
        for m, op in ops.items()
        if op["x-batch"] <= 2
    }
    assert expected == {(p, m) for p, ops in actual["paths"].items() for m in ops}
    for p, m in expected:
        a = actual["paths"][p][m]
        b = spec["paths"][p][m]
        assert a.get("requestBody") == b.get("requestBody")
        assert a["responses"]["200"] == b["responses"]["200"]
        assert a.get("parameters", []) == b.get("parameters", [])
        assert ("security" in b) == (p == "/health" or p.startswith("/v1/auth/"))
    assert len(expected) == 42
    assert actual["components"]["schemas"] == spec["components"]["schemas"]
    from app.main import messages

    assert set(messages) == set(
        spec["components"]["schemas"]["Error"]["properties"]["code"]["enum"]
    )
