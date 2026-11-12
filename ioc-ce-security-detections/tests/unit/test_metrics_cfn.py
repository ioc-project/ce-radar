#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
from ioc_ce_security_detections.metrics import Metrics
from tests.unit.test_metrics import samples, val


def test_series_start_at_zero_with_bounded_labels():
    s = samples(Metrics())
    for outcome in ("allow", "deny"):
        assert val(s, "evaluate_decisions_total", outcome=outcome) == 0
    assert val(s, "notifications_total") == 0


def test_evaluations_counted_by_outcome():
    m = Metrics()
    m.record_evaluation("allow")
    m.record_evaluation("allow")
    m.record_evaluation("deny")
    s = samples(m)
    assert val(s, "evaluate_decisions_total", outcome="allow") == 2
    assert val(s, "evaluate_decisions_total", outcome="deny") == 1


def test_unknown_outcome_does_not_create_a_series():
    m = Metrics()
    m.record_evaluation("surprise")
    s = samples(m)
    assert not [k for k in s if ("outcome", "surprise") in k[1]]
    assert val(s, "evaluate_decisions_total", outcome="allow") == 0


def test_notifications_counted():
    m = Metrics()
    m.record_notification()
    m.record_notification()
    assert val(samples(m), "notifications_total") == 2
