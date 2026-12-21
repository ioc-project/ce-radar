#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The stored configuration models: which tunables may be stored and which values are usable
(specs/2026-12-15-cognition-store-config, FR-002, FR-007, FR-008, FR-013)."""

import pytest

from ioc_radar.config import Settings
from ioc_radar.store_config import (
    APPLICATION_FIELDS,
    DEFAULT_ENFORCEMENT,
    SERVER_FIELDS,
    ApplicationConfig,
    ServerConfig,
    parse_enforcement,
    parse_stored,
)

NINE = {
    "check_interval_seconds",
    "check_timeout_seconds",
    "max_events_per_session",
    "max_ended_sessions",
    "events_page_size",
    "event_index_delay_seconds",
    "running_session_max_age_seconds",
    "mas_id_cache_size",
    "state_cache_max_mib",
}
SEVEN = NINE - {"mas_id_cache_size", "state_cache_max_mib"}


def test_the_models_hold_exactly_the_listed_tunables():
    assert set(ServerConfig.model_fields) == NINE == set(SERVER_FIELDS)
    assert set(ApplicationConfig.model_fields) == SEVEN == set(APPLICATION_FIELDS)


def test_every_stored_tunable_is_a_setting():
    assert NINE <= set(Settings.model_fields)


def test_the_models_are_built_from_settings_values():
    settings = Settings(_env_file=None, scope_api_base_url="http://scope.test:8000")
    full = ServerConfig.from_settings(settings).model_dump()
    assert set(full) == NINE
    assert all(full[name] == getattr(settings, name) for name in NINE)
    assert ApplicationConfig.from_settings(settings).model_dump() == {k: full[k] for k in SEVEN}


def test_a_complete_valid_item_is_usable_as_is():
    settings = Settings(_env_file=None, scope_api_base_url="http://scope.test:8000")
    stored = parse_stored(ServerConfig.from_settings(settings).model_dump(), SERVER_FIELDS)
    assert stored.well_formed and not stored.invalid and not stored.missing
    assert set(stored.valid) == NINE


def test_extra_fields_are_ignored():
    stored = parse_stored({"check_interval_seconds": 5, "detector_model": "x"}, SERVER_FIELDS)
    assert stored.valid == {"check_interval_seconds": 5}
    assert "detector_model" not in stored.missing and not stored.invalid


def test_missing_fields_are_reported_in_field_order():
    stored = parse_stored({"check_interval_seconds": 5}, SERVER_FIELDS)
    assert stored.missing == tuple(f for f in SERVER_FIELDS if f != "check_interval_seconds")


@pytest.mark.parametrize(
    ("name", "bad"),
    [
        ("check_interval_seconds", 0),
        ("check_timeout_seconds", -1),
        ("max_events_per_session", 0),
        ("max_ended_sessions", 1.5),
        ("events_page_size", 1),
        ("events_page_size", 1001),
        ("event_index_delay_seconds", -0.1),
        ("running_session_max_age_seconds", 0),
        ("mas_id_cache_size", 0),
        ("state_cache_max_mib", 0),
        ("check_interval_seconds", True),
        ("check_interval_seconds", "30"),
        ("check_interval_seconds", None),
        ("check_interval_seconds", float("nan")),
    ],
)
def test_a_value_the_setting_would_reject_is_invalid(name, bad):
    stored = parse_stored({name: bad}, SERVER_FIELDS)
    assert name in stored.invalid
    assert name not in stored.valid


@pytest.mark.parametrize(
    ("name", "good"),
    [
        ("events_page_size", 2),
        ("events_page_size", 1000),
        ("event_index_delay_seconds", 0),
        ("check_interval_seconds", 5),
        ("mas_id_cache_size", 1),
    ],
)
def test_boundary_values_the_setting_accepts_are_valid(name, good):
    assert parse_stored({name: good}, SERVER_FIELDS).valid == {name: good}


def test_one_bad_field_does_not_discard_the_others():
    stored = parse_stored({"check_interval_seconds": 0, "events_page_size": 10}, SERVER_FIELDS)
    assert stored.valid == {"events_page_size": 10}
    assert stored.invalid == ("check_interval_seconds",)


@pytest.mark.parametrize("value", [None, [], "x", 3, [{"a": 1}]])
def test_a_value_that_is_not_an_object_is_not_well_formed(value):
    stored = parse_stored(value, SERVER_FIELDS)
    assert not stored.well_formed and not stored.valid


def test_application_fields_do_not_include_the_cache_sizes():
    stored = parse_stored({"mas_id_cache_size": 5, "events_page_size": 10}, APPLICATION_FIELDS)
    assert stored.valid == {"events_page_size": 10}


# The blocking rule kept next to the tunables (specs/2026-12-21-config-enforcement, FR-002, FR-005).
@pytest.mark.parametrize(
    "rule",
    [
        {"block_verdicts": []},
        {"block_verdicts": ["malicious"]},
        {"block_verdicts": ["suspicious", "malicious"]},
        {"block_verdicts": ["malicious", "suspicious"]},
    ],
)
def test_a_valid_blocking_rule_is_usable(rule):
    assert parse_enforcement({"enforcement": rule}) == ("valid", rule)


@pytest.mark.parametrize("value", [{}, {"check_interval_seconds": 3}, None, [1]])
def test_no_blocking_rule_is_absent(value):
    assert parse_enforcement(value) == ("absent", None)


@pytest.mark.parametrize(
    "rule",
    [
        None,
        "malicious",
        ["malicious"],
        {},
        {"block_verdicts": "malicious"},
        {"block_verdicts": ["benign"]},
        {"block_verdicts": [1]},
        {"block_verdicts": ["malicious", "malicious"]},
        {"block_verdicts": ["malicious"], "note": "x"},
    ],
)
def test_an_unusable_blocking_rule_is_invalid(rule):
    assert parse_enforcement({"enforcement": rule}) == ("invalid", None)


def test_the_starting_rule_blocks_malicious_only():
    assert DEFAULT_ENFORCEMENT == {"block_verdicts": ["malicious"]}
