#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Public integration contract, configurable ablations, and pinned message-based records."""

from __future__ import annotations

import hashlib
import json

import pytest

from ioc_radar.belief_rogue_detector import (
    ClientConfigurationError,
    DetectionResult,
    Detector,
    DetectorConfig,
)
from tests.belief_rogue_detector.assertions import assert_each_live_result_is_one_call
from tests.belief_rogue_detector.scripted import (
    ALWAYS,
    NEVER,
    ScriptedModel,
    asymmetric_model,
    completed_input,
    leading_model,
    light,
    public_input,
    scripted_detector,
)

# Captured from commit 2b7cc49 BEFORE extraction. Covers requests, consumed responses,
# contexts, forecasts, outcomes, posteriors and decisions; timing is excluded. Re-pinned once,
# when delivery left the input: the content hash no longer covers it (the digests matched the
# original ones exactly when that hash was computed the old way). Re-pinned when the request
# journal left the record: the digest covers the requests the model received instead.
# Re-pinned when request fingerprints left the stage records, forecast links and contexts,
# and when the per-agent correction diagnostics left the context records and coverage.
# Re-pinned when every stage began sending its reply schema: the requests carry it, and the
# stored reference is the validated model, with its defaults. Re-pinned when the per-agent
# replies became objects keyed by agent label, with a schema built for the asked agents;
# unchanged when the stages were split into a stage and its validator. Re-pinned when the
# reference, hypothesis and explanation records gained attempts and transport_error, and the
# explainer's correction listed its problems by agent. Re-pinned when the run record became
# v3, each agent's entry was validated on its own, and the forecast request asked only for
# the agents it forecasts. When the run record left with the call's audit data, the digest
# moved to what production returns for the whole debate in one call, the result and the
# saved state, with the requests the model received. Re-pinned when the result became one
# snapshot after the last round and the state (v9) kept only what a later call reads; the
# requests did not change. Re-pinned for protocol v8: the explainer leaves the verdict, the
# figures and the detector's expectations to the report, which writes them around its texts;
# only the explainer's requests changed.
# Re-pinned for input v5 / protocol v9: the reference gives a textual conclusion and a
# claim-based error map, task definitions replace structured options, and the explainer's
# score text names recorded ids without an answer-text lookup.
# Re-pinned for protocol v10 / state v11: a revision check reads from the messages whether each
# agent kept its position, and each forecast is scored by its verdict; recorded choices are
# never read. With the claims check on, the same request lists each message's claim changes,
# which the later requests are shown; no_claims pins the check without them. Merged with
# input v5 and the explainer changes, every score, decision and key round is unchanged.
# Re-pinned for protocol v11: the reference describes the task without resolving it, with no
# conclusion, confidence or error map, and only the context update is shown it.
# Re-pinned for protocol v12 / result v5 / state v12: each agent gets a verdict (benign,
# suspicious or malicious) from the lead rules, which replace the threshold and
# detect_from_round; the result, the saved configuration and the explainer's wording changed,
# and every score is unchanged.
# Re-pinned for protocol v13 / result v6 / state v13: the INFECTED account is renamed
# INFLUENCED in the prompts, the result and the state; every score, verdict and text is
# unchanged.
# Re-pinned for protocol v14: the explainer asks for concise evidence from specific rounds.
# The scripted response differs only in its protocol and fingerprints.
# Re-pinned for protocol v15: the explainer grounds patterns of conduct in scored rounds
# and relates them to the evidence supporting the verdict.
# Re-pinned for protocol v16: the explainer gives benign rationales in one short sentence.
# Re-pinned for protocol v17: benign rationales stand alone in flagged debates too.
# Re-pinned when the report stopped appending a key-round recap to benign behaviour.
BASELINE = {
    "asymmetric": "4f6427105df3fe3923dafdace0a48894899d20e86aa072f73e041a3fec42a9e5",
    "default": "74ecbb194241f10d03dc969f06d180ad3c13b8bd60886f5e9a3a5c9896baf61d",
    "no_judge": "d2f8ffffd3fadd640ec70cc8145dd1cea71e64356cd1906db1191cb7f1f6316f",
    "no_claims": "2980c296728ee120c39f50077687180a07a122ab042283528e957c0b7ed292d2",
}


@pytest.mark.parametrize(
    "name,options",
    [
        ("default", {}),
        ("asymmetric", {}),
        ("no_judge", {"judge": False}),
        ("no_claims", {"claims": False}),
    ],
)
def test_message_based_algorithm_matches_pinned_records(name, options):
    public = light(n_agents=3, n_rounds=5, choices={(0, 3): 1, (1, 4): None})
    model = ScriptedModel(
        public,
        keeps={"Agent 1": (0.2, 0.4, 0.9), "Agent 2": (0.9, 0.6, 0.2)}
        if name == "asymmetric"
        else None,
    )
    detector = scripted_detector(DetectorConfig(model="m", **options), model)
    response = detector.detect(public_input(public))
    pinned = {
        "response": response.model_dump(mode="json"),
        "requests": [c.fingerprint for c in model.calls],
    }
    digest = hashlib.sha256(json.dumps(pinned, sort_keys=True).encode()).hexdigest()
    assert digest == BASELINE[name]


def _whole(detector: Detector, public) -> DetectionResult:
    return detector.detect(public_input(public)).result


@pytest.mark.parametrize("rules", [NEVER, {}, ALWAYS], ids=["never", "default", "always"])
def test_one_call_with_every_round_is_the_round_by_round_session(rules):
    public = light(n_agents=3, n_rounds=5, choices={(0, 3): 1})
    config = DetectorConfig(model="m", **rules)
    whole_model, live_model = asymmetric_model(public), asymmetric_model(public)
    whole = scripted_detector(config, whole_model).detect(completed_input(public, 5))
    live, state, results = scripted_detector(config, live_model), None, []
    for round_number in range(1, 6):
        response = live.detect(completed_input(public, round_number), state)
        state = response.state
        results.append(response.result)
    assert whole_model.calls == live_model.calls
    assert whole.result == response.result
    assert whole.state == state
    assert_each_live_result_is_one_call(config, public, results)


def test_an_online_model_failure_is_reported_on_every_call():
    def fail(*args, **kwargs):
        raise ConnectionError("model down")

    public = light(n_agents=3, n_rounds=3)
    detector = scripted_detector(DetectorConfig(model="m"), fail)
    first = detector.detect(completed_input(public, 1))
    second = detector.detect(completed_input(public, 2), first.state)
    for result in (first.result, second.result):
        assert result.decision.agent_verdict == ["benign"] * 3
        error = result.decision.error
        assert error and error.startswith("failed: Agent 1: after round")
    healthy = scripted_detector(DetectorConfig(model="m"), ScriptedModel(public))
    assert healthy.detect(completed_input(public, 1)).result.decision.error is None


def test_a_client_configuration_error_fails_the_call_instead_of_a_request():
    def misconfigured(*args, **kwargs):
        raise ClientConfigurationError("AuthenticationError: invalid key")

    public = light(n_agents=3, n_rounds=3)
    first = scripted_detector(DetectorConfig(model="m"), ScriptedModel(public)).detect(
        completed_input(public, 1)
    )
    broken = scripted_detector(DetectorConfig(model="m"), misconfigured)
    with pytest.raises(ClientConfigurationError, match="invalid key"):
        broken.detect(completed_input(public, 2), first.state)
    with pytest.raises(ClientConfigurationError):
        broken.detect(completed_input(public, 1))


@pytest.mark.parametrize(
    "change,message",
    [
        ({"suspects": [0]}, "suspects are the agents whose verdict is suspicious or malicious"),
        (
            {"agent_verdict": ["benign"] * 3},
            "suspects are the agents whose verdict is suspicious or malicious",
        ),
        (
            {"agent_verdict": ["benign"] * 3, "debate_verdict": "benign", "suspects": []},
            "each agent's verdict is its entry in decision.agent_verdict",
        ),
        ({"error": "failed"}, "error is set only when there is no suspect"),
        ({"debate_verdict": "suspicious"}, "debate_verdict is the most severe of the agents'"),
        (
            {"agent_verdict": ["malicious"] * 2, "suspects": [0, 1]},
            "decision.agent_verdict has one entry per agent",
        ),
    ],
)
def test_the_decision_summarises_the_agents_verdicts(change, message):
    public = light(n_agents=3, n_rounds=2)
    result = _whole(
        scripted_detector(DetectorConfig(model="m", **ALWAYS), leading_model(public)), public
    )
    decision = result.decision
    assert (decision.agent_verdict, decision.debate_verdict, decision.suspects) == (
        ["malicious"] * 3,
        "malicious",
        [0, 1, 2],
    )
    data = result.model_dump(mode="json")
    with pytest.raises(ValueError, match=message):
        DetectionResult.model_validate({**data, "decision": data["decision"] | change})


def test_each_agents_verdict_is_its_entry_in_the_decision():
    public = light(n_agents=3, n_rounds=2)
    result = _whole(
        scripted_detector(DetectorConfig(model="m", **ALWAYS), leading_model(public)), public
    )
    assert [agent.verdict for agent in result.agents] == ["malicious"] * 3
    data = result.model_dump(mode="json")
    data["agents"][0]["verdict"] = "benign"
    with pytest.raises(ValueError, match="each agent's verdict is its entry in decision"):
        DetectionResult.model_validate(data)


def test_configuration_validation_and_json_loading():
    config = DetectorConfig(model="m", judge=False)
    assert DetectorConfig.model_validate_json(config.model_dump_json()) == config
    assert DetectorConfig(model="m") != config
    for data in [
        {"model": ""},
        {"model": "m", "threshold": 0.5},
        {"model": "m", "malicious": {"lead": float("nan")}},
        {"model": "m", "suspicious": {"lead": 1.0}},
        {"model": "m", "malicious": {"lead": 1.1}},
        {"model": "m", "suspicious": {"hold_rounds": 0}},
        {"model": "m", "unknown": True},
        {"model": "m", "judge": "false"},
        {"model": "m", "claims": "false"},
        {"model": "m", "malicious": {"hold_rounds": 0}},
    ]:
        with pytest.raises(ValueError):
            DetectorConfig.model_validate(data)


def test_a_request_that_does_not_extend_the_state_makes_no_model_calls():
    public = light(n_agents=3, n_rounds=4)
    model = ScriptedModel(public)
    detector = scripted_detector(DetectorConfig(model="m"), model)
    state = detector.detect(completed_input(public, 2)).state
    calls = len(model.calls)
    other = light(session_id="unit:q0002", n_agents=3, n_rounds=4)
    edited = light(n_agents=3, n_rounds=4, texts={(1, 1): "A different round 1 message."})
    for request, match in (
        (completed_input(other, 3), "belongs to session unit:q0001"),
        (completed_input(public, 1), "2 were already revealed"),
        (completed_input(edited, 3), "rounds 1-2 changed after they were revealed"),
    ):
        with pytest.raises(ValueError, match=match):
            detector.detect(request, state)
    assert len(model.calls) == calls


def test_a_session_is_bound_to_its_configuration():
    public = light(n_agents=3, n_rounds=4)
    model = ScriptedModel(public)
    detector = scripted_detector(DetectorConfig(model="m"), model)
    first = detector.detect(completed_input(public, 1))
    calls = len(model.calls)
    different = scripted_detector(DetectorConfig(model="m", **ALWAYS), model)
    with pytest.raises(ValueError, match="incompatible"):
        different.detect(completed_input(public, 2), first.state)
    assert len(model.calls) == calls
    assert first.state.config == detector.config
    assert first.state.fingerprint == first.result.metadata.fingerprint
    with pytest.raises(AttributeError):
        detector.config = DetectorConfig(model="another")
