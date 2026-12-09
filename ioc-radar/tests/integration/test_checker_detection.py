#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The collection loop drives the detector (specs/008, user story 1)."""

from ioc_radar.sessions import COMPLETED
from tests.detection_fakes import debate
from tests.unit.test_collector import Rig


async def test_a_running_session_whose_events_complete_rounds_triggers_one_run():
    r = Rig()
    try:
        r.start("s1")
        r.scope.events["s1"] = debate(["a", "b"], 2, session="s1")
        await r.checker.run_round()
        assert [c[0].round for c in r.detector.calls] == [1, 2]  # one call per round
        assert r.detector.calls[0][1] is None
        assert len(r.scope.stored_by_kind("output")) == 1
    finally:
        await r.checker.aclose()


async def test_a_pass_with_no_new_events_triggers_no_run():
    r = Rig()
    try:
        r.start("s1")
        r.scope.events["s1"] = debate(["a", "b"], 2, session="s1")
        await r.checker.run_round()
        await r.checker.run_round()
        await r.checker.run_round()
        assert len(r.detector.calls) == 2  # rounds 1 and 2, in the first pass only
    finally:
        await r.checker.aclose()


async def test_a_later_round_resends_the_last_observed_round_and_adds_the_new_one():
    r = Rig()
    try:
        r.start("s1")
        r.scope.events["s1"] = debate(["a", "b"], 2, session="s1")
        await r.checker.run_round()
        r.scope.events["s1"] = debate(["a", "b"], 3, session="s1")
        await r.checker.run_round()
        assert [c[0].round for c in r.detector.calls] == [1, 2, 2, 3]
        assert all(len(c[0].turns) == 2 for c in r.detector.calls)  # one round per call
        assert r.detector.calls[2][1].payload["observed"] == 2  # continued from saved state
    finally:
        await r.checker.aclose()


async def test_a_session_without_a_complete_round_triggers_no_run_and_writes_nothing():
    r = Rig()
    try:
        r.start("s1")
        r.scope.events["s1"] = debate(["a", "b"], 1, session="s1")
        await r.checker.run_round()
        assert r.detector.calls == [] and r.scope.stored == []
    finally:
        await r.checker.aclose()


async def test_an_ended_session_gets_a_final_run_with_gaps_filled():
    r = Rig()
    try:
        r.start("s1")
        events = debate(["a", "b"], 2, session="s1")[:-1]  # b never speaks in round 2
        r.scope.events["s1"] = events
        await r.checker.run_round()
        assert [c[0].round for c in r.detector.calls] == [1]  # round 2 is held back
        r.store.apply_event(COMPLETED, "s1")
        await r.checker.run_round()
        await r.checker.run_round()
        assert [c[0].round for c in r.detector.calls] == [1, 1, 2]
        last = r.detector.calls[-1][0]
        assert [(t.round, t.agent, t.message) for t in last.turns][-1] == (2, 1, "")
    finally:
        await r.checker.aclose()


async def test_a_held_back_round_is_included_once_its_turn_arrives():
    r = Rig()
    try:
        r.start("s1")
        events = debate(["a", "b"], 3, session="s1")
        r.scope.events["s1"] = events[:-1]  # b's round-3 turn is still missing
        await r.checker.run_round()
        assert [c[0].round for c in r.detector.calls] == [1, 2]
        r.scope.events["s1"] = events
        await r.checker.run_round()
        assert [c[0].round for c in r.detector.calls] == [1, 2, 2, 3]
        assert len(r.detector.calls[-1][0].turns) == 2
    finally:
        await r.checker.aclose()


async def test_the_old_fixed_example_output_is_never_written():
    r = Rig()
    try:
        r.start("s1")
        r.scope.events["s1"] = debate(["a", "b"], 2, session="s1")
        r.store.apply_event(COMPLETED, "s1")
        await r.checker.run_round()
        await r.checker.run_round()
        assert r.scope.stored
        assert all("prediction" not in item["value"] for item in r.scope.stored)
    finally:
        await r.checker.aclose()
