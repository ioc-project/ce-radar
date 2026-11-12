#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
from pathlib import Path

import jsonschema
import pytest
import yaml
from fastapi.testclient import TestClient

from ioc_ce_security_detections.main import create_app
from tests.conftest import make_result

SPEC = yaml.safe_load(
    (Path(__file__).parents[3] / "specs/001-oxp-health-monitor/contracts/openapi.yaml").read_text()
)


def _schema():
    return {"components": SPEC["components"], **SPEC["components"]["schemas"]["HealthReport"]}


@pytest.mark.parametrize(
    "result",
    [None, make_result(True), make_result(False, "connection error: ConnectError")],
    ids=["unknown", "reachable", "unreachable"],
)
def test_health_matches_contract(settings, state, result):
    if result is not None:
        state.update(result)
    with TestClient(create_app(settings, state, run_checker=False)) as c:
        r = c.get("/health")
    assert r.status_code == 200
    jsonschema.validate(r.json(), _schema())
