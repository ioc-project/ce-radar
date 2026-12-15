#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Settings and readiness of the experiment HTTP service."""

from __future__ import annotations

from pathlib import Path

import pytest

from experiment_service.settings import Settings, readiness

_GOOD = {
    "EXPERIMENT_SERVICE_TOKEN": "tok",
    "OPENAI_API_KEY": "key-value-secret",
    "OPENAI_BASE_URL": "https://gateway.example.test/v1",
}


def _settings(tmp_path: Path, **env: str) -> Settings:
    base = {
        "EXPERIMENT_SERVICE_STATE_DIR": str(tmp_path / "state"),
        "EXPERIMENT_OUTPUT_DIR": str(tmp_path / "output"),
    }
    return Settings.from_env({**_GOOD, **base, **env})


def test_defaults():
    s = Settings.from_env({})
    assert (s.host, s.port, s.history) == ("0.0.0.0", 8000, 20)
    assert s.artifact_max_bytes == 512 * 1024 * 1024
    assert s.token == ""
    assert s.cancel_sigint_wait == 10 and s.cancel_sigterm_wait == 5


def test_parses_numbers():
    s = Settings.from_env(
        {
            "EXPERIMENT_SERVICE_PORT": "9001",
            "EXPERIMENT_SERVICE_HISTORY": "3",
            "EXPERIMENT_ARTIFACT_MAX_MIB": "2",
        }
    )
    assert (s.port, s.history, s.artifact_max_bytes) == (9001, 3, 2 * 1024 * 1024)


@pytest.mark.parametrize(
    "name,value",
    [
        ("EXPERIMENT_SERVICE_PORT", "abc"),
        ("EXPERIMENT_SERVICE_PORT", "0"),
        ("EXPERIMENT_SERVICE_PORT", "70000"),
        ("EXPERIMENT_SERVICE_HISTORY", "0"),
        ("EXPERIMENT_ARTIFACT_MAX_MIB", "-1"),
    ],
)
def test_invalid_numbers_are_rejected(name, value):
    with pytest.raises(ValueError, match=name):
        Settings.from_env({name: value})


def test_ready_when_complete(tmp_path):
    ok, reason = readiness(_settings(tmp_path), experiment_count=3)
    assert ok is True and reason is None


def test_missing_items_are_named_never_valued(tmp_path):
    s = _settings(tmp_path, EXPERIMENT_SERVICE_TOKEN="", OPENAI_API_KEY="", OPENAI_BASE_URL="")
    ok, reason = readiness(s, experiment_count=0)
    assert ok is False and reason is not None
    for name in (
        "EXPERIMENT_SERVICE_TOKEN",
        "OPENAI_API_KEY",
        "OPENAI_BASE_URL",
        "no experiments",
    ):
        assert name in reason


def test_values_never_appear_in_the_reason(tmp_path):
    s = _settings(tmp_path, EXPERIMENT_SERVICE_TOKEN="")
    _, reason = readiness(s, experiment_count=1)
    assert "key-value-secret" not in (reason or "") and "gateway.example" not in (reason or "")


def test_unwritable_directory_is_named(tmp_path):
    blocker = tmp_path / "state"
    blocker.write_text("a file, not a folder")
    ok, reason = readiness(_settings(tmp_path), experiment_count=1)
    assert ok is False and "state directory" in (reason or "")
