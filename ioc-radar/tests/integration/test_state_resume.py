#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""A session continues from saved state after a restart (specs/008, user story 2)."""

from tests.detection_fakes import debate, state_doc
from tests.unit.test_collector import Rig


async def test_after_a_restart_the_state_is_read_once_from_the_store_and_used():
    first = Rig()
    try:
        first.start("s1")
        first.scope.events["s1"] = debate(["a", "b"], 2, session="s1")
        await first.checker.run_round()
        assert len(first.scope.stored_by_kind("state")) == 1
        reads_before = first.scope.reads_of("state")

        # A restart: new checker, empty cache and a fresh SessionStore, the same store and SCOPE.
        second = Rig(scope=first.scope)
        try:
            second.start("s1")
            first.scope.events["s1"] = debate(["a", "b"], 3, session="s1")  # round three arrived
            await second.checker.run_round()
            assert first.scope.reads_of("state") - reads_before == 1
            request, state = second.detector.calls[0]
            assert request.n_rounds == 3  # every round, re-collected from the beginning
            assert state == state_doc(2, "s1")
        finally:
            await second.checker.aclose()
    finally:
        await first.checker.aclose()
