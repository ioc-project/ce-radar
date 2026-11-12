#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import pytest
from pydantic import ValidationError

from ioc_ce_security_detections.config import Settings, format_errors

BASE = {"_env_file": None, "oxp_api_base_url": "http://oxp.test:8000"}


def test_defaults():
    s = Settings(**BASE)
    assert s.max_events_per_session == 10_000
    assert s.max_ended_sessions == 1_000
    assert s.events_page_size == 500
    assert s.running_session_max_age_seconds == 86_400
    assert s.event_index_delay_seconds == 5


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("IOCCE_MAX_EVENTS_PER_SESSION", "50")
    monkeypatch.setenv("IOCCE_MAX_ENDED_SESSIONS", "7")
    monkeypatch.setenv("IOCCE_EVENTS_PAGE_SIZE", "1000")
    monkeypatch.setenv("IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS", "60.5")
    monkeypatch.setenv("IOCCE_EVENT_INDEX_DELAY_SECONDS", "2.5")
    s = Settings(**BASE)
    assert s.max_events_per_session == 50
    assert s.max_ended_sessions == 7
    assert s.events_page_size == 1000
    assert s.running_session_max_age_seconds == 60.5
    assert s.event_index_delay_seconds == 2.5


@pytest.mark.parametrize(
    ("name", "setting"),
    [
        ("max_events_per_session", "IOCCE_MAX_EVENTS_PER_SESSION"),
        ("max_ended_sessions", "IOCCE_MAX_ENDED_SESSIONS"),
        ("running_session_max_age_seconds", "IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS"),
    ],
)
@pytest.mark.parametrize("value", [0, -1])
def test_bounds_must_be_positive(name, setting, value):
    with pytest.raises(ValidationError) as exc:
        Settings(**BASE, **{name: value})
    (line,) = format_errors(exc.value)
    assert line.startswith(f"{setting}:")


@pytest.mark.parametrize("value", [0, 1, -5, 1001])
def test_page_size_must_be_within_the_oxp_limit(value):
    with pytest.raises(ValidationError) as exc:
        Settings(**BASE, events_page_size=value)
    (line,) = format_errors(exc.value)
    assert line.startswith("IOCCE_EVENTS_PAGE_SIZE:")


def test_error_line_does_not_echo_the_value(monkeypatch):
    monkeypatch.setenv("IOCCE_EVENTS_PAGE_SIZE", "98765")
    with pytest.raises(ValidationError) as exc:
        Settings(**BASE)
    assert "98765" not in "".join(format_errors(exc.value))


def test_no_new_setting_is_required():
    Settings(**BASE)


def test_index_delay_may_be_zero_but_not_negative():
    assert Settings(**BASE, event_index_delay_seconds=0).event_index_delay_seconds == 0
    with pytest.raises(ValidationError) as exc:
        Settings(**BASE, event_index_delay_seconds=-1)
    (line,) = format_errors(exc.value)
    assert line.startswith("IOCCE_EVENT_INDEX_DELAY_SECONDS:")
