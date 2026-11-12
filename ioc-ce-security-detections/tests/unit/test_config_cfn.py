#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
from importlib import metadata
from uuid import UUID

import pytest
from pydantic import ValidationError

from ioc_ce_security_detections import config
from ioc_ce_security_detections.config import CE_TYPE, Settings, format_errors

BASE = {"_env_file": None, "oxp_api_base_url": "http://oxp.test:8000"}


def errors(**overrides) -> list[str]:
    with pytest.raises(ValidationError) as exc:
        Settings(**BASE, **overrides)
    return format_errors(exc.value)


def test_defaults():
    s = Settings(**BASE)
    assert s.cfn_url is None
    assert s.cfn_timeout_seconds == 10
    assert s.cfn_retry_interval_seconds == 30
    assert s.cfn_retry_max_attempts == 10
    assert s.grpc_port == 50051
    assert s.ce_host == "localhost"
    assert s.ce_name == "ioc-ce-security-detections"
    assert s.ce_version == metadata.version("ioc-ce-security-detections")
    assert s.evaluate_decision == "allow"
    assert s.enable_notifications is True
    assert s.notification_path == "/notification"
    assert s.default_ce_id == UUID("bbb8abd7-982b-4d07-908d-bc0204930d30")


def test_ce_type_is_a_constant_and_not_configurable(monkeypatch):
    monkeypatch.setenv("IOCCE_CE_TYPE", "CASA")
    s = Settings(**BASE)
    assert CE_TYPE == "DETECTIVE"
    assert not hasattr(s, "ce_type")


def test_version_falls_back_when_metadata_is_missing(monkeypatch):
    def missing(_: str) -> str:
        raise metadata.PackageNotFoundError

    monkeypatch.setattr(config.metadata, "version", missing)
    assert Settings(**BASE).ce_version == "0.0.0"


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("IOCCE_CFN_URL", "http://cfn.test:9002/")
    monkeypatch.setenv("IOCCE_GRPC_PORT", "6000")
    monkeypatch.setenv("IOCCE_CE_HOST", "ce.test")
    monkeypatch.setenv("IOCCE_EVALUATE_DECISION", " DENY ")
    monkeypatch.setenv("IOCCE_ENABLE_NOTIFICATIONS", "false")
    monkeypatch.setenv("IOCCE_NOTIFICATION_PATH", "/hook")
    s = Settings(**BASE)
    assert s.cfn_url == "http://cfn.test:9002"
    assert s.grpc_port == 6000
    assert s.ce_host == "ce.test"
    assert s.evaluate_decision == "deny"
    assert s.enable_notifications is False
    assert s.notification_path == "/hook"


@pytest.mark.parametrize("value", ["maybe", "", "modify"])
def test_evaluate_decision_accepts_only_allow_or_deny(value):
    (line,) = errors(evaluate_decision=value)
    assert line.startswith("IOCCE_EVALUATE_DECISION:")
    assert value not in line.split(":", 1)[1] or value == ""


@pytest.mark.parametrize(
    "value",
    [
        "ftp://cfn.test",
        "cfn.test",
        "http://user:secret@cfn.test",
        "http://cfn.test?token=secret",
        "http://cfn.test#secret",
        "http://cfn.test:99999",
    ],
)
def test_cfn_url_rejected_without_echoing_the_value(value):
    (line,) = errors(cfn_url=value)
    assert line.startswith("IOCCE_CFN_URL:")
    assert "secret" not in line


@pytest.mark.parametrize("name", ["cfn_timeout_seconds", "cfn_retry_interval_seconds"])
@pytest.mark.parametrize("value", [0, -1])
def test_timeout_and_interval_must_be_positive(name, value):
    (line,) = errors(**{name: value})
    assert line.startswith(f"IOCCE_{name.upper()}:")


def test_retry_attempts_may_be_zero_but_not_negative():
    assert Settings(**BASE, cfn_retry_max_attempts=0).cfn_retry_max_attempts == 0
    (line,) = errors(cfn_retry_max_attempts=-1)
    assert line.startswith("IOCCE_CFN_RETRY_MAX_ATTEMPTS:")


@pytest.mark.parametrize("name", ["ce_name", "ce_version", "ce_host"])
def test_empty_identity_values_rejected(name):
    (line,) = errors(**{name: ""})
    assert line.startswith(f"IOCCE_{name.upper()}:")


def test_default_ce_id_must_be_a_uuid():
    (line,) = errors(default_ce_id="not-a-uuid")
    assert line.startswith("IOCCE_DEFAULT_CE_ID:")


@pytest.mark.parametrize("value", [0, 65536])
def test_grpc_port_range(value):
    (line,) = errors(grpc_port=value)
    assert line.startswith("IOCCE_GRPC_PORT:")


def test_grpc_port_must_differ_from_http_port():
    (line,) = errors(port=7000, grpc_port=7000)
    assert "IOCCE_GRPC_PORT" in line and "IOCCE_PORT" in line


@pytest.mark.parametrize("value", ["notification", "", "/health", "/metrics", "/health/"])
def test_notification_path_rejected(value):
    (line,) = errors(notification_path=value)
    assert line.startswith("IOCCE_NOTIFICATION_PATH:")


def test_notification_path_may_not_equal_callback_path():
    (line,) = errors(callback_path="/same", notification_path="/same")
    assert "IOCCE_NOTIFICATION_PATH" in line and "IOCCE_CALLBACK_PATH" in line


def test_callback_path_may_not_equal_the_default_notification_path():
    (line,) = errors(callback_path="/notification")
    assert "IOCCE_NOTIFICATION_PATH" in line and "IOCCE_CALLBACK_PATH" in line


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_cfn_url_means_unset(value, monkeypatch):
    # docker compose passes an unset ${IOCCE_CFN_URL:-} as an empty string.
    monkeypatch.setenv("IOCCE_CFN_URL", value)
    assert Settings(**BASE).cfn_url is None
