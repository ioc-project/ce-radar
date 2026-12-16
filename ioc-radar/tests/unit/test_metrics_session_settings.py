#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""``session_settings_total{source,reason}``: fixed label sets, no ids as labels."""

import pytest
from prometheus_client import generate_latest

from ioc_radar.metrics import SESSION_SETTINGS_OUTCOMES, Metrics

NAME = "session_settings_total"


def value(metrics: Metrics, source: str, reason: str) -> float:
    return metrics.registry.get_sample_value(NAME, {"source": source, "reason": reason}) or 0.0


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        ("application", "item"),
        ("mixed", "invalid_value"),
        ("server", "no_application"),
        ("server", "no_ce_id"),
        ("server", "no_item"),
        ("server", "invalid_item"),
        ("server", "store_unreachable"),
    ],
)
def test_each_outcome_is_counted_once_per_call(source, reason):
    metrics = Metrics()
    metrics.record_session_settings(source, reason)
    metrics.record_session_settings(source, reason)
    assert value(metrics, source, reason) == 2


def test_an_unexpected_label_value_creates_no_series():
    metrics = Metrics()
    metrics.record_session_settings("application", "mas-123")
    metrics.record_session_settings("somewhere", "item")
    metrics.record_session_settings("server", "item")  # a pair that cannot happen
    text = generate_latest(metrics.registry).decode()
    assert "mas-123" not in text and "somewhere" not in text
    assert value(metrics, "server", "item") == 0


def test_the_set_of_outcomes_is_the_documented_one():
    assert SESSION_SETTINGS_OUTCOMES == {
        ("application", "item"),
        ("mixed", "invalid_value"),
        ("server", "no_application"),
        ("server", "no_ce_id"),
        ("server", "no_item"),
        ("server", "invalid_item"),
        ("server", "store_unreachable"),
    }
