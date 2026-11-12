#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import logging

from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.main import log_startup


def settings(interval, timeout):
    return Settings(
        _env_file=None,
        oxp_api_base_url="http://oxp.test:8000",
        check_interval_seconds=interval,
        check_timeout_seconds=timeout,
    )


def test_timeout_longer_than_interval_is_accepted_with_one_warning(caplog):
    s = settings(interval=5, timeout=10)
    with caplog.at_level(logging.INFO, logger="ioc_ce_security_detections"):
        log_startup(s)
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "timeout" in warnings[0].getMessage().lower()


def test_no_warning_when_timeout_fits_interval(caplog):
    with caplog.at_level(logging.INFO, logger="ioc_ce_security_detections"):
        log_startup(settings(interval=30, timeout=10))
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


def test_startup_logs_effective_settings(caplog):
    with caplog.at_level(logging.INFO, logger="ioc_ce_security_detections"):
        log_startup(settings(interval=30, timeout=10))
    text = caplog.text
    assert "http://oxp.test:8000" in text and "30" in text
