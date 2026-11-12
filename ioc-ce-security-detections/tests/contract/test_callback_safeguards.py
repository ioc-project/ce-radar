#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import json

import pytest

from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.main import create_app
from tests.conftest import FIXTURES

VALID = (FIXTURES / "valid" / "tool.started.json").read_bytes()


@pytest.mark.parametrize("method", ["get", "put", "delete", "patch"])
def test_other_methods_get_405_with_allow(client, method):
    r = getattr(client, method)("/callback")
    assert r.status_code == 405
    assert r.headers["allow"] == "POST"


@pytest.mark.parametrize(
    "headers", [{"content-type": "text/plain"}, {"content-type": "application/xml"}, {}]
)
def test_non_json_content_type_gets_415(client, headers):
    r = client.post("/callback", content=VALID, headers=headers)
    assert r.status_code == 415
    assert r.json()["reason"] == "unsupported_media_type"


@pytest.mark.parametrize(
    "content_type",
    ["application/json; charset=utf-8", "application/cloudevents+json", "APPLICATION/JSON"],
)
def test_json_content_types_are_accepted(client, content_type):
    r = client.post("/callback", content=VALID, headers={"content-type": content_type})
    assert r.status_code == 200


@pytest.fixture
def small_client(state, validator):
    from fastapi.testclient import TestClient

    settings = Settings(_env_file=None, oxp_api_base_url="http://oxp.test", max_body_bytes=200)
    with TestClient(create_app(settings, state, run_checker=False, validator=validator)) as c:
        yield c


def test_declared_oversize_gets_413(small_client):
    r = small_client.post(
        "/callback", content=b"x" * 201, headers={"content-type": "application/json"}
    )
    assert r.status_code == 413
    assert r.json()["reason"] == "payload_too_large"


def test_body_exactly_at_limit_is_not_refused_for_size(small_client):
    r = small_client.post(
        "/callback", content=b" " * 200, headers={"content-type": "application/json"}
    )
    assert r.status_code == 400  # empty-ish JSON, but not 413


def test_streamed_oversize_gets_413(small_client):
    def body():
        for _ in range(100):
            yield b"x" * 100

    r = small_client.post("/callback", content=body(), headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_default_limit_is_one_mib(settings):
    assert settings.max_body_bytes == 1_048_576
    json.loads(VALID)
