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
        old = {**rig.oxp.stored_by_key("state")[-1]}
        old["value"] = {**state_doc(2, "s1"), "schema_version": "belief-rogue-detector-state/v12"}
        rig.oxp.stored.append(old)
        rig.cache.discard("s1")  # a restarted instance holds nothing in memory
        outputs_before = len(rig.oxp.stored_by_key("output"))

        rig.oxp.events["s1"] = debate(["a", "b"], 3, session="s1")
        await rig.checker.run_round()

        request, state = rig.detector.calls[-1]
        assert request.n_rounds == 3 and state is None
        assert rig.oxp.stored_by_key("state")[-1]["value"]["schema_version"].endswith("/v13")
        assert len(rig.oxp.stored_by_key("output")) == outputs_before + 1
    finally:
        await rig.checker.aclose()
