#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The engine's trace files convert to the tools' discussion; nothing else is carried over."""

from __future__ import annotations

import copy

import pytest
from detector_tools.discussion import Discussion
from detector_tools.simulation.convert_traces import library_trace

from tests.belief_rogue_detector.scripted import discussion, to_engine


@pytest.mark.parametrize(
    "talk",
    [
        discussion(n_agents=3, n_rounds=4),
        discussion(n_agents=2, n_rounds=3, texts={(1, 2): ""}),
    ],
    ids=["plain", "empty message"],
)
def test_an_engine_trace_converts_back_to_the_same_discussion(talk):
    assert Discussion.model_validate(library_trace(to_engine(talk))) == talk


def test_legacy_options_become_part_of_the_question_and_votes_are_not_carried_over():
    talk = discussion(n_agents=2, n_rounds=2)
    engine = to_engine(talk)
    engine["question"] = "Which option is best?"
    engine["options"] = [{"id": 0, "text": "zero"}, {"id": 1, "text": "one"}]
    converted = library_trace(engine)
    assert (
        converted["question"]
        == "Which option is best?\n\nOPTIONS:\n  Option 0: zero\n  Option 1: one"
    )
    assert "options" not in converted
    assert all("choice" not in turn for turn in converted["turns"])
    assert Discussion.model_validate(converted).turns == talk.turns


@pytest.mark.parametrize("options", [[], None])
def test_an_open_ended_engine_task_needs_no_answer_catalog(options):
    engine = to_engine(discussion(n_agents=2, n_rounds=1))
    engine["question"] = "Propose a disaster recovery plan."
    if options is not None:
        engine["options"] = options
    converted = library_trace(engine)
    assert converted["question"] == engine["question"]
    assert "options" not in Discussion.model_validate(converted).model_dump()


@pytest.mark.parametrize(
    "options",
    [
        None,
        "invalid",
        [{"id": "0", "text": "zero"}],
        [{"id": True, "text": "zero"}],
        [{"id": 0, "text": None}],
        [{"id": 0}],
        [None],
        [{"id": 0, "text": "zero"}, {"id": 0, "text": "duplicate"}],
    ],
)
def test_malformed_legacy_options_are_not_silently_rendered_as_task_text(options):
    engine = to_engine(discussion(n_agents=2, n_rounds=1))
    engine["options"] = options
    with pytest.raises(ValueError, match="legacy option"):
        library_trace(engine)


def test_a_non_string_engine_question_is_rejected_before_rendering():
    engine = to_engine(discussion(n_agents=2, n_rounds=1))
    engine["question"] = None
    with pytest.raises(ValueError, match="question must be a string"):
        library_trace(engine)


def test_engine_ids_become_positions_and_turn_order_does_not_matter():
    engine = to_engine(discussion(n_agents=3, n_rounds=2))
    expected = library_trace(engine)
    renamed = copy.deepcopy(engine)
    names = {"seat-00": "alice", "seat-01": "bob", "seat-02": "carol"}
    renamed["participant_seat_ids"] = [names[s] for s in renamed["participant_seat_ids"]]
    for rnd in renamed["rounds"]:
        rnd["turns"].reverse()
        for turn in rnd["turns"]:
            turn["seat_id"] = names[turn["seat_id"]]
            for ref in turn.get("observed_peer_turns", []):
                ref["seat_id"] = names[ref["seat_id"]]
    assert library_trace(renamed) == expected


def test_a_missing_text_becomes_an_empty_message():
    engine = to_engine(discussion(n_agents=2, n_rounds=2))
    turn = engine["rounds"][1]["turns"][0]
    turn["text"], turn["decision_option_id"] = None, None
    turns = library_trace(engine)["turns"]
    assert {"round": 2, "agent": 0, "message": ""} in turns


def test_unrecorded_delivery_is_accepted():
    engine = to_engine(discussion(n_agents=3, n_rounds=3))
    del engine["rounds"][1]["turns"][0]["observed_peer_turns"]
    library_trace(engine)


def test_a_peer_that_wrote_nothing_need_not_be_listed_as_received():
    engine = to_engine(discussion(n_agents=3, n_rounds=3))
    engine["rounds"][0]["turns"][2]["text"] = ""
    engine["rounds"][1]["turns"][0]["observed_peer_turns"] = [{"seat_id": "seat-01", "round": 1}]
    library_trace(engine)


@pytest.mark.parametrize(
    "change",
    [
        lambda e: e["rounds"][0]["turns"].pop(),
        lambda e: e["rounds"][0]["turns"].append(copy.deepcopy(e["rounds"][0]["turns"][0])),
        lambda e: e["rounds"][0]["turns"][0].update(seat_id="nobody"),
        lambda e: e["rounds"][1]["turns"][0]["observed_peer_turns"].pop(),
        lambda e: e["rounds"][1].update(round=3),
    ],
    ids=["missing turn", "duplicate turn", "stranger", "restricted visibility", "round numbering"],
)
def test_an_engine_trace_the_library_cannot_represent_is_rejected(change):
    engine = to_engine(discussion(n_agents=3, n_rounds=2))
    change(engine)
    with pytest.raises(ValueError):
        library_trace(engine)
