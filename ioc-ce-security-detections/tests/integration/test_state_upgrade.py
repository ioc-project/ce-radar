#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Sessions saved by the previous detector protocol start over, end to end (specs/009)."""

from tests.detection_fakes import debate, state_doc
from tests.unit.test_collector import Rig


async def test_a_saved_v12_state_is_discarded_and_the_session_is_detected_again():
    rig = Rig()
    try:
        rig.start("s1")
        rig.oxp.events["s1"] = debate(["a", "b"], 2, session="s1")
        await rig.checker.run_round()
        # What the previous version left in the store: a state of the earlier envelope.
        (item,) = rig.oxp.stored_by_kind("state")
        item["value"] = {**state_doc(2, "s1"), "schema_version": "belief-rogue-detector-state/v12"}
        rig.cache.discard("s1")  # a restarted instance holds nothing in memory
        # An item of the layout of earlier versions (base namespace, fixed key) must be ignored.
        legacy = rig.oxp.stored_write(
            {
                "ce_id": item["ce_id"],
                "namespace": "ioc.ce.security-detections",
                "key": "state",
                "value": state_doc(2, "s1"),
                "metadata": {"session_id": "s1"},
            }
        )
        outputs_before = len(rig.oxp.writes_of("output"))

        rig.oxp.events["s1"] = debate(["a", "b"], 3, session="s1")
        await rig.checker.run_round()

        request, state = rig.detector.calls[-1]
        assert request.n_rounds == 3 and state is None
        (state,) = rig.oxp.stored_by_kind("state")
        assert state["value"]["schema_version"].endswith("/v13")
        assert state["namespace"] == "ioc.ce.security-detections.state" and state["key"] == "s1"
        assert legacy in rig.oxp.stored  # the old-layout item is left alone
        assert len(rig.oxp.writes_of("output")) == outputs_before + 1
    finally:
        await rig.checker.aclose()
