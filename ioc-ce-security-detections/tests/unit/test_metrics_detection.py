#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import pytest

from ioc_ce_security_detections.metrics import DETECTION_STAGES, STORE_KEYS, Metrics


def body(metrics: Metrics) -> str:
    return metrics.render().decode()


def test_series_exist_at_zero_before_any_run():
    text = body(Metrics())
    assert 'detector_runs_total{outcome="success"} 0.0' in text
    assert 'detector_runs_total{outcome="failure"} 0.0' in text
    for stage in DETECTION_STAGES:
        assert f'detection_failures_total{{stage="{stage}"}} 0.0' in text


def test_stages_are_the_documented_ones():
    assert DETECTION_STAGES == (
        "mapping",
        "state_read",
        "detect",
        "store_input",
        "store_state",
        "store_output",
        "history_read",
        "store_history",
    )


def test_a_run_and_a_failure_are_counted():
    metrics = Metrics()
    metrics.record_detector_run("success")
    metrics.record_detector_run("failure")
    metrics.record_detector_run("failure")
    metrics.record_detection_failure("mapping")
    text = body(metrics)
    assert 'detector_runs_total{outcome="success"} 1.0' in text
    assert 'detector_runs_total{outcome="failure"} 2.0' in text
    assert 'detection_failures_total{stage="mapping"} 1.0' in text


def test_unknown_labels_create_no_series():
    metrics = Metrics()
    metrics.record_detector_run("session-1234")
    metrics.record_detection_failure("session-1234")
    metrics.record_store(True, key="session-1234")
    assert "session-1234" not in body(metrics)


@pytest.mark.parametrize("key", STORE_KEYS)
def test_store_writes_are_labelled_by_key_and_outcome(key):
    metrics = Metrics()
    metrics.record_store(True, key=key)
    metrics.record_store(False, key=key)
    text = body(metrics)
    assert f'cognition_store_writes_total{{key="{key}",outcome="success"}} 1.0' in text
    assert f'cognition_store_writes_total{{key="{key}",outcome="failure"}} 1.0' in text


def test_the_store_key_defaults_to_output():
    metrics = Metrics()
    metrics.record_store(True)
    assert 'cognition_store_writes_total{key="output",outcome="success"} 1.0' in body(metrics)


def test_verdict_and_discard_series_exist_at_zero_with_fixed_labels():
    text = body(Metrics())
    for verdict in ("benign", "suspicious", "malicious"):
        assert f'detector_verdicts_total{{verdict="{verdict}"}} 0.0' in text
    for reason in ("protocol", "config"):
        assert f'detector_state_discards_total{{reason="{reason}"}} 0.0' in text


def test_verdicts_and_discards_are_counted_and_unknown_labels_are_ignored():
    metrics = Metrics()
    metrics.record_detector_verdict("malicious")
    metrics.record_detector_verdict("session-123")
    metrics.record_state_discard("protocol")
    metrics.record_state_discard("anything else")
    text = body(metrics)
    assert 'detector_verdicts_total{verdict="malicious"} 1.0' in text
    assert 'detector_state_discards_total{reason="protocol"} 1.0' in text
    assert "session-123" not in text and "anything else" not in text


def test_history_stages_and_kind_are_counted():
    metrics = Metrics()
    metrics.record_detection_failure("history_read")
    metrics.record_detection_failure("store_history")
    metrics.record_store(False, key="history")
    text = body(metrics)
    assert 'detection_failures_total{stage="history_read"} 1.0' in text
    assert 'detection_failures_total{stage="store_history"} 1.0' in text
    assert 'key="history",outcome="failure"' in text or 'outcome="failure",key="history"' in text
