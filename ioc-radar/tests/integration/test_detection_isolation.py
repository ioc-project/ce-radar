#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""One failing session never stops the others (specs/008, user story 4)."""

from tests.detection_fakes import debate
from tests.unit.test_collector import Rig


def failures(r: Rig, stage: str) -> str:
    return f'detection_failures_total{{stage="{stage}"}}'


async def test_a_trimmed_session_does_not_stop_a_healthy_one_and_is_reported_once():
    r = Rig(max_events_per_session=4)
    try:
        r.start("s1", "s2")
        r.scope.events["s1"] = debate(["a", "b"], 3, session="s1")  # 6 events > 4: trimmed
        r.scope.events["s2"] = debate(["a", "b"], 2, session="s2")
        summary = await r.checker.run_round()
        assert summary.outcome == "partial"
        assert r.detector.calls and all(c[0].session_id == "s2" for c in r.detector.calls)
        for key in ("input", "state", "output"):
            assert [b["metadata"]["session_id"] for b in r.scope.stored_by_kind(key)] == ["s2"]
        text = r.metrics.render().decode()
        assert failures(r, "mapping") + " 1.0" in text
        await r.checker.run_round()
        assert failures(r, "mapping") + " 1.0" in r.metrics.render().decode()  # counted once
    finally:
        await r.checker.aclose()


async def test_a_detector_failure_for_one_session_leaves_the_others_untouched():
    r = Rig()
    try:
        original = r.detector.detect

        def flaky(request, state=None):
            if request.session_id == "s1":
                raise RuntimeError("model unavailable")
            return original(request, state)

        r.detector.detect = flaky
        r.start("s1", "s2")
        r.scope.events["s1"] = debate(["a", "b"], 2, session="s1")
        r.scope.events["s2"] = debate(["a", "b"], 2, session="s2")
        summary = await r.checker.run_round()
        assert summary.outcome == "partial"
        assert [b["metadata"]["session_id"] for b in r.scope.stored_by_kind("output")] == ["s2"]
        assert [b["metadata"]["session_id"] for b in r.scope.stored_by_kind("state")] == ["s2"]
        assert failures(r, "detect") + " 1.0" in r.metrics.render().decode()
    finally:
        await r.checker.aclose()
