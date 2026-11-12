#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
from datetime import UTC, datetime

from ioc_ce_security_detections.state import MAX_REASON_LENGTH, CheckResult, HealthState


def _result(success: bool, reason: str | None = None) -> CheckResult:
    return CheckResult(
        checked_at=datetime(2026, 10, 14, 12, 0, tzinfo=UTC),
        success=success,
        duration_seconds=0.1,
        reason=reason,
    )


def test_initial_state_is_unknown():
    state = HealthState()
    assert state.latest is None
    assert state.oxp_status == "unknown"


def test_success_is_reachable():
    state = HealthState()
    state.update(_result(True))
    assert state.oxp_status == "reachable"


def test_failure_is_unreachable():
    state = HealthState()
    state.update(_result(False, "HTTP 500"))
    assert state.oxp_status == "unreachable"
    assert state.latest is not None and state.latest.reason == "HTTP 500"


def test_update_replaces_latest():
    state = HealthState()
    state.update(_result(False, "HTTP 500"))
    state.update(_result(True))
    assert state.oxp_status == "reachable"
    assert state.latest is not None and state.latest.reason is None


def test_reason_is_truncated():
    result = _result(False, "x" * 1000)
    assert result.reason is not None
    assert len(result.reason) == MAX_REASON_LENGTH
