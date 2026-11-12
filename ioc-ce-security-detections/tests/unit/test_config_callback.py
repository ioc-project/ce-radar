#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import pytest
from pydantic import ValidationError

from ioc_ce_security_detections.config import Settings, format_errors

BASE = {"_env_file": None, "oxp_api_base_url": "http://oxp.test:8000"}


def test_defaults():
    s = Settings(**BASE)
    assert s.callback_path == "/callback"
    assert s.max_body_bytes == 1_048_576
    assert s.event_schema_path.endswith("realtime-client-event.schema.json")


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("IOCCE_CALLBACK_PATH", "/hook")
    monkeypatch.setenv("IOCCE_MAX_BODY_BYTES", "2048")
    monkeypatch.setenv("IOCCE_EVENT_SCHEMA_PATH", "/tmp/x.json")
    s = Settings(**BASE)
    assert s.callback_path == "/hook"
    assert s.max_body_bytes == 2048
    assert s.event_schema_path == "/tmp/x.json"


@pytest.mark.parametrize("value", [0, -1])
def test_max_body_bytes_must_be_positive(value):
    with pytest.raises(ValidationError) as exc:
        Settings(**BASE, max_body_bytes=value)
    assert format_errors(exc.value)[0].startswith("IOCCE_MAX_BODY_BYTES:")


@pytest.mark.parametrize("value", ["callback", "", "/health", "/metrics", "/health/"])
def test_callback_path_rejected(value):
    with pytest.raises(ValidationError) as exc:
        Settings(**BASE, callback_path=value)
    (line,) = format_errors(exc.value)
    assert line.startswith("IOCCE_CALLBACK_PATH:")
    assert value not in line.split(":", 1)[1] or value == ""
