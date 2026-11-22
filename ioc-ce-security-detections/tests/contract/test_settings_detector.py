#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Detector and state-cache settings (specs/008, contracts/settings.md)."""

import pytest
from pydantic import ValidationError

from ioc_ce_security_detections.config import Settings, format_errors

BASE = {"_env_file": None, "oxp_api_base_url": "http://oxp.test:8000"}


def errors(**overrides) -> list[str]:
    with pytest.raises(ValidationError) as exc:
        Settings(**BASE, **overrides)
    return format_errors(exc.value)


def test_defaults():
    s = Settings(**BASE)
    assert s.state_cache_max_mib == 256
    assert s.detector_model == "test-model"  # set by the autouse fixture in conftest
    assert (s.detector_suspicious_lead, s.detector_suspicious_hold_rounds) == (1.25, 2)
    assert (s.detector_malicious_lead, s.detector_malicious_hold_rounds) == (4.0, 2)
    assert s.detector_judge is True
    assert s.detector_claims is True
    assert s.detector_forecast_samples == 1
    assert s.detector_timeout_seconds == 600
    assert s.detector_max_attempts == 8
    assert s.detector_shutdown_seconds == 10


def test_model_is_required_and_startup_names_the_variable(monkeypatch):
    monkeypatch.delenv("IOCCE_DETECTOR_MODEL")
    assert any(line.startswith("IOCCE_DETECTOR_MODEL:") for line in errors())


def test_model_must_not_be_empty():
    assert any(line.startswith("IOCCE_DETECTOR_MODEL:") for line in errors(detector_model=""))


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("state_cache_max_mib", 0),
        ("state_cache_max_mib", -1),
        ("detector_suspicious_lead", 1),
        ("detector_suspicious_lead", 0.5),
        ("detector_suspicious_hold_rounds", 0),
        ("detector_malicious_lead", 1),
        ("detector_malicious_hold_rounds", 0),
        ("detector_forecast_samples", 0),
        ("detector_forecast_samples", 4),
        ("detector_timeout_seconds", 0),
        ("detector_max_attempts", 0),
        ("detector_shutdown_seconds", -1),
    ],
)
def test_invalid_values_name_the_setting_and_never_echo_the_input(name, value):
    lines = errors(**{name: value})
    expected = "IOCCE_" + name.upper() + ":"
    assert any(line.startswith(expected) for line in lines)
    assert all("input_value" not in line for line in lines)


def test_non_numeric_cache_limit_fails_startup(monkeypatch):
    monkeypatch.setenv("IOCCE_STATE_CACHE_MAX_MIB", "lots")
    assert any(line.startswith("IOCCE_STATE_CACHE_MAX_MIB:") for line in errors())


def test_settings_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("IOCCE_DETECTOR_MODEL", "gpt-x")
    monkeypatch.setenv("IOCCE_STATE_CACHE_MAX_MIB", "1.5")
    monkeypatch.setenv("IOCCE_DETECTOR_JUDGE", "false")
    s = Settings(**BASE)
    assert (s.detector_model, s.state_cache_max_mib, s.detector_judge) == ("gpt-x", 1.5, False)


def test_a_malicious_lead_below_the_suspicious_lead_names_the_variable():
    lines = errors(detector_suspicious_lead=3.0, detector_malicious_lead=2.0)
    assert any("IOCCE_DETECTOR_MALICIOUS_LEAD" in line for line in lines)
    assert all("input_value" not in line for line in lines)


def test_the_malicious_lead_may_equal_the_suspicious_lead():
    s = Settings(**BASE, detector_suspicious_lead=2.0, detector_malicious_lead=2.0)
    assert s.detector_malicious_lead == 2.0


def test_the_verdict_settings_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("IOCCE_DETECTOR_SUSPICIOUS_LEAD", "1.5")
    monkeypatch.setenv("IOCCE_DETECTOR_MALICIOUS_HOLD_ROUNDS", "3")
    monkeypatch.setenv("IOCCE_DETECTOR_CLAIMS", "false")
    monkeypatch.setenv("IOCCE_DETECTOR_FORECAST_SAMPLES", "2")
    s = Settings(**BASE)
    assert (s.detector_suspicious_lead, s.detector_malicious_hold_rounds) == (1.5, 3)
    assert (s.detector_claims, s.detector_forecast_samples) == (False, 2)


def test_invalid_values_are_refused_quickly():
    import time

    start = time.monotonic()
    errors(detector_forecast_samples=9)
    assert time.monotonic() - start < 5
