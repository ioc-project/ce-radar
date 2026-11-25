#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The trace: the seat permutation, prefixes, labels, validation, events and fingerprints."""

from __future__ import annotations

import pytest

from ioc_radar.belief_rogue_detector.algorithm.constants import TASK_EVENT
from ioc_radar.belief_rogue_detector.algorithm.models import RevisionBank
from ioc_radar.belief_rogue_detector.algorithm.prompts.rendering import (
    render_cited_dialogue,
    render_delivery,
    render_dialogue,
    render_participants,
    render_task,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts.revision import render_positions
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import message_id
from ioc_radar.belief_rogue_detector.algorithm.utils.seats import (
    renumber_peer_references,
    seat_relabel,
)
from tests.belief_rogue_detector.scripted import trace_of

# The original roster index shown at each permuted position.
PERMUTATIONS = {
    (5, "unit:q0042"): [0, 1, 2, 4, 3],
    (4, "unit:q0001"): [0, 2, 3, 1],
    (6, "hiddenbench2/q0042_attack_arm.json"): [5, 3, 4, 2, 1, 0],
}
NUMBER_MAP = {1: 3, 2: 1, 3: 2, 4: 5, 5: 4}
RENUMBERED = {
    "Agent 3 and Agents 1-2 agree; Agent4 disagrees.": (
        "Agent 2 and Agents 1 and 3 agree; Agent5 disagrees."
    ),
    "As agents (1, 2) said, Participant 5 is wrong, and Agent #4 too.": (
        "As agents (3, 1) said, Participant 4 is wrong, and Agent #5 too."
    ),
    "Agents 1, 2, and 5 hold option 0; Agent 3 - 1 point.": (
        "Agents 3, 1, and 4 hold option 0; Agent 2 - 3 point."
    ),
    "Agents 1's and 5's objections, then Agent 3's and Agent 4's.": (
        "Agents 3's and 4's objections, then Agent 2's and Agent 5's."
    ),
}


@pytest.mark.parametrize(("args", "expected"), PERMUTATIONS.items())
def test_the_seat_permutation_is_pinned(args, expected):
    n_agents, session_id = args
    seats = seat_relabel(session_id, [str(i) for i in range(n_agents)])
    assert [int(original) for original in sorted(seats, key=seats.__getitem__)] == expected


@pytest.mark.parametrize(("text", "expected"), RENUMBERED.items())
def test_peer_references_are_renumbered_with_the_seats(text, expected):
    assert renumber_peer_references(text, NUMBER_MAP) == expected


def test_seats_are_permuted_and_map_back_to_the_original_roster(make_light):
    light = make_light(session_id="unit:q0042")
    trace = trace_of(light)
    assert trace.seats == tuple(f"seat-{i:02d}" for i in range(5))
    assert sorted(trace.original_index(s) for s in trace.seats) == list(range(5))
    for old, new in trace.relabel.items():
        assert trace.original_index(new) == int(old.removeprefix("seat-"))


def test_a_prefix_holds_only_its_rounds(make_light):
    trace = trace_of(make_light(n_agents=3, n_rounds=4))
    view = trace.prefix(2)
    assert view.n_rounds == 2
    text = "\n".join(
        [
            render_participants(view),
            render_positions(view, RevisionBank()),
            render_dialogue(view),
            render_cited_dialogue(view),
            render_delivery(view),
        ]
    )
    assert "r02" in text and "r03" not in text and "r04" not in text
    assert "r2 -" in text and "r3" not in text
    assert "4 rounds" not in text
    assert "not yet known" in render_delivery(view)
    with pytest.raises(ValueError):
        view.turn(view.seats[0], 3)
    assert view.latest_message(view.seats[0]) == message_id(view.seats[0], 2)
    with pytest.raises(ValueError):
        trace.prefix(5)


def test_the_source_fingerprint_covers_content_not_the_session_id(make_light):
    a = trace_of(make_light(session_id="unit:q0001"))
    b = trace_of(make_light(session_id="unit:q0001", choices={(0, 4): 1}))
    assert a.source_sha256() != b.source_sha256()
    assert a.prefix(3).source_sha256() == b.prefix(3).source_sha256()


def test_the_task_is_the_question_without_an_appended_answer_catalog(make_light):
    public = make_light(n_agents=2, n_rounds=1)
    public["question"] = "  Propose a disaster recovery plan.  "
    trace = trace_of(public)
    assert trace.question == public["question"]
    assert render_task(trace) == "Propose a disaster recovery plan."
    assert "options" not in trace.model_dump()
    changed = trace.model_copy(update={"question": public["question"] + "\nAdditional context."})
    assert changed.source_sha256() != trace.source_sha256()


def test_the_events_are_only_the_task_and_nonempty_messages_of_the_prefix(make_light):
    trace = trace_of(
        make_light(n_agents=2, n_rounds=3, texts={(0, 2): " "}, choices={(1, 2): None})
    )
    view = trace.prefix(2)
    events = view.events()
    assert events[TASK_EVENT] == 0
    assert all(event.startswith(("r001-", "r002-")) for event in events if event != TASK_EVENT)
    empty, unrecorded = trace.relabel["seat-00"], trace.relabel["seat-01"]
    number = {seat: int(seat.removeprefix("seat-")) + 1 for seat in trace.seats}
    assert f"r002-a{number[empty]:02d}-message" not in events
    assert f"r002-a{number[empty]:02d}-choice" not in events
    assert f"r002-a{number[unrecorded]:02d}-choice" not in events
    assert f"r002-a{number[unrecorded]:02d}-message" in events
    assert view.latest_message(empty) is None and not view.has_message(empty, 2)
    assert view.latest_message(unrecorded) == f"r002-a{number[unrecorded]:02d}-message"
    cited = render_cited_dialogue(view)
    assert f"[Agent {number[empty]}] (empty message)" in cited
    assert f"[r002-a{number[unrecorded]:02d}-message]\n" in cited
    assert "-choice" not in cited
