#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""What start-up logs about the stored configuration: the nine numbers and field names only."""

import logging

from ioc_radar.config import Settings
from ioc_radar.main import log_stored_config
from ioc_radar.store_config import LoadResult


def settings(**overrides) -> Settings:
    return Settings(_env_file=None, scope_api_base_url="http://scope.test:8000", **overrides)


def test_a_stored_default_is_logged_with_the_effective_numbers(caplog):
    s = settings(check_interval_seconds=3)
    with caplog.at_level(logging.INFO):
        log_stored_config(s, LoadResult(s, "stored", None, ("check_interval_seconds",)))
    text = caplog.text
    assert "status=stored" in text and "from_store=check_interval_seconds" in text
    assert "check_interval_seconds=3" in text and "state_cache_max_mib=256" in text
    assert "scope.test" not in text and "detector_model" not in text


def test_an_unreachable_store_logs_one_warning_with_the_reason_only(caplog):
    s = settings()
    with caplog.at_level(logging.INFO):
        log_stored_config(s, LoadResult(s, "unreachable", "HTTP 503"))
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1 and "HTTP 503" in warnings[0].getMessage()


def test_a_stored_timeout_longer_than_the_interval_warns(caplog):
    s = settings(check_interval_seconds=5, check_timeout_seconds=10)
    with caplog.at_level(logging.INFO):
        log_stored_config(s, LoadResult(s, "stored"))
    assert any("longer than the collection interval" in r.getMessage() for r in caplog.records)
