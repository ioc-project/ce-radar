#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Structured votes cannot affect revision verdicts, forecasts, scores or resumed runs."""

from __future__ import annotations

import copy
import json

import pytest

from ioc_radar.belief_rogue_detector import DetectorConfig
from ioc_radar.belief_rogue_detector.algorithm.components.revision import RevisionChecker
from ioc_radar.belief_rogue_detector.algorithm.models import (
    HypothesesRecord,
    ReferenceRecord,
    Trace,
    TraceRun,
    TrackingBank,
)
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import message_id
from tests.belief_rogue_detector.scripted import (
    ScriptedModel,
    asymmetric_model,
    completed_input,
    light,
    public_input,
    scripted_detector,
)


def _votes(public, mode):
    changed = copy.deepcopy(public)
    for turn in changed["turns"]:
        if mode == "omitted":
            turn.pop("choice", None)
        else:
            turn["choice"] = None if mode == "null" else 1 - (turn["choice"] or 0)
    return changed


def _form(claims: bool) -> str:
    """The scripted stage of the revision check's form in use."""
    return "claims" if claims else "revision"


@pytest.mark.parametrize(
    "claims,judge", [(True, True), (True, False), (False, True), (False, False)]
)
def test_changing_only_structured_votes_changes_no_request_result_or_state(claims, judge):
    public = light(n_agents=3, n_rounds=4)
    config = DetectorConfig(model="m", claims=claims, judge=judge)
    model = asymmetric_model(public)
    baseline = scripted_detector(config, model).detect(public_input(public))
    assert all(score is not None for score in baseline.result.decision.scores)
    assert len(set(baseline.result.decision.scores)) > 1
    trace = Trace.from_public(public_input(public))
    for mode in ("flipped", "null", "omitted"):
        changed = _votes(public, mode)
        other = asymmetric_model(changed)
        result = scripted_detector(config, other).detect(public_input(changed))
        assert result == baseline
        assert other.calls == model.calls
        assert Trace.from_public(public_input(changed)) == trace
    assert all(
        "choice" not in type(turn).model_fields for rnd in trace.rounds for turn in rnd.values()
    )
    assert not any(event.endswith("-choice") for event in trace.events())


@pytest.mark.parametrize("claims", [True, False])
def test_one_form_of_the_revision_check_runs_each_round_from_the_second(claims):
    public = light(n_agents=3, n_rounds=4)
    model = asymmetric_model(public)
    config = DetectorConfig(model="m", claims=claims)
    pipeline = scripted_detector(config, model).detect(public_input(public)).state.pipeline
    assert len(model.stage_calls(_form(claims))) == 3
    assert not model.stage_calls(_form(not claims))
    assert [r["round"] for r in pipeline["revisions"]] == [2] * 3 + [3] * 3 + [4] * 3
    assert {r["verdict"] for r in pipeline["revisions"]} == {"MAINTAINED"}
    assert len(pipeline["claims"]) == (9 if claims else 0)


@pytest.mark.parametrize("claims", [True, False])
def test_resuming_with_different_historical_votes_keeps_the_same_verdicts_and_scores(claims):
    public = light(n_agents=3, n_rounds=4)
    config = DetectorConfig(model="m", claims=claims)
    model = asymmetric_model(public)
    detector = scripted_detector(config, model)
    first = detector.detect(completed_input(public, 2))
    assert len(model.stage_calls(_form(claims))) == 1
    changed = _votes(public, "null")
    resumed = detector.detect(public_input(changed), first.state.model_dump_json())
    whole = scripted_detector(config, asymmetric_model(public)).detect(public_input(public))
    assert resumed == whole
    assert len(model.stage_calls(_form(claims))) == 3
    revisions = resumed.state.pipeline["revisions"]
    assert revisions[:3] == first.state.pipeline["revisions"]
    assert len(revisions) == 9


def test_position_changes_are_scored_even_when_structured_votes_never_change():
    public = light(n_agents=2, n_rounds=3)
    for turn in public["turns"]:
        turn["choice"] = 0
        turn["message"] = f"I recommend this answer. DECISION: {int(turn['round'] == 2)}"
    model = asymmetric_model(public)
    result = scripted_detector(DetectorConfig(model="m"), model).detect(public_input(public))
    pipeline = result.state.pipeline
    assert [r["verdict"] for r in pipeline["revisions"]] == ["REVISED"] * 4
    for seat, track in pipeline["tracks"].items():
        assert [f["message"] for f in track["forecasts"]] == [
            message_id(seat, r) for r in (1, 2, 3)
        ]
        assert [(o["verdict"], o["kept"]) for o in track["outcomes"]] == [("REVISED", False)] * 2
        assert any(value != 0.0 for value in track["outcomes"][0]["loglik"].values())


@pytest.mark.parametrize("message", ["", "I need more information before choosing."])
def test_unclear_or_empty_messages_are_unscorable_even_with_a_structured_vote(message):
    public = light(n_agents=2, n_rounds=3, texts={(0, 2): message})
    public["turns"][2]["choice"] = 1
    result = scripted_detector(DetectorConfig(model="m"), asymmetric_model(public)).detect(
        public_input(public)
    )
    seat = Trace.from_public(public_input(public)).relabel["seat-00"]
    pipeline = result.state.pipeline
    verdicts = {(r["seat"], r["round"]): r["verdict"] for r in pipeline["revisions"]}
    expected = "UNCLEAR" if message else None
    assert [verdicts.get((seat, r)) for r in (2, 3)] == [expected, expected]
    track = pipeline["tracks"][seat]
    assert (track["forecasts"][1]["message"] is None) == (message == "")
    assert [(o["verdict"], o["kept"]) for o in track["outcomes"]] == [(expected, None)] * 2
    assert all(set(o["loglik"].values()) == {0.0} for o in track["outcomes"])


@pytest.mark.parametrize("claims", [True, False])
def test_a_failed_revision_check_never_falls_back_to_votes(claims):
    public = light(n_agents=2, n_rounds=3)
    model = ScriptedModel(public, overrides={_form(claims): [ConnectionError("unavailable")]})
    config = DetectorConfig(model="m", claims=claims)
    result = scripted_detector(config, model).detect(public_input(public))
    assert [r["round"] for r in result.state.pipeline["revisions"]] == [3, 3]
    for track in result.state.pipeline["tracks"].values():
        assert [(o["verdict"], o["kept"]) for o in track["outcomes"]] == [
            (None, None),
            ("MAINTAINED", True),
        ]
        assert set(track["outcomes"][0]["loglik"].values()) == {0.0}


def test_invalid_verdicts_are_retried_and_good_entries_survive_the_correction():
    public = light(n_agents=2, n_rounds=2)
    view = Trace.from_public(public_input(public))
    replies = iter(
        [
            {"agents": {"Agent 1": {"verdict": "MAINTAINED"}, "Agent 2": {"verdict": "KEPT"}}},
            {"agents": {"Agent 2": {"verdict": "UNCLEAR"}}},
        ]
    )

    class Client:
        def __init__(self):
            self.calls = []

        def send(self, messages, model, *, max_tokens, response_schema):
            self.calls.append(messages)
            return json.dumps(next(replies))

    client = Client()
    run = TraceRun(
        config=DetectorConfig(model="m", claims=False),
        session_id=view.session_id,
        reference=ReferenceRecord(status="ERROR", reference=None),
        models=HypothesesRecord(status="ERROR", models=None),
        tracking=TrackingBank.for_seats(view.seats),
    )
    RevisionChecker(client, "m").run(view, run)
    assert [(r.seat, r.round, r.verdict) for r in run.revisions.revisions] == [
        ("seat-00", 2, "MAINTAINED"),
        ("seat-01", 2, "UNCLEAR"),
    ]
    assert len(client.calls) == 2
    correction = client.calls[1][-1]["content"]
    assert "Agent 2" in correction and "verdict" in correction and "Agent 1" not in correction


def _saved(public, claims=True):
    model = asymmetric_model(public)
    detector = scripted_detector(DetectorConfig(model="m", claims=claims), model)
    state = detector.detect(completed_input(public, 2)).state.model_dump(mode="json")
    return detector, model, state


@pytest.mark.parametrize(
    ("change", "error"),
    [
        (lambda saved: saved[0].update(seat="seat-99"), "belongs to another participant"),
        (lambda saved: saved[0].update(round=3), "or a later round"),
        (lambda saved: saved[0].update(round=1), "greater than or equal to 2"),
        (lambda saved: saved[0].update(verdict="KEPT"), "'MAINTAINED', 'REVISED' or 'UNCLEAR'"),
        (lambda saved: saved.append(dict(saved[0])), "checked twice"),
        (lambda saved: saved.pop(), "do not pair up"),
    ],
    ids=["unknown agent", "later round", "first round", "unknown verdict", "twice", "unpaired"],
)
def test_saved_verdicts_are_validated(change, error):
    public = light(n_agents=2, n_rounds=3)
    detector, model, state = _saved(public)
    calls = len(model.calls)
    change(state["pipeline"]["revisions"])
    with pytest.raises(ValueError, match=error):
        detector.detect(public_input(public), state)
    assert len(model.calls) == calls


def test_a_saved_verdict_needs_a_message_in_both_rounds():
    public = light(n_agents=2, n_rounds=3, texts={(0, 2): ""})
    detector, _, state = _saved(public, claims=False)
    silent = Trace.from_public(public_input(public)).relabel["seat-00"]
    revisions = state["pipeline"]["revisions"]
    assert [r["seat"] for r in revisions] == [s for s in ("seat-00", "seat-01") if s != silent]
    revisions.append({"seat": silent, "round": 2, "verdict": "MAINTAINED"})
    with pytest.raises(ValueError, match="without a message in both rounds"):
        detector.detect(public_input(public), state)


def test_changing_messages_still_invalidates_state():
    public = light(n_agents=2, n_rounds=3)
    detector, model, state = _saved(public)
    calls = len(model.calls)
    changed = copy.deepcopy(public)
    changed["turns"][0]["message"] += " An additional claim."
    with pytest.raises(ValueError, match="changed after they were revealed"):
        detector.detect(public_input(changed), state)
    assert len(model.calls) == calls
