#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""How a stored ``default`` and the startup settings combine (FR-004 to FR-007)."""

import logging

import pytest

from ioc_radar.config import Settings
from ioc_radar.store_config import DEFAULT_ENFORCEMENT, SERVER_FIELDS, ServerConfig, plan_default


def startup(**overrides) -> Settings:
    return Settings(_env_file=None, scope_api_base_url="http://scope.test:8000", **overrides)


def full(settings: Settings, **overrides) -> dict:
    """A complete stored ``default``: the nine tunables and the blocking rule."""
    return {
        **ServerConfig.from_settings(settings).model_dump(),
        "enforcement": DEFAULT_ENFORCEMENT,
        **overrides,
    }


def test_absent_default_is_written_from_the_startup_settings():
    settings = startup(check_interval_seconds=7)
    plan = plan_default(settings, found=False, value=None)
    assert plan.effective == settings
    assert plan.write == {
        **ServerConfig.from_settings(settings).model_dump(),
        "enforcement": {"block_verdicts": ["malicious"]},
    }
    assert plan.applied == ()


def test_a_stored_valid_value_wins_over_the_startup_value():
    settings = startup(check_interval_seconds=7)
    plan = plan_default(settings, found=True, value=full(settings, check_interval_seconds=3))
    assert plan.effective.check_interval_seconds == 3
    assert plan.write is None  # complete: left untouched
    assert "check_interval_seconds" in plan.applied


def test_every_stored_tunable_is_applied_over_the_environment():
    env = startup()
    stored = {name: getattr(env, name) for name in SERVER_FIELDS}
    stored.update(
        check_interval_seconds=1.5,
        check_timeout_seconds=1.0,
        max_events_per_session=11,
        max_ended_sessions=12,
        events_page_size=13,
        event_index_delay_seconds=0,
        running_session_max_age_seconds=14.5,
        mas_id_cache_size=15,
        state_cache_max_mib=16.5,
    )
    effective = plan_default(env, found=True, value=stored).effective
    assert {name: getattr(effective, name) for name in SERVER_FIELDS} == stored


def test_settings_outside_the_stored_set_are_never_touched():
    settings = startup(detector_model="m", log_level="debug")
    effective = plan_default(
        settings, found=True, value=full(settings, check_interval_seconds=3, detector_model="x")
    ).effective
    assert effective.detector_model == "m" and effective.log_level == "debug"
    assert effective.scope_api_base_url == settings.scope_api_base_url


def test_an_invalid_value_falls_back_and_the_item_is_not_rewritten(caplog):
    settings = startup(check_interval_seconds=7)
    stored = full(settings, check_interval_seconds=0, events_page_size=20)
    with caplog.at_level(logging.WARNING):
        plan = plan_default(settings, found=True, value=stored)
    assert plan.effective.check_interval_seconds == 7  # the startup value
    assert plan.effective.events_page_size == 20  # the valid one still applies
    assert plan.invalid == ("check_interval_seconds",)
    assert plan.write is None
    assert not caplog.records  # logging is the caller's job; the plan is pure


def test_a_missing_field_is_filled_and_the_item_completed():
    settings = startup(max_ended_sessions=9)
    stored = {"check_interval_seconds": 3, "unknown_key": "kept"}
    plan = plan_default(settings, found=True, value=stored)
    assert plan.effective.check_interval_seconds == 3
    assert plan.effective.max_ended_sessions == 9
    assert plan.write is not None
    assert plan.write["check_interval_seconds"] == 3
    assert plan.write["max_ended_sessions"] == 9
    assert plan.write["unknown_key"] == "kept"  # an operator's extra key is not dropped
    assert set(SERVER_FIELDS) <= set(plan.write)


def test_an_invalid_value_plus_a_missing_field_leaves_the_item_untouched():
    settings = startup()
    plan = plan_default(settings, found=True, value={"check_interval_seconds": -1})
    assert plan.invalid == ("check_interval_seconds",)
    assert plan.write is None


def test_a_value_that_is_not_an_object_is_ignored_and_not_overwritten():
    settings = startup(check_interval_seconds=7)
    plan = plan_default(settings, found=True, value=[1, 2])
    assert plan.effective == settings
    assert not plan.well_formed and plan.write is None


def test_extra_fields_are_ignored():
    settings = startup()
    plan = plan_default(settings, found=True, value=full(settings, detector_model="x"))
    assert plan.effective.detector_model == settings.detector_model
    assert plan.write is None


# The blocking rule in ``default`` (specs/2026-12-21-config-enforcement, US1).
def test_a_complete_default_without_a_rule_is_completed_with_the_starting_rule():
    settings = startup()
    stored = {**ServerConfig.from_settings(settings).model_dump(), "unknown_key": "kept"}
    plan = plan_default(settings, found=True, value=stored)
    assert plan.write == {**stored, "enforcement": {"block_verdicts": ["malicious"]}}
    assert plan.invalid == ()


def test_missing_tunables_and_a_missing_rule_are_completed_together():
    settings = startup(max_ended_sessions=9)
    plan = plan_default(settings, found=True, value={"check_interval_seconds": 3})
    assert plan.write is not None
    assert plan.write["max_ended_sessions"] == 9
    assert plan.write["enforcement"] == DEFAULT_ENFORCEMENT


@pytest.mark.parametrize(
    "rule", [{"block_verdicts": []}, {"block_verdicts": ["suspicious", "malicious"]}]
)
def test_a_stored_rule_is_never_changed(rule):
    settings = startup()
    plan = plan_default(settings, found=True, value=full(settings, enforcement=rule))
    assert plan.write is None
    assert plan.invalid == ()


def test_a_stored_rule_is_kept_when_missing_tunables_are_completed():
    settings = startup()
    rule = {"block_verdicts": []}
    plan = plan_default(
        settings, found=True, value={"check_interval_seconds": 3, "enforcement": rule}
    )
    assert plan.write is not None and plan.write["enforcement"] == rule


@pytest.mark.parametrize("missing", [False, True])
def test_an_unusable_rule_leaves_the_item_untouched(missing):
    settings = startup()
    stored = full(settings, enforcement={"block_verdicts": ["benign"]})
    if missing:
        del stored["max_ended_sessions"]
    plan = plan_default(settings, found=True, value=stored)
    assert plan.invalid == ("enforcement",)
    assert plan.write is None
    assert plan.effective == settings
    assert "enforcement" not in plan.applied
