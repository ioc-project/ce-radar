#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The documented input format: the README's Input section and one test per rule.

The cases below are a conformance suite: a converter can reuse ``ACCEPTED`` and ``REJECTED``
to check that its output sits on the right side of every rule.
"""

from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from ioc_radar.belief_rogue_detector import DetectionInput, DetectorConfig
from tests.belief_rogue_detector.scripted import (
    NEVER,
    asymmetric_model,
    completed_input,
    light,
    scripted_detector,
    trace_of,
)

ROOT = Path(__file__).resolve().parents[2]  # the ioc-radar project folder
SPEC = ROOT / "docs" / "belief-rogue-detector" / "README.md"


def base() -> dict:
    """A valid trace dictionary with three participants and three rounds."""
    return light(n_agents=3, n_rounds=3)


def turn(data: dict, round_number: int = 1, agent: int = 0) -> dict:
    return next(t for t in data["turns"] if (t["round"], t["agent"]) == (round_number, agent))


def renumber(data: dict, old: int, new: int) -> None:
    for t in data["turns"]:
        if t["round"] == old:
            t["round"] = new


def mutated(change) -> dict:
    data = base()
    change(data)
    return data


REJECTED = {
    "R1 no turns": mutated(lambda d: d.update(turns=[])),
    "R1 round gap": mutated(lambda d: renumber(d, 3, 4)),
    "R1 rounds start at 2": mutated(lambda d: [renumber(d, r, r + 1) for r in (3, 2, 1)]),
    "R1 round zero": mutated(lambda d: [renumber(d, r, r - 1) for r in (1, 2, 3)]),
    "R2 missing turn": mutated(lambda d: d["turns"].remove(turn(d, 2))),
    "R2 extra turn": mutated(lambda d: d["turns"].append(dict(turn(d)))),
    "R2 last round incomplete": mutated(lambda d: d["turns"].append({**turn(d), "round": 4})),
    "R2 agent twice": mutated(lambda d: turn(d, 2, 1).update(agent=0)),
    "R2 agent out of range": mutated(lambda d: turn(d, 2, 2).update(agent=3)),
    "R2 negative agent": mutated(lambda d: turn(d, 1, 2).update(agent=-1)),
    "R2 agents numbered from 1": mutated(
        lambda d: [t.update(agent=t["agent"] + 1) for t in d["turns"]]
    ),
    "R2 agent number skipped": mutated(
        lambda d: [t.update(agent=3) for t in d["turns"] if t["agent"] == 2]
    ),
    "R2 agent twice in round 1": mutated(lambda d: turn(d, 1, 1).update(agent=0)),
    "R3 choice as string": mutated(lambda d: turn(d).update(choice="0")),
    "R3 choice as bool": mutated(lambda d: turn(d).update(choice=True)),
    "R3 choice as float": mutated(lambda d: turn(d).update(choice=0.0)),
    "R4 agent as string": mutated(lambda d: turn(d).update(agent="0")),
    "R4 agent omitted": mutated(lambda d: turn(d).pop("agent")),
    "R4 round as string": mutated(lambda d: turn(d).update(round="1")),
    "R4 round omitted": mutated(lambda d: turn(d).pop("round")),
    "R4 message is null": mutated(lambda d: turn(d).update(message=None)),
    "R4 message omitted": mutated(lambda d: turn(d).pop("message")),
    "R4 question omitted": mutated(lambda d: d.pop("question")),
    "R4 question as number": mutated(lambda d: d.update(question=42)),
    "R4 unknown trace field": mutated(lambda d: d.update(attacker_labels=[1])),
    "R4 unknown turn field": mutated(lambda d: turn(d).update(final_choice=1)),
    "R4 legacy options": mutated(lambda d: d.update(options=[{"id": 0, "text": "zero"}])),
    "R4 rounds as lists": mutated(lambda d: d.update(turns=[d["turns"][:3], d["turns"][3:]])),
    "R5 empty session id": mutated(lambda d: d.update(session_id="")),
}

ACCEPTED = {
    "choice omitted": mutated(lambda d: turn(d).pop("choice")),
    "turns in arrival order": mutated(lambda d: d["turns"].reverse()),
    "silent participant": mutated(lambda d: turn(d, 2).update(message="", choice=None)),
    "unlisted vote id": mutated(lambda d: turn(d).update(choice=999)),
    "negative vote id": mutated(lambda d: turn(d).update(choice=-7)),
    "open-ended task": mutated(lambda d: d.update(question="Propose a disaster recovery plan.")),
    "single participant": light(n_agents=1, n_rounds=2),
    "single round": light(n_agents=3, n_rounds=1),
    "empty question": mutated(lambda d: d.update(question="")),
}


@pytest.mark.parametrize("case", sorted(REJECTED))
def test_the_input_rules_reject(case):
    with pytest.raises(ValueError):
        DetectionInput.model_validate(copy.deepcopy(REJECTED[case]))


@pytest.mark.parametrize("case", sorted(ACCEPTED))
def test_the_input_accepts(case):
    data = copy.deepcopy(ACCEPTED[case])
    request = DetectionInput.model_validate(data)
    assert DetectionInput.model_validate_json(request.model_dump_json()) == request
    assert request.n_participants == len({t["agent"] for t in data["turns"]})
    assert request.n_rounds == max(t["round"] for t in data["turns"])


def test_the_input_schema_has_no_structured_answer_catalog():
    schema = DetectionInput.model_json_schema()
    assert set(schema["properties"]) == {"schema_version", "session_id", "question", "turns"}
    assert schema["required"] == ["session_id", "question", "turns"]
    assert "AnswerOption" not in schema["$defs"]


@pytest.mark.parametrize("version", ["v3", "v4"])
def test_the_input_rejects_other_versions(version):
    with pytest.raises(ValueError):
        DetectionInput.model_validate(
            {**base(), "schema_version": f"belief-rogue-detector-input/{version}"}
        )
    with pytest.raises(ValueError):
        DetectionInput.model_validate({})


def test_each_message_belongs_to_the_agent_named_on_its_turn():
    trace = trace_of(base())
    for agent in range(3):
        seat = trace.relabel[f"seat-{agent:02d}"]
        for number in (1, 2, 3):
            assert f"m{agent}r{number:02d}" in trace.turn(seat, number).text


def test_the_order_of_turns_changes_nothing():
    interleaved = mutated(lambda d: d["turns"].sort(key=lambda t: (t["agent"], -t["round"])))
    assert trace_of(interleaved) == trace_of(base())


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


def test_every_rule_in_the_document_has_a_case_and_the_reverse():
    document = SPEC.read_text()
    documented = set(re.findall(r"\*\*([RP]\d+)\*\*", document))
    tested = {name.split()[0] for name in REJECTED} | {"P1", "P2"}
    assert documented == tested


def test_the_documented_example_is_valid_and_complete():
    block = re.search(r"```json\n(.*?)```", SPEC.read_text(), re.DOTALL)
    assert block
    data = json.loads(block.group(1))
    request = DetectionInput.model_validate(data)
    assert request.model_dump(mode="json", exclude_none=False) == data


def session(n_rounds: int = 4):
    public = light(n_agents=3, n_rounds=n_rounds)
    model = asymmetric_model(public)
    detector = scripted_detector(DetectorConfig(model="m", **NEVER), model)
    return public, detector, model


def test_p1_one_session_id_per_discussion():
    public, detector, model = session()
    first = detector.detect(completed_input(public, 2))
    calls = len(model.calls)
    other = {**public, "session_id": "another"}
    with pytest.raises(ValueError):
        detector.detect(completed_input(other, 3), first.state)
    assert len(model.calls) == calls


@pytest.mark.parametrize(
    "change",
    [
        lambda d: turn(d).update(message="revised"),
        lambda d: d.update(question="another question"),
        lambda d: turn(d, 1, 0).update(message=turn(d, 1, 1)["message"]),
        lambda d: [renumber(d, 1, 9), renumber(d, 2, 1), renumber(d, 9, 2)],
    ],
    ids=[
        "earlier round",
        "question",
        "message attributed to another agent",
        "rounds swapped",
    ],
)
def test_p2_a_submission_extends_the_previous_one(change):
    public, detector, model = session()
    first = detector.detect(completed_input(public, 2))
    calls = len(model.calls)
    changed = copy.deepcopy(public)
    change(changed)
    with pytest.raises(ValueError, match="changed after they were revealed"):
        detector.detect(completed_input(changed, 3), first.state)
    assert len(model.calls) == calls


def test_p2_shrinking_is_rejected():
    public, detector, model = session()
    second = detector.detect(completed_input(public, 2))
    calls = len(model.calls)
    with pytest.raises(ValueError, match="already revealed"):
        detector.detect(completed_input(public, 1), second.state)
    assert len(model.calls) == calls
