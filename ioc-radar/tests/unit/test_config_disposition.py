#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Settings of the verdict-driven Evaluate (specs/2026-12-18-evaluate-agent-verdict)."""

import pytest
from pydantic import ValidationError

from ioc_radar.config import Settings, format_errors

BASE = {"scope_api_base_url": "http://scope.test:8000", "detector_model": "m"}


def make(**overrides) -> Settings:
    return Settings(_env_file=None, **BASE, **overrides)


def errors(**overrides) -> list[str]:
    with pytest.raises(ValidationError) as exc:
        make(**overrides)
    return format_errors(exc.value)


def test_span_session_cache_size_from_the_environment(monkeypatch):
    monkeypatch.setenv("IOCCE_SPAN_SESSION_CACHE_SIZE", "5")
    assert make().span_session_cache_size == 5


@pytest.mark.parametrize("value", [0, -1])
def test_span_session_cache_size_must_be_positive(value):
    (line,) = errors(span_session_cache_size=value)
    assert line.startswith("IOCCE_SPAN_SESSION_CACHE_SIZE:")


def test_a_comma_separated_environment_value(monkeypatch):
    monkeypatch.setenv("IOCCE_ALWAYS_BLOCK_AGENTS", "agent-1, agent-2")
    assert make().always_block_agents == ["agent-1", "agent-2"]


def test_a_json_array_environment_value(monkeypatch):
    monkeypatch.setenv("IOCCE_ALWAYS_BLOCK_AGENTS", '["agent-1", "agent-2"]')
    assert make().always_block_agents == ["agent-1", "agent-2"]


def test_an_empty_environment_value_is_the_empty_list(monkeypatch):
    # docker compose passes an unset variable as an empty string.
    monkeypatch.setenv("IOCCE_ALWAYS_BLOCK_AGENTS", "")
    assert make().always_block_agents == []


def test_whitespace_is_trimmed_and_empties_and_duplicates_dropped():
    assert make(always_block_agents=[" a ", "", "b", "a", "  "]).always_block_agents == ["a", "b"]
    assert make(always_block_agents="a,,b , a,").always_block_agents == ["a", "b"]


def test_an_over_long_entry_is_rejected_without_echoing_it():
    (line,) = errors(always_block_agents=["x" * 257])
    assert line.startswith("IOCCE_ALWAYS_BLOCK_AGENTS:")
    assert "xxxx" not in line


def test_more_than_a_thousand_entries_are_rejected():
    (line,) = errors(always_block_agents=[f"a{i}" for i in range(1001)])
    assert line.startswith("IOCCE_ALWAYS_BLOCK_AGENTS:")
    assert len(make(always_block_agents=[f"a{i}" for i in range(1000)]).always_block_agents) == 1000


@pytest.mark.parametrize("value", [5, [1, 2], {"a": 1}])
def test_a_value_that_is_not_a_list_of_strings_is_rejected(value):
    assert errors(always_block_agents=value)[0].startswith("IOCCE_ALWAYS_BLOCK_AGENTS:")
