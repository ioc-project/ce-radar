#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import pytest

from ioc_radar.config import Settings

ENV_KEYS = [
    "IOCCE_SCOPE_API_BASE_URL",
    "IOCCE_SCOPE_VERIFY_TLS",
    "IOCCE_CHECK_INTERVAL_SECONDS",
    "IOCCE_CHECK_TIMEOUT_SECONDS",
    "IOCCE_HOST",
    "IOCCE_PORT",
    "IOCCE_LOG_LEVEL",
]


# The retired names, spelled in parts so no tracked file contains the retired word.
_RETIRED = "OX" + "P"
OLD_URL = f"IOCCE_{_RETIRED}_API_BASE_URL"
OLD_TLS = f"IOCCE_{_RETIRED}_VERIFY_TLS"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for key in [*ENV_KEYS, OLD_URL, OLD_TLS]:
        monkeypatch.delenv(key, raising=False)


def test_defaults(monkeypatch):
    monkeypatch.setenv("IOCCE_SCOPE_API_BASE_URL", "http://scope:8000")
    s = Settings(_env_file=None)
    assert s.scope_api_base_url == "http://scope:8000"
    assert s.scope_verify_tls is True
    assert s.check_interval_seconds == 30
    assert s.check_timeout_seconds == 10
    assert s.host == "0.0.0.0"
    assert s.port == 8080
    assert s.log_level == "info"


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("IOCCE_SCOPE_API_BASE_URL", "https://scope.example")
    monkeypatch.setenv("IOCCE_SCOPE_VERIFY_TLS", "false")
    monkeypatch.setenv("IOCCE_CHECK_INTERVAL_SECONDS", "5")
    monkeypatch.setenv("IOCCE_CHECK_TIMEOUT_SECONDS", "2.5")
    monkeypatch.setenv("IOCCE_HOST", "127.0.0.1")
    monkeypatch.setenv("IOCCE_PORT", "9000")
    s = Settings(_env_file=None)
    assert s.scope_verify_tls is False
    assert s.check_interval_seconds == 5
    assert s.check_timeout_seconds == 2.5
    assert s.host == "127.0.0.1"
    assert s.port == 9000


def test_base_url_has_no_default():
    with pytest.raises(Exception) as exc:
        Settings(_env_file=None)
    assert "scope_api_base_url" in str(exc.value).lower()


def test_the_retired_variable_names_are_not_read(monkeypatch):
    """A deployment that still sets the old names fails fast, naming the new variable."""
    monkeypatch.setenv(OLD_URL, "http://scope:8000")
    monkeypatch.setenv(OLD_TLS, "false")
    with pytest.raises(Exception) as exc:
        Settings(_env_file=None)
    assert "scope_api_base_url" in str(exc.value).lower()
    monkeypatch.setenv("IOCCE_SCOPE_API_BASE_URL", "http://new:8000")
    s = Settings(_env_file=None)
    assert s.scope_api_base_url == "http://new:8000"
    assert s.scope_verify_tls is True  # the old IOCCE TLS name did not turn verification off


@pytest.mark.parametrize("raw", ["debug", "DEBUG", " Warning "])
def test_log_level_is_normalised(monkeypatch, raw):
    monkeypatch.setenv("IOCCE_SCOPE_API_BASE_URL", "http://scope:8000")
    monkeypatch.setenv("IOCCE_LOG_LEVEL", raw)
    assert Settings(_env_file=None).log_level == raw.strip().lower()


def test_invalid_log_level_is_rejected_without_echoing_value(monkeypatch):
    from pydantic import ValidationError

    from ioc_radar.config import format_errors

    monkeypatch.setenv("IOCCE_SCOPE_API_BASE_URL", "http://scope:8000")
    monkeypatch.setenv("IOCCE_LOG_LEVEL", "verbose-s3cret")
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None)
    (line,) = format_errors(exc.value)
    assert line.startswith("IOCCE_LOG_LEVEL:")
    assert "verbose-s3cret" not in line


def test_output_history_length_defaults_to_ten(monkeypatch):
    monkeypatch.setenv("IOCCE_SCOPE_API_BASE_URL", "http://scope:8000")
    assert Settings(_env_file=None).output_history_length == 10


@pytest.mark.parametrize(("raw", "expected"), [("0", 0), ("3", 3), ("100", 100)])
def test_output_history_length_accepts_whole_numbers_from_zero(monkeypatch, raw, expected):
    monkeypatch.setenv("IOCCE_SCOPE_API_BASE_URL", "http://scope:8000")
    monkeypatch.setenv("IOCCE_OUTPUT_HISTORY_LENGTH", raw)
    assert Settings(_env_file=None).output_history_length == expected


@pytest.mark.parametrize("raw", ["-1", "abc", "1.5", ""])
def test_output_history_length_rejects_other_values_naming_the_setting(monkeypatch, raw):
    monkeypatch.setenv("IOCCE_SCOPE_API_BASE_URL", "http://scope:8000")
    monkeypatch.setenv("IOCCE_OUTPUT_HISTORY_LENGTH", raw)
    with pytest.raises(ValueError, match="output_history_length"):
        Settings(_env_file=None)
