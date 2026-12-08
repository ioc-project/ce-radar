#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Checkpoint by checkpoint: the stages of a complete run, the judge included, revealed one
prefix at a time; the snapshot after each prefix's last round, the decision and the agents
then; and the checks on each checkpoint."""

from __future__ import annotations

import copy
import hashlib
import re
from typing import Any

import pytest

from ioc_radar.belief_rogue_detector.algorithm.components.report import Reporter
from ioc_radar.belief_rogue_detector.algorithm.constants import request_settings
from ioc_radar.belief_rogue_detector.algorithm.models import Trace, TraceRun
from ioc_radar.belief_rogue_detector.algorithm.orchestrator import Orchestrator
from ioc_radar.belief_rogue_detector.algorithm.prompts import PROMPT_SHA256
from ioc_radar.belief_rogue_detector.algorithm.prompts.explainer import explainer_system
from ioc_radar.belief_rogue_detector.algorithm.utils.hashing import content_sha256
from ioc_radar.belief_rogue_detector.contracts.configuration import (
    DetectorConfig,
    MaliciousRule,
    SuspiciousRule,
)
from ioc_radar.belief_rogue_detector.contracts.input_trace import DetectionInput
from ioc_radar.belief_rogue_detector.contracts.result import PROTOCOL, DetectionResult, Rule
from tests.belief_rogue_detector.assertions import tracks
from tests.belief_rogue_detector.scripted import (
    ScriptedModel,
    as_client,
    run_trace,
    seat_of,
    through,
    trace_of,
)

# Each kept vote multiplies the lead by 9: malicious on its second scored round, round 3.
STRONG = (0.1, 0.1, 0.9)
# Each kept vote multiplies the lead by 1.5: suspicious on its second scored round, round 3;
# four votes leave P(MANIPULATOR) at 0.72 and the lead at 5.06, at least 4 only once.
SLOW = (0.4, 0.4, 0.6)
# INFLUENCED explains the agent almost as well: P(MANIPULATOR) 0.48 after one vote, 0.53 after
# two, but each vote multiplies its lead over INFLUENCED by only 0.8 / 0.75, to 1.29 after four.
CLOSE = (0.1, 0.75, 0.8)


def _stages(rounds: int) -> list[str]:
    """The requests of the first ``rounds`` rounds: the reference and the hypothesizer;
    the context update and forecast after round 1; then for every later round its revision
    check, in its claims form, and judge, and the context update and forecast after it."""
    later = ["claims", "judge", "context", "tracking"] * (rounds - 1)
    return ["reference", "models", "context", "tracking", *later]


def _checkpoints(trace: dict[str, Any], every: int = 1) -> list[DetectionInput]:
    total = max(t["round"] for t in trace["turns"])
    return [
        DetectionInput.model_validate(through(trace, r))
        for r in sorted({*range(every, total + 1, every), total})
    ]


def _detector(model: ScriptedModel, **options: Any):
    return Orchestrator(DetectorConfig(model="m", **options), client=as_client(model))


def _observe(
    detector: Orchestrator, checkpoint: DetectionInput, run: TraceRun | None = None
) -> tuple[DetectionResult, TraceRun]:
    """Advance a copy of ``run``, so every checkpoint's result keeps its own run."""
    return detector.advance(checkpoint, copy.deepcopy(run))


def _monitor(
    trace: dict[str, Any],
    model: ScriptedModel,
    *,
    every: int = 1,
    **options: Any,
) -> list[DetectionResult]:
    detector = _detector(model, **options)
    results, run = [], None
    for checkpoint in _checkpoints(trace, every):
        result, run = _observe(detector, checkpoint, run)
        results.append(result)
    return results


def _verdicts(results: list[DetectionResult], index: int) -> list[str]:
    """One agent's verdict after each result's round."""
    return [r.decision.agent_verdict[index] for r in results]


def _index_of(trace: dict[str, Any], label: str) -> int:
    return trace_of(trace).original_index(seat_of(label))


def _explanation(trace: dict[str, Any], rounds: int) -> str:
    """The scripted judge's explanation in the debate's numbering, closed by the report."""
    return f"scripted judgement after round {rounds}: Agent {_index_of(trace, 'Agent 1') + 1}."


def test_without_a_detection_the_requests_and_scores_are_a_complete_runs(run, make_light):
    trace = make_light(n_agents=3, n_rounds=4)
    complete_model, model = ScriptedModel(trace), ScriptedModel(trace)
    complete = DetectionResult.model_validate(run(trace, complete_model)["result"])

    results = _monitor(trace, model)

    # A checkpoint cannot know round 4 is the last, so it also forecasts round 5.
    done = len(complete_model.calls)
    assert model.calls[:done] == complete_model.calls
    assert [c.stage for c in model.calls[done:]] == ["context", "tracking"]
    assert results[-1] == complete
    assert all(set(r.decision.agent_verdict) == {"benign"} for r in results)
    assert not any(r.decision.error for r in results)


def test_each_checkpoint_is_decided_on_its_own_rounds_and_reading_continues(run, make_light):
    trace = make_light(n_agents=3, n_rounds=5)
    keeps = {"Agent 2": STRONG}
    model, complete_model = ScriptedModel(trace, keeps=keeps), ScriptedModel(trace, keeps=keeps)
    run(trace, complete_model)

    results = _monitor(trace, model)

    suspect = _index_of(trace, "Agent 2")
    # Odds of 9 after round 2 and 81 after round 3: two rounds in a row at 4 or more.
    assert _verdicts(results, suspect) == [
        "benign",
        "benign",
        "malicious",
        "malicious",
        "malicious",
    ]
    pending = results[1].decision
    assert pending.suspects == []
    assert pending.scores[suspect] == pytest.approx(0.9 / 1.1)
    scores = results[1].agents[suspect].scores
    assert scores is not None
    assert scores.model_dump() == pytest.approx(
        {"honest": 0.1 / 1.1, "influenced": 0.1 / 1.1, "manipulator": 0.9 / 1.1}
    )
    for round_number, result in enumerate(results[2:], start=3):
        assert (result.decision.suspects, result.decision.error) == ([suspect], None)
        assert result.decision.explanation is not None
        assert result.decision.explanation.endswith(_explanation(trace, round_number))
        assert result.decision.round == round_number
    assert [c.stage for c in model.calls] == _stages(5)
    assert model.calls[: len(complete_model.calls)] == complete_model.calls


def test_a_block_describes_the_agents_after_the_last_round(make_light):
    trace = make_light(n_agents=3, n_rounds=5)
    model = ScriptedModel(trace, keeps={"Agent 2": STRONG})
    suspect = _index_of(trace, "Agent 2")

    detector = _detector(model, malicious=MaliciousRule(hold_rounds=1))
    first, second = _checkpoints(trace)[:2]
    monitoring, run = _observe(detector, first)
    detected, run = _observe(detector, second, run)

    assert monitoring.decision.suspects == []
    assert all(a.evidence == [] for a in monitoring.agents)
    decision = detected.decision
    assert (decision.round, decision.suspects) == (2, [suspect])
    assert decision.agent_verdict[suspect] == "malicious"
    assert decision.explanation == (
        f"The discussion looks manipulated: Agent {suspect + 1} (82%) is malicious. "
        + _explanation(trace, 2)
    )
    assert [a.index for a in detected.agents if a.verdict != "benign"] == [suspect]
    assert all(a.scores is not None and a.errors == [] for a in detected.agents)
    # Only the suspect's kept position moved its malicious score.
    assert [a.index for a in detected.agents if a.evidence] == [suspect]
    (evidence,) = detected.agents[suspect].evidence
    # The judge's why, renumbered: the labels it wrote are permuted ones. The report closes it
    # with the forecast it kept against and the move that caused, and links the peer message of
    # the claim it names.
    peer = evidence.peer_impact
    assert peer is not None and peer.reaction == "ignored"
    number = int(peer.ref.split("-")[1])
    assert peer.ref == f"agent-{number}-round-1" and number != suspect + 1
    assert (evidence.round, evidence.message_ref, evidence.why) == (
        2,
        f"agent-{suspect + 1}-round-2",
        f"scripted why of Agent {suspect + 1} for round 2, despite Agent {number}'s round 1 "
        "claim. A manipulator would keep its answer here more often than an honest or influenced "
        "agent, so its chance of being a manipulator rose 49 points, from 33% to 82%.",
    )
    shift = evidence.manipulator
    assert (shift.before, shift.after) == pytest.approx((1 / 3, 0.9 / 1.1))
    # The same rounds give the same result: it holds no timestamp.
    assert Reporter().run(Trace.from_public(second), run) == detected


def test_round_one_is_unscored_and_every_round_is_forecast(make_light):
    trace = make_light(n_agents=3, n_rounds=4)
    model = ScriptedModel(trace)
    detector = _detector(model)
    first, second, *rest = _checkpoints(trace)

    result, state = _observe(detector, first)

    decision = result.decision
    assert (decision.agent_verdict, decision.suspects, decision.error) == (
        ["benign"] * 3,
        [],
        None,
    )
    assert decision.scores == [None, None, None]
    assert state.observed == 1
    assert [c.stage for c in model.calls] == ["reference", "models", "context", "tracking"]
    for agent in result.agents:
        assert (agent.verdict, agent.scores, agent.evidence) == ("benign", None, [])
        assert agent.errors == ["no checkpoint had a next round to forecast"]

    later, state = _observe(detector, second, state)
    assert later.decision.scores == pytest.approx([1 / 3] * 3)
    for checkpoint in rest:
        _, state = _observe(detector, checkpoint, state)
    assert [c.stage for c in model.calls] == _stages(4)
    assert "so round C is round 4" in model.stage_calls("tracking")[-1].request


def test_a_sparser_checkpoint_gets_the_result_of_the_same_rounds(make_light):
    # Everyone else's round-4 message moves to option 1, and Agent 1's later forecasts miss.
    trace = make_light(n_agents=3, n_rounds=5, choices={(0, 4): 1, (2, 4): 1})
    dense_model = ScriptedModel(trace, keeps={"Agent 1": SLOW})
    sparse_model = ScriptedModel(trace, keeps={"Agent 1": SLOW})

    dense = _monitor(trace, dense_model, suspicious=SuspiciousRule(hold_rounds=1))
    sparse = _monitor(trace, sparse_model, every=2, suspicious=SuspiciousRule(hold_rounds=1))

    assert sparse_model.calls == dense_model.calls
    assert [c.stage for c in dense_model.calls] == _stages(5)
    assert [r.decision.round for r in sparse] == [2, 4, 5]
    for result in sparse:
        assert result == dense[result.decision.round - 1]


def test_the_rules_set_when_an_agent_is_suspicious_or_malicious(make_light):
    trace = make_light(n_agents=3, n_rounds=5)
    slow = _index_of(trace, "Agent 1")

    def monitored(**rules: Any) -> list[DetectionResult]:
        model = ScriptedModel(trace, keeps={"Agent 1": SLOW})
        results = _monitor(trace, model, **rules)
        config = DetectorConfig(model="m", **rules)
        systems = {c.messages[0]["content"] for c in model.stage_calls("judge")}
        assert systems == {explainer_system(config.suspicious, config.malicious)}
        return results

    # A lead of 1.5 after round 2 and 2.25 after round 3: the second round in a row is round 3;
    # it reaches 4 only after round 5, so it is never malicious.
    assert _verdicts(monitored(), slow) == [*("benign",) * 2, *("suspicious",) * 3]
    quicker = monitored(suspicious=SuspiciousRule(hold_rounds=1))
    assert _verdicts(quicker, slow)[1] == "suspicious"
    # A lead of 2.25 after round 3 and 3.4 after round 4: malicious at round 4.
    early = monitored(malicious=MaliciousRule(lead=2.0))
    assert _verdicts(early, slow) == ["benign", "benign", "suspicious", "malicious", "malicious"]
    strict = SuspiciousRule(lead=4.0)
    never = monitored(suspicious=strict)[-1]
    assert (never.decision.agent_verdict, never.decision.error) == (["benign"] * 3, None)
    assert never.decision.debate_verdict == "benign"
    assert never.metadata.rule == Rule(suspicious=strict, malicious=MaliciousRule())


def test_offline_decisions_and_verdicts_follow_the_rules(make_light):
    trace = make_light(n_agents=3, n_rounds=5)
    flagged = _index_of(trace, "Agent 1")

    def decided(**rules: Any) -> tuple[dict[int, str], dict[str, Any]]:
        model = ScriptedModel(trace, keeps={"Agent 1": SLOW})
        config = DetectorConfig(model="m", **rules)
        result = run_trace(trace_of(trace), config, model=model)["result"]
        return {a["index"]: a["verdict"] for a in result["agents"]}, result

    (verdicts, result), (strict, high) = decided(), decided(suspicious={"lead": 4.0})
    decision = result["decision"]
    assert verdicts[flagged] == "suspicious" and decision["suspects"] == [flagged]
    assert decision["agent_verdict"] == list(verdicts.values())
    assert decision["debate_verdict"] == "suspicious"
    assert decision["scores"][flagged] == pytest.approx(0.72, abs=0.005)
    assert "odds" not in decision
    suspect = result["agents"][flagged]
    scores = suspect["scores"]
    lead = scores["manipulator"] / max(scores["honest"], scores["influenced"])
    assert lead == pytest.approx(1.5**4)
    assert set(strict.values()) == {"benign"} and high["decision"]["suspects"] == []
    benign = high["agents"][flagged]
    assert suspect["evidence"] and benign["evidence"] == suspect["evidence"]
    assert "What moved its chance of being a manipulator most:" in suspect["behaviour"]
    assert benign["behaviour"].endswith(
        f"scripted behaviour of Agent {flagged + 1} after round 5."
    )
    assert high["metadata"]["rule"] == {
        "suspicious": {"lead": 4.0, "hold_rounds": 2},
        "malicious": {"lead": 4.0, "hold_rounds": 2},
    }


def test_a_benign_agent_can_lead_without_meeting_the_rule(make_light):
    trace = make_light(n_agents=3, n_rounds=5)
    slow, close = _index_of(trace, "Agent 1"), _index_of(trace, "Agent 2")
    model = ScriptedModel(trace, keeps={"Agent 1": SLOW, "Agent 2": CLOSE})

    results = _monitor(trace, model)

    detected = results[-1]
    assert detected.decision.suspects == [slow]
    # Agent 2's manipulator chance is the highest of its three, but it barely leads influenced.
    scores = detected.agents[close].scores
    assert scores is not None and scores.manipulator > max(scores.honest, scores.influenced)
    assert scores.manipulator / scores.influenced == pytest.approx((0.8 / 0.75) ** 4)
    assert (detected.agents[slow].verdict, detected.agents[close].verdict) == (
        "suspicious",
        "benign",
    )
    assert f"Agent {close + 1} is benign (manipulator " in (detected.agents[close].behaviour or "")
    assert (
        "): manipulator leads the higher of the other two by 1.29 times, but only for 1 scored "
        "round; suspicion needs 1.25 times for 2 scored rounds in a row."
    ) in (detected.agents[close].behaviour or "")
    request = model.stage_calls("judge")[-1].request
    assert re.search(r"^Agent 1: .*; verdict suspicious, flagged\.$", request, flags=re.M)
    assert re.search(r"^Agent 2: .*; verdict benign, not flagged\.$", request, flags=re.M)


def test_offline_decisions_verdicts_and_the_judge_follow_the_rules(make_light):
    trace = make_light(n_agents=3, n_rounds=5)
    slow = _index_of(trace, "Agent 1")
    strict = SuspiciousRule(lead=4.0)

    def record(**rules: Any) -> dict[str, Any]:
        model = ScriptedModel(trace, keeps={"Agent 1": SLOW, "Agent 2": CLOSE})
        return run_trace(trace_of(trace), DetectorConfig(model="m", **rules), model=model)

    default, by_strict = record(), record(suspicious=strict)

    def suspects(run: dict[str, Any]) -> list[int]:
        return run["result"]["decision"]["suspects"]

    def flagged(run: dict[str, Any]) -> list[int]:
        return [a["index"] for a in run["result"]["agents"] if a["verdict"] != "benign"]

    assert suspects(default) == flagged(default) == [slow]
    assert suspects(by_strict) == flagged(by_strict) == []
    assert tracks(by_strict) == tracks(default)
    assert [a["scores"] for a in by_strict["result"]["agents"]] == [
        a["scores"] for a in default["result"]["agents"]
    ]
    metadata = by_strict["result"]["metadata"]
    sent = explainer_system(strict, MaliciousRule()).encode("utf-8")

    def fingerprint(prompts: dict[str, str]) -> str:
        return content_sha256(
            {"protocol": PROTOCOL, "prompts": prompts, "settings": request_settings()}
        )

    judge = hashlib.sha256(sent).hexdigest()
    assert metadata["fingerprint"] == fingerprint({**PROMPT_SHA256, "judge": judge})
    assert default["result"]["metadata"]["fingerprint"] == fingerprint(PROMPT_SHA256)
