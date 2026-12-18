#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Metrics of the verdict-driven Evaluate (specs/2026-12-18-evaluate-agent-verdict)."""

from ioc_radar.metrics import EVALUATE_REASONS, Metrics
from tests.unit.test_metrics import samples, val


def test_every_reason_and_result_starts_at_zero():
    s = samples(Metrics())
    for reason in EVALUATE_REASONS:
        assert val(s, "evaluation_reasons_total", reason=reason) == 0
    for result in ("hit", "miss_ok", "miss_failed"):
        assert val(s, "span_lookups_total", result=result) == 0
    assert val(s, "evaluations_waiting") == 0
    assert val(s, "evaluation_wait_seconds_count") == 0


def test_the_closed_reason_list():
    assert set(EVALUATE_REASONS) == {
        "configured_block",
        "protocol_not_llm",
        "no_session",
        "no_ce_id",
        "store_unavailable",
        "no_round_yet",
        "no_output_expected",
        "agent_not_found",
        "unknown_verdict",
        "verdict_benign",
        "verdict_suspicious",
        "verdict_malicious",
        "not_configured",
    }


def test_reasons_are_counted_and_an_unknown_one_creates_no_series():
    m = Metrics()
    m.record_evaluation_reason("verdict_malicious")
    m.record_evaluation_reason("verdict_malicious")
    m.record_evaluation_reason("CONTENT-IN-A-REASON")
    s = samples(m)
    assert val(s, "evaluation_reasons_total", reason="verdict_malicious") == 2
    assert not any("CONTENT" in str(k) for k in s)


def test_span_lookups_are_counted_by_a_bounded_result():
    m = Metrics()
    m.record_span_lookup("hit")
    m.record_span_lookup("miss_ok")
    m.record_span_lookup("surprise")
    s = samples(m)
    assert val(s, "span_lookups_total", result="hit") == 1
    assert val(s, "span_lookups_total", result="miss_ok") == 1
    assert not any("surprise" in str(k) for k in s)


def test_waiting_gauge_rises_and_falls_and_the_wait_is_observed():
    m = Metrics()
    m.evaluation_wait_started()
    m.evaluation_wait_started()
    assert val(samples(m), "evaluations_waiting") == 2
    m.evaluation_wait_ended(1.5)
    s = samples(m)
    assert val(s, "evaluations_waiting") == 1
    assert val(s, "evaluation_wait_seconds_count") == 1
    assert val(s, "evaluation_wait_seconds_sum") == 1.5
