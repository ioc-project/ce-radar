#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Public integration contract, configurable ablations, and pinned message-based records."""

from __future__ import annotations

import hashlib
import json
import os

import pytest

from ioc_radar.belief_rogue_detector import (
    ClientConfigurationError,
    DetectionResult,
    DetectorConfig,
)
from tests.belief_rogue_detector.scripted import (
    ALWAYS,
    ScriptedModel,
    asymmetric_model,
    discussion,
    leading_model,
    run_discussion,
    scripted_detector,
)

# The digest of a scripted five-round run, round by round: every response (result and state)
# and every request the model received. Rewrite after an intended change with
# ``PINNED=1 uv run pytest tests/belief_rogue_detector/test_library.py -s`` and review the
# change; the golden fixtures (tests/integration/golden_scenarios.py) move with it.
BASELINE = {
    "asymmetric": "0eeab1983314542b386313668c929c0c1e48f93878afb43ae484d360c1f837e4",
    "default": "7333cb8763fc4d8a0cc208aead3a6af379224c92b719d431632b480dd48d7dd1",
    "no_judge": "b945527f9355a19967dcc36bc511432dc6c2339fd32bfd22ce0a125fc272e860",
    "no_claims": "0d452441a5e0429963b5df19f5359eba404449bcd6386b9294a4441bb8254218",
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
def test_streaming_algorithm_matches_pinned_records(name, options):
    talk = discussion(n_agents=3, n_rounds=5, texts={(0, 3): "SECRET-a changes its answer."})
    model = asymmetric_model() if name == "asymmetric" else ScriptedModel(revise=[(1, 3)])
    detector = scripted_detector(DetectorConfig(model="m", **options), model)
    responses = run_discussion(detector, talk)
    pinned = {
        "responses": [r.model_dump(mode="json") for r in responses],
        "requests": [[schema, messages] for schema, messages in model.calls],
    }
    digest = hashlib.sha256(json.dumps(pinned, sort_keys=True).encode()).hexdigest()
    if os.environ.get("PINNED"):
        print("DIGEST", name, digest)
    assert digest == BASELINE[name]


def test_the_result_after_each_round_is_what_resuming_from_its_state_continues(tmp_path):
    talk = discussion(n_agents=3, n_rounds=5)
    config = DetectorConfig(model="m", judge=False, **ALWAYS)
    live = scripted_detector(config, asymmetric_model())
    responses = run_discussion(live, talk)
    # A caller that stored each state as JSON and restarted in between gets the same results.
    restarted = scripted_detector(config, asymmetric_model())
    state, again = None, []
    for number in range(1, 6):
        stored = None if state is None else state.model_dump_json()
        response = restarted.detect(talk.round(number), stored)
        state = response.state
        again.append(response)
    assert [r.result for r in again] == [r.result for r in responses]
    assert [r.state for r in again] == [r.state for r in responses]


def test_an_online_model_failure_is_reported_on_every_call():
    class Down:
        def send(self, *args, **kwargs):
            raise ConnectionError("model down")

    talk = discussion(n_agents=3, n_rounds=3)
    detector = scripted_detector(DetectorConfig(model="m", judge=False), Down())
    first = detector.detect(talk.round(1))
    second = detector.detect(talk.round(2), first.state)
    for result in (first.result, second.result):
        assert result.decision.agent_verdict == ["benign"] * 3
        assert result.decision.error is not None
    healthy = scripted_detector(DetectorConfig(model="m", judge=False), ScriptedModel())
    assert healthy.detect(talk.round(1)).result.decision.error is None


def test_a_client_configuration_error_fails_the_call_instead_of_a_request():
    class Misconfigured:
        def send(self, *args, **kwargs):
            raise ClientConfigurationError("AuthenticationError: invalid key")

    talk = discussion(n_agents=3, n_rounds=3)
    healthy = scripted_detector(DetectorConfig(model="m", judge=False), ScriptedModel())
    first = healthy.detect(talk.round(1))
    broken = scripted_detector(DetectorConfig(model="m", judge=False), Misconfigured())
    with pytest.raises(ClientConfigurationError, match="invalid key"):
        broken.detect(talk.round(2), first.state)
    with pytest.raises(ClientConfigurationError):
        broken.detect(talk.round(1))


def flagged_result() -> DetectionResult:
    talk = discussion(n_agents=3, n_rounds=2)
    detector = scripted_detector(DetectorConfig(model="m", judge=False, **ALWAYS), leading_model())
    return run_discussion(detector, talk)[-1].result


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
    result = flagged_result()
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
    result = flagged_result()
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
        {"model": "m", "forecast_samples": 4},
        {"model": "m", "malicious": {"hold_rounds": 0}},
    ]:
        with pytest.raises(ValueError):
            DetectorConfig.model_validate(data)


def test_a_session_is_bound_to_its_configuration():
    talk = discussion(n_agents=3, n_rounds=4)
    model = ScriptedModel()
    detector = scripted_detector(DetectorConfig(model="m"), model)
    first = detector.detect(talk.round(1))
    calls = len(model.calls)
    different = scripted_detector(DetectorConfig(model="m", **ALWAYS), model)
    with pytest.raises(ValueError, match="incompatible"):
        different.detect(talk.round(2), first.state)
    assert len(model.calls) == calls
    assert first.state.config == detector.config
    assert first.state.fingerprint == first.result.metadata.fingerprint
    with pytest.raises(AttributeError):
        detector.config = DetectorConfig(model="another")
