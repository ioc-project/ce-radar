#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Sessions saved by the previous detector protocol start over, end to end (specs/009)."""

from tests.detection_fakes import PREVIOUS_NAMESPACE, debate, state_doc
from tests.unit.test_collector import Rig


async def test_a_saved_v13_state_is_discarded_and_the_session_is_detected_again():
    rig = Rig()
    try:
        rig.start("s1")
        rig.scope.events["s1"] = debate(["a", "b"], 2, session="s1")
        await rig.checker.run_round()
        # What the previous version left in the store: a state of the earlier envelope.
        (item,) = rig.scope.stored_by_kind("state")
        item["value"] = {**state_doc(2, "s1"), "schema_version": "belief-rogue-detector-state/v13"}
        rig.cache.discard("s1")  # a restarted instance holds nothing in memory
        # An item of the layout of earlier versions (base namespace, fixed key) must be ignored.
        legacy = rig.scope.stored_write(
            {
                "ce_id": item["ce_id"],
                "namespace": PREVIOUS_NAMESPACE,
                "key": "state",
                "value": state_doc(2, "s1"),
                "metadata": {"session_id": "s1"},
            }
        )
        outputs_before = len(rig.scope.writes_of("output"))

        rig.scope.events["s1"] = debate(["a", "b"], 3, session="s1")
        await rig.checker.run_round()

        # The earlier-protocol state is dropped: the session restarts from round 1.
        assert [c[0].round for c in rig.detector.calls[-3:]] == [1, 2, 3]
        assert rig.detector.calls[-3][1] is None
        (state,) = rig.scope.stored_by_kind("state")
        assert state["value"]["schema_version"].endswith("-state/v1")
        assert state["namespace"] == "ioc.ce.radar.state" and state["key"] == "s1"
        assert legacy in rig.scope.stored  # the old-layout item is left alone
        assert len(rig.scope.writes_of("output")) == outputs_before + 1
    finally:
        await rig.checker.aclose()
