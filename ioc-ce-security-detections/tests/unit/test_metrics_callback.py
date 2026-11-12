#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
from ioc_ce_security_detections.metrics import Metrics
from tests.unit.test_metrics import samples, val

REASONS = ["unsupported_media_type", "payload_too_large", "invalid_json", "schema_violation"]


def test_rejection_series_start_at_zero():
    s = samples(Metrics())
    for r in REASONS:
        assert val(s, "callback_rejected_total", reason=r) == 0
    assert not [k for k in s if k[0] == "callback_events_total"]


def test_events_counted_by_type():
    m = Metrics()
    m.record_event("tool.started")
    m.record_event("tool.started")
    m.record_event("llm.completed")
    s = samples(m)
    assert val(s, "callback_events_total", type="tool.started") == 2
    assert val(s, "callback_events_total", type="llm.completed") == 1


def test_rejections_counted_by_reason_only():
    m = Metrics()
    m.record_rejection("schema_violation")
    s = samples(m)
    assert val(s, "callback_rejected_total", reason="schema_violation") == 1
    assert not [k for k in s if k[0] == "callback_events_total"]
