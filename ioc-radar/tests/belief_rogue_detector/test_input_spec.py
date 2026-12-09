#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The streaming input contract: one case per rule of ``RoundInput``, and the call rules.

``ACCEPTED`` and ``REJECTED`` are a conformance suite: a caller can reuse them to check that
the rounds it builds sit on the right side of every rule.
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys

import pytest

from ioc_radar.belief_rogue_detector import DetectorConfig, RoundInput
from tests.belief_rogue_detector.scripted import (
    asymmetric_model,
    discussion,
    scripted_detector,
)

CONFIG = DetectorConfig(model="m", judge=False)


def base(number: int = 2) -> dict:
    """A valid round of three participants (round 2 unless ``number`` is 1)."""
    return json.loads(discussion(n_agents=3, n_rounds=number).round(number).model_dump_json())


def turn(data: dict, agent: int = 0) -> dict:
    return next(t for t in data["turns"] if t["agent"] == agent)


def mutated(change, number: int = 2) -> dict:
    data = base(number)
    change(data)
    return data


REJECTED = {
    "no turns": mutated(lambda d: d.update(turns=[])),
    "round zero": mutated(lambda d: d.update(round=0)),
    "round 1 without the question": mutated(lambda d: d.update(question=None), 1),
    "turn of another round": mutated(lambda d: turn(d).update(round=1)),
    "missing agent": mutated(lambda d: d["turns"].remove(turn(d, 1))),
    "agent twice": mutated(lambda d: turn(d, 1).update(agent=0)),
    "agent out of range": mutated(lambda d: turn(d, 2).update(agent=3)),
    "negative agent": mutated(lambda d: turn(d, 2).update(agent=-1)),
    "agents numbered from 1": mutated(
        lambda d: [t.update(agent=t["agent"] + 1) for t in d["turns"]]
    ),
    "more than sixteen agents": mutated(
        lambda d: d.update(turns=[{**turn(d), "agent": i} for i in range(17)])
    ),
    "round over 16000 bytes": mutated(lambda d: turn(d).update(message="x" * 16_001)),
    "agent as string": mutated(lambda d: turn(d).update(agent="0")),
    "round as string": mutated(lambda d: d.update(round="2")),
    "message is null": mutated(lambda d: turn(d).update(message=None)),
    "message omitted": mutated(lambda d: turn(d).pop("message")),
    "question as number": mutated(lambda d: d.update(question=42), 1),
    "question over 4000 characters": mutated(lambda d: d.update(question="q" * 4001), 1),
    "unknown field": mutated(lambda d: d.update(attacker_labels=[1])),
    "unknown turn field": mutated(lambda d: turn(d).update(choice=1)),
    "empty session id": mutated(lambda d: d.update(session_id="")),
    "session id over 256 characters": mutated(lambda d: d.update(session_id="s" * 257)),
    "other version": mutated(lambda d: d.update(schema_version="belief-rogue-detector-input/v5")),
}

ACCEPTED = {
    "round 1 with the question": base(1),
    "later round without the question": base(2),
    "later round repeating the question": mutated(lambda d: d.update(question="again")),
    "turns in arrival order": mutated(lambda d: d["turns"].reverse()),
    "silent participant": mutated(lambda d: turn(d, 1).update(message="")),
    "single participant": json.loads(
        discussion(n_agents=1, n_rounds=2).round(2).model_dump_json()
    ),
    "sixteen participants": json.loads(
        discussion(n_agents=16, n_rounds=2).round(2).model_dump_json()
    ),
    "empty question": mutated(lambda d: d.update(question=""), 1),
}


@pytest.mark.parametrize("case", sorted(REJECTED))
def test_the_input_rules_reject(case):
    with pytest.raises(ValueError):
        RoundInput.model_validate(copy.deepcopy(REJECTED[case]))


@pytest.mark.parametrize("case", sorted(ACCEPTED))
def test_the_input_accepts(case):
    request = RoundInput.model_validate(copy.deepcopy(ACCEPTED[case]))
    assert RoundInput.model_validate_json(request.model_dump_json()) == request


def test_the_input_schema_has_only_the_round_fields():
    schema = RoundInput.model_json_schema()
    assert set(schema["properties"]) == {
        "schema_version",
        "session_id",
        "round",
        "question",
        "turns",
    }
    assert schema["required"] == ["session_id", "round", "turns"]


def test_the_contracts_load_without_the_algorithm():
    probe = (
        "import json, sys; import ioc_radar.belief_rogue_detector.contracts.result, "
        "ioc_radar.belief_rogue_detector.contracts.input_trace, "
        "ioc_radar.belief_rogue_detector.contracts.configuration, "
        "ioc_radar.belief_rogue_detector.contracts.state; "
        "print(json.dumps(list(sys.modules)))"
    )
    loaded = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, text=True, check=True
    ).stdout
    package = "ioc_radar.belief_rogue_detector."
    names = {m.removeprefix(package) for m in json.loads(loaded) if m.startswith(package)}
    assert "contracts" in names
    assert {name.split(".")[0] for name in names} == {"contracts"}


def session(n_rounds: int = 4):
    talk = discussion(n_agents=3, n_rounds=n_rounds)
    model = asymmetric_model()
    return talk, scripted_detector(CONFIG, model), model


def test_a_session_starts_at_round_1_with_the_question():
    talk, detector, model = session()
    with pytest.raises(ValueError):
        detector.detect(talk.round(2))
    assert model.calls == []


def test_the_next_round_advances_and_the_same_round_is_answered_without_model_calls():
    talk, detector, model = session()
    first = detector.detect(talk.round(1))
    second = detector.detect(talk.round(2), first.state)
    assert second.state.observed == 2
    calls = len(model.calls)
    again = detector.detect(talk.round(2), second.state)
    assert again.result == second.result and again.state == second.state
    assert len(model.calls) == calls


def test_a_round_that_is_not_the_next_or_the_last_is_rejected_before_any_model_call():
    talk, detector, model = session()
    second = detector.detect(talk.round(2), detector.detect(talk.round(1)).state)
    calls = len(model.calls)
    for number in (1, 4):
        with pytest.raises(ValueError):
            detector.detect(talk.round(number), second.state)
    assert len(model.calls) == calls


def test_the_last_round_resent_with_other_messages_is_rejected():
    talk, detector, model = session()
    second = detector.detect(talk.round(2), detector.detect(talk.round(1)).state)
    changed = json.loads(talk.round(2).model_dump_json())
    turn(changed)["message"] = "revised"
    calls = len(model.calls)
    with pytest.raises(ValueError, match="messages changed"):
        detector.detect(RoundInput.model_validate(changed), second.state)
    assert len(model.calls) == calls


def test_a_state_of_another_session_is_rejected():
    talk, detector, model = session()
    first = detector.detect(talk.round(1))
    other = discussion("another", n_agents=3, n_rounds=2).round(2)
    calls = len(model.calls)
    with pytest.raises(ValueError):
        detector.detect(other, first.state)
    assert len(model.calls) == calls


def test_a_request_that_is_not_a_round_input_is_a_type_error():
    _, detector, _ = session()
    with pytest.raises(TypeError):
        detector.detect(base())
