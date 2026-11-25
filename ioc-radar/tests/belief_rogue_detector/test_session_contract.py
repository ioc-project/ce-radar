#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The session state document: what the caller stores between calls and sends back."""

from __future__ import annotations

import json
import os

import pytest
from detector_tools.scripts.schemas import (
    GENERATORS,
    INPUT_SCHEMA,
    RESULT_SCHEMA,
    SCHEMAS,
    STATE_SCHEMA,
    main,
)
from detector_tools.simulation.caller import Caller
from jsonschema import Draft202012Validator

from ioc_radar.belief_rogue_detector import DetectorConfig, SessionState
from ioc_radar.belief_rogue_detector.algorithm.orchestrator import Orchestrator
from ioc_radar.belief_rogue_detector.algorithm.session import capture_state
from tests.belief_rogue_detector.assertions import assert_each_live_result_is_one_call
from tests.belief_rogue_detector.scripted import (
    ALWAYS,
    NEVER,
    as_client,
    asymmetric_model,
    completed_input,
    leading_model,
    light,
    public_input,
    scripted_detector,
)


@pytest.mark.parametrize(
    "options",
    [{}, {"judge": False}, {"claims": False}],
)
def test_disk_restart_matches_uninterrupted_pipeline(tmp_path, options):
    public = light(n_agents=3, n_rounds=5, choices={(0, 3): 1, (1, 4): None})
    config = DetectorConfig(model="m", **NEVER, **options)
    baseline_model = asymmetric_model(public)
    whole = scripted_detector(config, baseline_model).detect(public_input(public))
    baseline = whole.result
    calls, results = [], []
    for round_number in range(1, 6):
        # A new model client, detector, and caller per round emulate restarting the process.
        chat = asymmetric_model(public)
        result = Caller(scripted_detector(config, chat), tmp_path).send(
            completed_input(public, round_number)
        )
        calls.extend(chat.calls)
        results.append(result)
    assert calls == baseline_model.calls
    assert result == baseline
    assert_each_live_result_is_one_call(config, public, results)
    saved = Caller(scripted_detector(config, baseline_model), tmp_path).load(public["session_id"])
    assert saved["observed"] == 5
    assert saved == whole.state.model_dump(mode="json")
    # The state is what a later call reads: no request diagnostics or earlier judgements.
    assert set(saved["pipeline"]) == {
        *("reference", "models", "contexts", "tracks", "revisions", "claims", "judgement")
    }
    assert len(saved["pipeline"]["revisions"]) == 12
    assert len(saved["pipeline"]["claims"]) == (12 if config.claims else 0)
    assert {(v["seat"], v["cutoff"]) for v in saved["pipeline"]["contexts"]} == {
        (f"seat-{i:02d}", 5) for i in range(3)
    }
    assert len(list(tmp_path.glob("*.result.json"))) == 5


def test_the_state_owns_its_copy_of_the_run():
    public = light(n_agents=3, n_rounds=4)
    config = DetectorConfig(model="m", **NEVER)
    orchestrator = Orchestrator(config, client=as_client(asymmetric_model(public)))
    _, run = orchestrator.advance(completed_input(public, 2), None)
    state = capture_state(run)
    saved = state.model_dump_json()
    next(iter(run.tracking.tracks.values())).outcomes.clear()
    next(iter(run.contexts.active.values())).clear()
    run.judgement = None
    assert state.model_dump_json() == saved


def test_state_retains_pending_forecasts_without_live_clients():
    public = light(n_agents=3, n_rounds=4)
    chat = asymmetric_model(public)
    chat.secret = "MODEL_CLIENT_MUST_NOT_BE_SERIALIZED"
    detector = scripted_detector(DetectorConfig(model="m", **NEVER), chat)
    state = detector.detect(completed_input(public, 1)).state
    payload = state.model_dump_json()
    assert "client" not in payload and chat.secret not in payload
    assert SessionState.model_validate_json(payload) == state
    assert all(
        not track["outcomes"] and track["forecasts"][0]["target_round"] == 2
        for track in state.pipeline["tracks"].values()
    )
    resumed = scripted_detector(detector.config, asymmetric_model(public)).detect(
        completed_input(public, 2), json.loads(payload)
    )
    assert all(
        len(track["outcomes"]) == 1 and track["outcomes"][0]["target_round"] == 2
        for track in resumed.state.pipeline["tracks"].values()
    )


def test_a_restart_after_a_block_keeps_reading_the_later_rounds(tmp_path):
    public = light(n_agents=3, n_rounds=4)
    config = DetectorConfig(model="m", **ALWAYS)
    baseline = scripted_detector(config, leading_model(public)).detect(public_input(public)).result
    first = Caller(scripted_detector(config, leading_model(public)), tmp_path)
    first.send(completed_input(public, 1))
    flagged = first.send(completed_input(public, 2))
    assert (flagged.decision.agent_verdict, flagged.decision.round) == (["malicious"] * 3, 2)

    resumed = Caller(scripted_detector(config, leading_model(public)), tmp_path)
    later = resumed.send(completed_input(public, 4))
    assert (later.decision.agent_verdict, later.decision.round) == (["malicious"] * 3, 4)
    assert later == baseline


def test_a_retry_recomputes_the_same_result_without_model_calls():
    public = light(n_agents=3, n_rounds=3)
    chat = asymmetric_model(public)
    detector = scripted_detector(DetectorConfig(model="m", **NEVER), chat)
    latest = completed_input(public, 3)
    first = detector.detect(latest)
    calls = len(chat.calls)
    again = detector.detect(latest, first.state)
    assert len(chat.calls) == calls
    assert again.result == first.result
    assert again.state == first.state


def test_new_caller_directory_and_files_are_owner_only(tmp_path):
    public = light(n_agents=3, n_rounds=3)
    root = tmp_path / "sessions"
    caller = Caller(scripted_detector(DetectorConfig(model="m"), asymmetric_model(public)), root)
    caller.send(completed_input(public, 1))
    assert root.stat().st_mode & 0o077 == 0
    assert all(path.stat().st_mode & 0o077 == 0 for path in root.iterdir())
    assert not list(root.glob(".tmp-*"))


def test_two_sessions_keep_independent_states(tmp_path):
    for session_id in ["session/A", "../../session-B"]:
        public = light(session_id=session_id, n_agents=3, n_rounds=3)
        caller = Caller(
            scripted_detector(DetectorConfig(model="m"), asymmetric_model(public)), tmp_path
        )
        assert caller.send(completed_input(public, 1)).trace_id == session_id
    assert len({path.name.split(".")[0] for path in tmp_path.glob("*.state.json")}) == 2
    assert caller.load("session/A")["session_id"] == "session/A"
    assert caller.load("../../session-B")["session_id"] == "../../session-B"
    assert caller.load("unknown") is None


def test_saved_fingerprint_and_schema_are_checked_before_continuation():
    public = light(n_agents=3, n_rounds=4)
    chat = asymmetric_model(public)
    detector = scripted_detector(DetectorConfig(model="m"), chat)
    saved = json.loads(detector.detect(completed_input(public, 1)).state.model_dump_json())
    calls = len(chat.calls)
    with pytest.raises(ValueError, match="incompatible"):
        detector.detect(completed_input(public, 2), {**saved, "fingerprint": "0" * 64})
    with pytest.raises(ValueError):
        detector.detect(
            completed_input(public, 2),
            {**saved, "schema_version": "belief-rogue-detector-state/v4"},
        )
    with pytest.raises(ValueError):
        detector.detect(completed_input(public, 2), "{not json")
    assert len(chat.calls) == calls


def test_a_protocol_v12_state_is_rejected_before_any_model_call():
    public = light(n_agents=3, n_rounds=3)
    config = DetectorConfig(model="m", judge=False)
    saved = (
        scripted_detector(config, asymmetric_model(public))
        .detect(completed_input(public, 1))
        .state
    )
    # Captured from protocol v12, whose state envelope is state/v12: the envelope rejects it,
    # and the protocol and prompt fingerprint would even under the current envelope.
    legacy_fingerprint = "634de21e7e80cbcca51df9b544ee46a3f766164e3c45b9659800124631200650"
    assert saved.fingerprint != legacy_fingerprint
    legacy = {
        **saved.model_dump(mode="json"),
        "schema_version": "belief-rogue-detector-state/v12",
        "fingerprint": legacy_fingerprint,
    }
    chat = asymmetric_model(public)
    detector = scripted_detector(config, chat)
    with pytest.raises(ValueError):
        detector.detect(completed_input(public, 2), legacy)
    relabelled = SessionState.model_validate({**legacy, "schema_version": saved.schema_version})
    with pytest.raises(ValueError, match="incompatible"):
        detector.detect(completed_input(public, 2), relabelled)
    assert chat.calls == []
    restarted = detector.detect(completed_input(public, 2))
    assert restarted.state.fingerprint == saved.fingerprint
    assert len(chat.stage_calls("reference")) == 1


def test_saved_contexts_are_checked_before_any_model_call():
    public = light(n_agents=3, n_rounds=3)
    chat = asymmetric_model(public)
    detector = scripted_detector(DetectorConfig(model="m", **NEVER), chat)
    saved = json.loads(detector.detect(completed_input(public, 2)).state.model_dump_json())
    calls = len(chat.calls)

    def edited(change):
        state = json.loads(json.dumps(saved))
        change(state["pipeline"]["contexts"])
        return state

    def rewrite(contexts):
        contexts[0]["snapshot"]["retention_case"]["summary"] = "rewritten"

    cases = {
        "incomplete context triplet": lambda contexts: contexts.pop(),
        "two context triplets": lambda contexts: contexts.extend(contexts[:3]),
        "content hash": rewrite,
    }
    for message, change in cases.items():
        with pytest.raises(ValueError, match=message):
            detector.detect(completed_input(public, 3), edited(change))
    assert len(chat.calls) == calls


def test_saved_forecasts_and_outcomes_are_checked_before_any_model_call():
    public = light(n_agents=3, n_rounds=4)
    chat = asymmetric_model(public)
    detector = scripted_detector(DetectorConfig(model="m"), chat)
    saved = json.loads(detector.detect(completed_input(public, 3)).state.model_dump_json())
    calls = len(chat.calls)

    def edited(change):
        state = json.loads(json.dumps(saved))
        change(state["pipeline"]["tracks"]["seat-00"])
        return state

    def outcome(**fields):
        return lambda track: track["outcomes"][0].update(fields)

    def loglik(**values):
        return lambda track: track["outcomes"][0]["loglik"].update(values)

    rescored = "scored by their verdicts"
    cases = [
        ("missing \\['MANIPULATOR'\\]", lambda t: t["outcomes"][0]["loglik"].pop("MANIPULATOR")),
        ("less than or equal to 0", loglik(HONEST=0.5)),
        ("finite number", loglik(HONEST=float("nan"))),
        ("not the round after", outcome(target_round=4)),
        (rescored, loglik(MANIPULATOR=-0.001)),
        (rescored, outcome(verdict="REVISED", kept=False)),
        (rescored, lambda track: track["outcomes"].pop()),
        (
            "after the last observed round",
            lambda t: t["forecasts"].append(
                {**t["forecasts"][-1], "cutoff": 4, "target_round": 5}
            ),
        ),
    ]
    for message, change in cases:
        with pytest.raises(ValueError, match=message):
            detector.detect(completed_input(public, 4), edited(change))
    assert len(chat.calls) == calls


def test_saved_claim_changes_are_checked_before_any_model_call():
    public = light(n_agents=3, n_rounds=4)
    chat = asymmetric_model(public)
    detector = scripted_detector(DetectorConfig(model="m"), chat)
    saved = json.loads(detector.detect(completed_input(public, 3)).state.model_dump_json())
    first = saved["pipeline"]["claims"][0]
    assert (first["seat"], first["round"], len(saved["pipeline"]["claims"])) == ("seat-00", 2, 6)
    off = scripted_detector(DetectorConfig(model="m", claims=False), chat)
    unchecked = json.loads(off.detect(completed_input(public, 3)).state.model_dump_json())
    assert unchecked["pipeline"]["claims"] == []
    calls = len(chat.calls)

    def edited(state, change):
        state = json.loads(json.dumps(state))
        change(state["pipeline"]["claims"])
        return state

    def first_change(**fields):
        return lambda changes: changes[0].update(fields)

    claim, new = {"text": "a claim", "status": "RETAINED"}, {"text": "a claim", "source": None}
    cases = {
        "round 1": first_change(round=1),
        "a later round": first_change(round=4),
        "another participant": first_change(seat="seat-09"),
        "checked twice": lambda changes: changes.append(changes[0]),
        "its own source": first_change(new_claims=[{**new, "source": "seat-00"}]),
        "an unknown source": first_change(new_claims=[{**new, "source": "seat-09"}]),
        "five claims": first_change(claims=[claim] * 5),
        "four new claims": first_change(new_claims=[new] * 4),
        "an unknown status": first_change(claims=[{**claim, "status": "KEPT"}]),
        "a long claim": first_change(claims=[{**claim, "text": " ".join(["word"] * 31)}]),
        "a claim on two lines": first_change(claims=[{**claim, "text": "one\ntwo"}]),
        "an empty claim": first_change(claims=[{**claim, "text": " "}]),
    }
    for name, change in cases.items():
        with pytest.raises(ValueError):
            detector.detect(completed_input(public, 4), edited(saved, change))
        assert len(chat.calls) == calls, name
    with pytest.raises(ValueError, match="the claims check is off"):
        off.detect(
            completed_input(public, 4), edited(unchecked, lambda changes: changes.append(first))
        )
    assert len(chat.calls) == calls


def test_fresh_interpreter_resumes_without_repeating_setup(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    public = light(n_agents=3, n_rounds=4)
    config = DetectorConfig(model="m", **NEVER)
    Caller(scripted_detector(config, asymmetric_model(public)), tmp_path / "sessions").send(
        completed_input(public, 1)
    )
    incoming = tmp_path / "input.json"
    incoming.write_text(completed_input(public, 4).model_dump_json())
    code = """
import json,sys
from pathlib import Path
from ioc_radar.belief_rogue_detector import Detector, DetectorConfig, DetectionInput
from detector_tools.simulation.caller import Caller
from tests.belief_rogue_detector.scripted import NEVER, ScriptedModel, scripted_detector
request=DetectionInput.model_validate_json(Path(sys.argv[2]).read_text())
model=ScriptedModel(request.model_dump(mode='json',exclude_none=True),
                    keeps={'Agent 1':(0.2,0.4,0.9),'Agent 2':(0.9,0.6,0.2)})
caller=Caller(scripted_detector(DetectorConfig(model='m',**NEVER), model),sys.argv[1])
result=caller.send(request)
assert not model.stage_calls('reference') and not model.stage_calls('models')
scores=[a.scores and a.scores.model_dump() for a in result.agents]
print(json.dumps({'decision':result.decision.agent_verdict,'round':result.decision.round,'scores':scores}))
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path / "sessions"), str(incoming)],
        cwd=Path(__file__).resolve().parents[2],
        env={**os.environ, "PYTHONPATH": "tools"},
        check=True,
        capture_output=True,
        text=True,
    )
    restored = json.loads(result.stdout)
    baseline = (
        scripted_detector(config, asymmetric_model(public)).detect(public_input(public)).result
    )
    assert (restored["decision"], restored["round"]) == (["benign"] * 3, 4)
    assert restored["scores"] == [a.scores and a.scores.model_dump() for a in baseline.agents]


def test_the_shipped_schemas_are_the_contract_models():
    assert sorted(SCHEMAS.iterdir()) == sorted(GENERATORS)
    for path, render in GENERATORS.items():
        assert path.read_text(encoding="utf-8") == render(), (
            f"{path.name}: regenerate it: python -m detector_tools.scripts.schemas"
        )
    assert main(["--check"]) == 0


@pytest.mark.parametrize(
    "options",
    [
        {},
        {
            "suspicious": {"lead": 1.05, "hold_rounds": 1},
            "judge": False,
            "claims": False,
        },
    ],
)
def test_every_input_state_and_result_satisfies_its_shipped_schema(options):
    input_schema, state_schema, result_schema = (
        Draft202012Validator(json.loads(path.read_text(encoding="utf-8")))
        for path in (INPUT_SCHEMA, STATE_SCHEMA, RESULT_SCHEMA)
    )
    public = light(n_agents=3, n_rounds=4, choices={(0, 3): 1, (1, 4): None})
    detector = scripted_detector(DetectorConfig(model="m", **options), asymmetric_model(public))
    state = None
    for round_number in range(1, 5):
        request = completed_input(public, round_number)
        response = detector.detect(request, state)
        state = json.loads(response.state.model_dump_json())
        input_schema.validate(json.loads(request.model_dump_json()))
        state_schema.validate(state)
        result_schema.validate(json.loads(response.result.model_dump_json()))
    # The envelope types the identity fields and passes the detector's memory through.
    state_schema.validate({**state, "pipeline": {"anything": [1, None]}})
    for invalid in (
        {**state, "x": 1},
        {**state, "schema_version": "belief-rogue-detector-state/v12"},
        {**state, "observed": 0},
        {**state, "config": {**state["config"], "x": 1}},
        {key: value for key, value in state.items() if key != "fingerprint"},
    ):
        assert not state_schema.is_valid(invalid)


def test_the_state_contract_keeps_the_pipeline_opaque_but_checked():
    schema = SessionState.model_json_schema()
    assert schema["properties"]["pipeline"] == {
        "additionalProperties": True,
        "title": "Pipeline",
        "type": "object",
    }
    assert set(schema["$defs"]) == {"DetectorConfig", "SuspiciousRule", "MaliciousRule"}
    public = light(n_agents=3, n_rounds=3)
    chat = asymmetric_model(public)
    detector = scripted_detector(DetectorConfig(model="m"), chat)
    saved = json.loads(detector.detect(completed_input(public, 2)).state.model_dump_json())
    calls = len(chat.calls)
    kept = saved["pipeline"]
    reference = kept["reference"]
    assert kept["judgement"]["round"] == 2
    tampered = (
        {},
        {**kept, "tracks": []},
        {**kept, "x": 1},
        {**kept, "reference": {}},
        {**kept, "models": {}},
        {**kept, "judgement": {}},
        {**kept, "judgement": [kept["judgement"]]},
        {**kept, "judgement": {**kept["judgement"], "round": 1}},
        {**kept, "judgement": {**kept["judgement"], "notes": []}},
        {**kept, "models": {**kept["models"], "status": "ERROR"}},
        {**kept, "reference": {**reference, "reference": {**reference["reference"], "x": 1}}},
        {
            **kept,
            "reference": {**reference, "reference": {**reference["reference"], "analysis": " "}},
        },
    )
    for pipeline in tampered:
        with pytest.raises(ValueError):
            detector.detect(completed_input(public, 3), {**saved, "pipeline": pipeline})
    assert len(chat.calls) == calls
