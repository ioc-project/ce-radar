#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Detector construction, the retired-settings notice and the fail-fast package check."""

import logging
import sys
import types

import pytest

from ioc_radar.config import Settings
from ioc_radar.main import (
    DetectorPackageError,
    build_detector,
    warn_retired_settings,
)

BASE = {"_env_file": None, "scope_api_base_url": "http://scope.test:8000"}


def test_the_detector_gets_the_configured_rules():
    settings = Settings(
        **BASE,
        detector_suspicious_lead=1.5,
        detector_suspicious_hold_rounds=3,
        detector_malicious_lead=5.0,
        detector_malicious_hold_rounds=4,
        detector_claims=False,
        detector_forecast_samples=2,
        detector_judge=False,
    )
    config = build_detector(settings).config
    assert (config.suspicious.lead, config.suspicious.hold_rounds) == (1.5, 3)
    assert (config.malicious.lead, config.malicious.hold_rounds) == (5.0, 4)
    assert (config.claims, config.forecast_samples, config.judge) == (False, 2, False)


def test_an_older_package_that_rejects_the_settings_fails_naming_its_version(monkeypatch):
    class OldConfig:
        def __init__(self, **kwargs):
            raise ValueError("extra fields not permitted")

    old = types.ModuleType("ioc_radar.belief_rogue_detector.contracts.configuration")
    old.DetectorConfig = OldConfig
    old.SuspiciousRule = old.MaliciousRule = lambda **kwargs: None
    monkeypatch.setitem(sys.modules, "ioc_radar.belief_rogue_detector.contracts.configuration", old)
    with pytest.raises(DetectorPackageError) as exc:
        build_detector(Settings(**BASE))
    assert "belief-rogue-detector" in str(exc.value)
    assert "rebuild the image" in str(exc.value)


def test_an_older_package_without_the_rule_classes_fails_the_same_way(monkeypatch):
    old = types.ModuleType("ioc_radar.belief_rogue_detector.contracts.configuration")
    old.DetectorConfig = object  # no SuspiciousRule: the import itself fails
    monkeypatch.setitem(sys.modules, "ioc_radar.belief_rogue_detector.contracts.configuration", old)
    with pytest.raises(DetectorPackageError):
        build_detector(Settings(**BASE))


def test_retired_settings_are_named_and_never_valued(caplog):
    with caplog.at_level(logging.WARNING):
        warn_retired_settings({"IOCCE_DETECTOR_THRESHOLD": "0.9", "OTHER": "x"})
    assert "IOCCE_DETECTOR_THRESHOLD" in caplog.text
    assert "0.9" not in caplog.text


def test_no_notice_without_retired_settings(caplog):
    with caplog.at_level(logging.WARNING):
        warn_retired_settings({"IOCCE_DETECTOR_JUDGE": "true"})
    assert caplog.text == ""


def test_retired_settings_do_not_fail_the_configuration(monkeypatch):
    monkeypatch.setenv("IOCCE_DETECTOR_THRESHOLD", "0.9")
    monkeypatch.setenv("IOCCE_DETECTOR_DECISION_SCORE", "margin")
    monkeypatch.setenv("IOCCE_DETECTOR_DETECT_FROM_ROUND", "3")
    Settings(**BASE)
