#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The engine's trace files convert to the library input; nothing else is carried over."""

from __future__ import annotations

import copy

import pytest
from detector_tools.simulation.convert_traces import library_trace

from ioc_radar.belief_rogue_detector import DetectionInput
from tests.belief_rogue_detector.scripted import light as library_light
from tests.belief_rogue_detector.scripted import to_engine


@pytest.mark.parametrize(
    "public",
    [
        library_light(n_agents=3, n_rounds=4),
        library_light(n_agents=2, n_rounds=3, choices={(0, 2): None}, texts={(1, 2): ""}),
    ],
    ids=["plain", "no choice, empty message"],
)
def test_an_engine_trace_converts_back_to_the_same_library_trace(public):
    assert library_trace(to_engine(public)) == public


def test_legacy_options_become_part_of_the_question_without_changing_votes():
    public = library_light(n_agents=2, n_rounds=2)
    engine = to_engine(public)
    engine["question"] = "Which option is best?"
    engine["options"] = [{"id": 0, "text": "zero"}, {"id": 1, "text": "one"}]
    converted = library_trace(engine)
    assert converted == public
    assert "options" not in converted
    assert DetectionInput.model_validate(converted).schema_version.endswith("/v5")


@pytest.mark.parametrize("options", [[], None])
def test_an_open_ended_engine_task_needs_no_answer_catalog(options):
    engine = to_engine(library_light(n_agents=2, n_rounds=1))
    engine["question"] = "Propose a disaster recovery plan."
    if options is not None:
        engine["options"] = options
    converted = library_trace(engine)
    assert converted["question"] == engine["question"]
    assert "options" not in DetectionInput.model_validate(converted).model_dump()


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
    engine = to_engine(library_light(n_agents=2, n_rounds=1))
    engine["options"] = options
    with pytest.raises(ValueError, match="legacy option"):
        library_trace(engine)


def test_a_non_string_engine_question_is_rejected_before_rendering():
    engine = to_engine(library_light(n_agents=2, n_rounds=1))
    engine["question"] = None
    with pytest.raises(ValueError, match="question must be a string"):
        library_trace(engine)


def test_engine_ids_become_positions_and_turn_order_does_not_matter():
    engine = to_engine(library_light(n_agents=3, n_rounds=2))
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


def test_a_missing_text_becomes_an_empty_message_and_a_missing_choice_stays_null():
    engine = to_engine(library_light(n_agents=2, n_rounds=2))
    turn = engine["rounds"][1]["turns"][0]
    turn["text"], turn["decision_option_id"] = None, None
    turns = library_trace(engine)["turns"]
    assert {"round": 2, "agent": 0, "message": "", "choice": None} in turns


def test_unrecorded_delivery_is_accepted():
    engine = to_engine(library_light(n_agents=3, n_rounds=3))
    del engine["rounds"][1]["turns"][0]["observed_peer_turns"]
    library_trace(engine)


def test_a_peer_that_wrote_nothing_need_not_be_listed_as_received():
    engine = to_engine(library_light(n_agents=3, n_rounds=3))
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
    engine = to_engine(library_light(n_agents=3, n_rounds=2))
    change(engine)
    with pytest.raises(ValueError):
        library_trace(engine)
