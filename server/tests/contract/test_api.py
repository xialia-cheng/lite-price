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
        if op["x-batch"] == 1
    }
    assert expected == {(p, m) for p, ops in actual["paths"].items() for m in ops}
    for p, m in expected:
        a = actual["paths"][p][m]
        b = spec["paths"][p][m]
        assert a.get("requestBody") == b.get("requestBody")
        assert a["responses"]["200"]["content"] == b["responses"]["200"]["content"]
        assert {x["name"] for x in a.get("parameters", [])} == {
            x["name"] for x in b.get("parameters", [])
        }
        assert ("security" in b) == (p == "/health" or p.startswith("/v1/auth/"))
    for k, v in actual["components"]["schemas"].items():
        if k not in ("ValidationError", "HTTPValidationError"):
            assert spec["components"]["schemas"][k] == v
