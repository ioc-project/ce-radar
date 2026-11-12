#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import json

import pytest
from fastapi.testclient import TestClient

from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.main import create_app

JSON = {"content-type": "application/json"}


def client(**overrides) -> TestClient:
    settings = Settings(_env_file=None, oxp_api_base_url="http://oxp.test:8000", **overrides)
    return TestClient(create_app(settings, run_checker=False))


def test_valid_body_is_acknowledged():
    body = {"event_type": "mas.updated", "mas_id": "m1", "timestamp": "2026-11-11T10:00:00Z"}
    r = client().post("/notification", content=json.dumps(body), headers=JSON)
    assert r.status_code == 200
    assert r.json() == {"status": "received"}


def test_no_cfn_url_still_acknowledges():
    r = client().post("/notification", json={"event_type": "x", "mas_id": "m1"})
    assert r.status_code == 200


def test_non_json_content_type_is_415():
    r = client().post("/notification", content=b"{}", headers={"content-type": "text/plain"})
    assert r.status_code == 415
    assert r.json()["reason"] == "unsupported_media_type"


def test_oversize_body_is_413():
    r = client(max_body_bytes=64).post(
        "/notification", content=json.dumps({"mas_id": "m" * 200}), headers=JSON
    )
    assert r.status_code == 413
    assert r.json()["reason"] == "payload_too_large"


@pytest.mark.parametrize("content", [b"", b"not json", b"[1]", b'"text"', b"\xff\xfe"])
def test_empty_invalid_or_non_object_bodies_are_400(content):
    r = client().post("/notification", content=content, headers=JSON)
    assert r.status_code == 400
    assert r.json()["reason"] == "invalid_json"


@pytest.mark.parametrize("mas_id", [None, 7, ["m"], {"a": 1}])
def test_non_string_mas_id_is_accepted(mas_id):
    r = client().post("/notification", json={"event_type": "x", "mas_id": mas_id})
    assert r.status_code == 200


def test_get_is_not_allowed():
    assert client().get("/notification").status_code == 405


def test_route_is_absent_when_notifications_are_disabled():
    r = client(enable_notifications=False).post("/notification", json={})
    assert r.status_code == 404


def test_custom_path_is_honoured():
    c = client(notification_path="/hook")
    assert c.post("/hook", json={"mas_id": "m"}).status_code == 200
    assert c.post("/notification", json={"mas_id": "m"}).status_code == 404


def test_rejections_do_not_touch_the_callback_metrics():
    c = client()
    c.post("/notification", content=b"nope", headers=JSON)
    metrics = c.get("/metrics").text
    assert 'callback_rejected_total{reason="invalid_json"} 0.0' in metrics
