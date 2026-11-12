#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
from prometheus_client.parser import text_string_to_metric_families

from tests.conftest import FIXTURES

VALID = (FIXTURES / "valid" / "tool.started.json").read_bytes()


def rejected(client, reason):
    for family in text_string_to_metric_families(client.get("/metrics").text):
        for s in family.samples:
            if s.name == "callback_rejected_total" and s.labels == {"reason": reason}:
                return s.value
    raise AssertionError(reason)


def test_media_type_rejection_is_counted(client):
    client.post("/callback", content=VALID, headers={"content-type": "text/plain"})
    assert rejected(client, "unsupported_media_type") == 1


def test_oversize_rejection_is_counted(state, validator):
    from fastapi.testclient import TestClient

    from ioc_ce_security_detections.config import Settings
    from ioc_ce_security_detections.main import create_app

    settings = Settings(_env_file=None, oxp_api_base_url="http://oxp.test", max_body_bytes=10)
    with TestClient(create_app(settings, state, run_checker=False, validator=validator)) as c:
        c.post("/callback", content=VALID, headers={"content-type": "application/json"})
        assert rejected(c, "payload_too_large") == 1


def test_method_rejection_is_not_counted(client):
    client.get("/callback")
    assert all(
        rejected(client, r) == 0
        for r in ("unsupported_media_type", "payload_too_large", "invalid_json", "schema_violation")
    )
