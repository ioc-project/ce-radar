#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import json

import pytest

from tests.conftest import fixture_files

JSON = {"content-type": "application/json"}
STATUS = {"invalid_json": 400, "schema_violation": 422}
SENTINEL = "SECRET-SENTINEL-123"


def assert_rejection_shape(body, reason):
    assert body["status"] == "rejected"
    assert body["reason"] == reason
    assert 1 <= len(body["errors"]) <= 10
    for err in body["errors"]:
        assert set(err) == {"path", "keyword", "detail"}
        assert all(isinstance(v, str) for v in err.values())


@pytest.mark.parametrize("path", fixture_files("invalid"), ids=lambda p: p.stem)
def test_invalid_body_is_rejected(client, path):
    reason = path.name.split("__", 1)[0]
    r = client.post("/callback", content=path.read_bytes(), headers=JSON)
    assert r.status_code == STATUS[reason]
    assert_rejection_shape(r.json(), reason)


def test_missing_field_is_named(client):
    path = next(p for p in fixture_files("invalid") if p.stem.endswith("missing-session"))
    r = client.post("/callback", content=path.read_bytes(), headers=JSON)
    assert any("'session'" in e["detail"] for e in r.json()["errors"])


def test_bad_utf8_is_rejected_as_invalid_json(client):
    r = client.post("/callback", content=b"\xff\xfe\x00", headers=JSON)
    assert r.status_code == 400 and r.json()["reason"] == "invalid_json"


def test_submitted_values_are_never_reflected(client):
    event = json.loads(
        next(p for p in fixture_files("valid") if p.stem == "tool.started").read_text()
    )
    event["time"] = SENTINEL
    event["session"]["id"] = SENTINEL
    event["data"]["input"] = SENTINEL
    event["data"]["tool"] = {"name": 5, SENTINEL: SENTINEL}
    event[SENTINEL] = SENTINEL
    r = client.post("/callback", json=event, headers=JSON)
    assert r.status_code == 422
    assert SENTINEL not in r.text
