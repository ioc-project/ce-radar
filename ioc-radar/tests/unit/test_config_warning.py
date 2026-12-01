#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import logging

from ioc_radar.config import Settings
from ioc_radar.main import log_startup


def settings(interval, timeout):
    return Settings(
        _env_file=None,
        scope_api_base_url="http://scope.test:8000",
        check_interval_seconds=interval,
        check_timeout_seconds=timeout,
    )


def test_timeout_longer_than_interval_is_accepted_with_one_warning(caplog):
    s = settings(interval=5, timeout=10)
    with caplog.at_level(logging.INFO, logger="ioc_radar"):
        log_startup(s)
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "timeout" in warnings[0].getMessage().lower()


def test_no_warning_when_timeout_fits_interval(caplog):
    with caplog.at_level(logging.INFO, logger="ioc_radar"):
        log_startup(settings(interval=30, timeout=10))
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


def test_startup_logs_effective_settings(caplog):
    with caplog.at_level(logging.INFO, logger="ioc_radar"):
        log_startup(settings(interval=30, timeout=10))
    text = caplog.text
    assert "http://scope.test:8000" in text and "30" in text


def test_startup_logs_build_version_and_commit(caplog, monkeypatch):
    monkeypatch.setenv("APP_VERSION", "1.2.3")
    monkeypatch.setenv("GIT_COMMIT", "abc123")
    with caplog.at_level(logging.INFO, logger="ioc_radar"):
        log_startup(settings(interval=30, timeout=10))
    assert "Build: version=1.2.3 commit=abc123" in caplog.text


def test_startup_build_is_unknown_outside_an_image(caplog, monkeypatch):
    monkeypatch.delenv("APP_VERSION", raising=False)
    monkeypatch.delenv("GIT_COMMIT", raising=False)
    with caplog.at_level(logging.INFO, logger="ioc_radar"):
        log_startup(settings(interval=30, timeout=10))
    assert "Build: version=unknown commit=unknown" in caplog.text
