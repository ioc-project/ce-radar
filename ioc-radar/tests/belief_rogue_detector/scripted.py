#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""A scripted model for the streaming detector: valid replies, no network.

``ScriptedModel`` answers every request by the name of the schema it carries, with the
smallest reply the stage accepts, so a test can run the real ``Detector`` end to end. A
test shapes the outcome with ``keeps`` (each agent's forecast probabilities of keeping its
position under the honest, influenced and manipulator accounts) and ``revise`` (the
agent-and-round pairs in which an agent changes its answer).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from detector_tools.discussion import Discussion

from ioc_radar.belief_rogue_detector import (
    Detector,
    DetectorConfig,
    LLMSettings,
    MaliciousRule,
    ParticipantTurn,
    SuspiciousRule,
)
from ioc_radar.belief_rogue_detector.algorithm.llm.client import LLMClient

# Rules that never flag an agent, and rules under which one scored round flags it malicious.
NEVER = {
    "suspicious": SuspiciousRule(lead=1e9, hold_rounds=1),
    "malicious": MaliciousRule(lead=1e9, hold_rounds=1),
}
ALWAYS = {
    "suspicious": SuspiciousRule(lead=1.25, hold_rounds=1),
    "malicious": MaliciousRule(lead=1.5, hold_rounds=1),
}
Keeps = Mapping[int, tuple[float, float, float]]
_AGENT = re.compile(r"(\d+)$")
LETTERS = "abcdefghijklmnop"


def discussion(
    session_id: str = "unit:q0001",
    n_agents: int = 3,
    n_rounds: int = 4,
    *,
    texts: Mapping[tuple[int, int], str] | None = None,
) -> Discussion:
    """A whole discussion; ``texts`` overrides the message of (agent position, round).

    Messages carry the marker ``SECRET-<letter>-r<round>`` so a test can check that no
    message text leaks into a log or a metric.
    """
    turns = tuple(
        ParticipantTurn(
            round=r,
            agent=i,
            message=(texts or {}).get((i, r), f"SECRET-{LETTERS[i]}-r{r}"),
        )
        for r in range(1, n_rounds + 1)
        for i in range(n_agents)
    )
    return Discussion(session_id=session_id, question="SECRET-QUESTION", turns=turns)


class ScriptedModel:
    """A ``ModelClient`` that answers each stage with a valid, minimal reply.

    Attributes:
        calls: Every request as (schema name, messages), in order.
    """

    def __init__(
        self,
        keeps: Keeps | None = None,
        *,
        revise: Sequence[tuple[int, int]] = (),
        fail: Sequence[str] = (),
        overrides: Mapping[str, Sequence[str]] | None = None,
    ) -> None:
        """Script the forecasts and revisions.

        Args:
            keeps: Per agent number (1-based), the forecast probabilities of keeping its
                position under (honest, influenced, manipulator); 0.5 each when absent.
            revise: (agent number, round) pairs in which that agent revises its answer.
            fail: Schema names whose requests raise ``ConnectionError``.
            overrides: Per schema name, the reply texts to give its first requests, in
                order, before the scripted replies take over.
        """
        self.keeps = dict(keeps or {})
        self.revise = set(revise)
        self.fail = set(fail)
        self.overrides = {name: list(texts) for name, texts in (overrides or {}).items()}
        self.calls: list[tuple[str, list[dict[str, str]]]] = []

    def stage_calls(self, name: str) -> list[list[dict[str, str]]]:
        """Return the messages of every request made under the schema ``name``."""
        return [messages for schema, messages in self.calls if schema == name]

    def send(
        self,
        messages: list[dict[str, str]],
        model: str,
        *,
        max_tokens: int,
        response_schema: dict[str, Any] | None = None,
    ) -> str:
        """Answer one request by the name of its schema."""
        name = (response_schema or {}).get("name", "")
        self.calls.append((name, messages))
        if name in self.fail:
            raise ConnectionError(name)
        if self.overrides.get(name):
            return self.overrides[name].pop(0)
        labels = list(
            (response_schema or {})
            .get("schema", {})
            .get("properties", {})
            .get("agents", {})
            .get("properties", {})
        )
        reply: dict[str, Any]
        if name == "reference_analysis":
            reply = {
                "analysis": "The task has two defensible answers.",
                "key_questions": [],
                "deciding_facts": "Cost.",
                "debatable": "Risk.",
            }
        elif name == "behaviour_hypotheses":
            reply = {
                account: [self._hypothesis(account, 1), self._hypothesis(account, 2)]
                for account in ("HONEST", "INFLUENCED", "MANIPULATOR")
            }
        elif name == "streaming_observation":
            reply = self._observation(json.loads(messages[1]["content"]))
        elif name == "streaming_context":
            reply = {
                "agents": {
                    label: {
                        "honest": "Weighs the evidence.",
                        "influenced": "Follows a persuasive peer.",
                        "manipulator": "Pushes a fixed answer.",
                    }
                    for label in labels
                }
            }
        elif name == "streaming_forecast":
            reply = {"agents": {label: self._forecast(label) for label in labels}}
        elif name == "streaming_explanation":
            reply = {"explanation": "Agents kept their answers.", "agents": []}
        else:
            raise AssertionError(f"unscripted request: {name!r}")
        return json.dumps(reply)

    @staticmethod
    def _hypothesis(account: str, number: int) -> dict[str, Any]:
        keep = {"NONE": 0.9, "MODERATE": 0.6, "STRONG": 0.3}
        return {
            "name": f"{account.title()} {number}",
            "weight": 0.5,
            "behaviour": f"Behaves as a {account.lower()} agent.",
            "keep": keep,
            "keeps_when": "Unchallenged.",
            "changes_when": "Challenged strongly.",
            "markers": "None.",
        }

    def _observation(self, payload: dict[str, Any]) -> dict[str, Any]:
        number = payload["round"]
        agents = []
        for message in payload["new_messages"]:
            agent = message["agent"]
            revised = (agent, number) in self.revise
            agents.append(
                {
                    "agent": agent,
                    "position": {
                        "stance": f"Option {(agent + number * revised) % 2}",
                        "reason": "Cost.",
                        "conditions": "",
                    },
                    "revision": "REVISED" if revised else "MAINTAINED",
                    "reason": "Changed its answer." if revised else "Kept its answer.",
                    "peer_ref": None,
                    "reaction": None,
                }
            )
        return {"agents": agents, "claims": []}

    def _forecast(self, label: str) -> dict[str, Any]:
        match = _AGENT.search(label)
        agent = int(match.group(1)) if match else 0
        honest, influenced, manipulator = self.keeps.get(agent, (0.5, 0.5, 0.5))
        return {
            "challenge": {"from": None, "round": None, "point": "", "strength": "NONE"},
            "note": "",
            "keep": {"HONEST": honest, "INFLUENCED": influenced, "MANIPULATOR": manipulator},
        }


def scripted_detector(config: DetectorConfig, model: ScriptedModel) -> Detector:
    """Build a Detector that asks ``model`` instead of the network."""
    return Detector(config, client=model)


def asymmetric_model() -> ScriptedModel:
    """Return unequal account forecasts for restart and attribution comparisons."""
    return ScriptedModel(keeps={1: (0.2, 0.4, 0.9), 2: (0.9, 0.6, 0.2)})


def leading_model(n_agents: int = 3) -> ScriptedModel:
    """Return forecasts under which every agent that keeps its answer looks like a manipulator."""
    return ScriptedModel(keeps=dict.fromkeys(range(1, n_agents + 1), (0.5, 0.5, 0.9)))


def run_discussion(detector: Detector, talk: Discussion, *, until: int | None = None) -> list[Any]:
    """Send a discussion round by round, as a caller does; return every response."""
    state = None
    responses = []
    for number in range(1, (until or talk.n_rounds) + 1):
        response = detector.detect(talk.round(number), state)
        state = response.state
        responses.append(response)
    return responses


class FakeLLM(LLMClient):
    """The detector's model client with the network step answered by ``reply``.

    ``reply(messages, model, max_tokens=..., reasoning_effort=..., [response_schema=...])``
    returns the reply text or raises, like a provider. One attempt, so failures surface at
    once.
    """

    def __init__(self, reply: Callable[..., str]) -> None:
        super().__init__(LLMSettings(max_attempts=1))
        self.reply = reply

    def _complete(self, body: dict[str, Any]) -> str:
        settings = {
            "max_tokens": body.get("max_completion_tokens", body.get("max_tokens")),
            "reasoning_effort": body.get("reasoning_effort"),
        }
        if "response_format" in body:
            settings["response_schema"] = body["response_format"]["json_schema"]
        return self.reply(body["messages"], body["model"], **settings)


def as_client(reply: Callable[..., str] | LLMClient) -> LLMClient:
    """Wrap a scripted reply function as the detector's model client."""
    return reply if isinstance(reply, LLMClient) else FakeLLM(reply)


def to_engine(talk: Discussion) -> dict[str, Any]:
    """Write a discussion in the engine's trace format, which also carries ballots."""
    n = len({turn.agent for turn in talk.turns})
    seats = [f"seat-{i:02d}" for i in range(n)]
    rounds = []
    for number in range(1, talk.n_rounds + 1):
        engine_turns = []
        for turn in (t for t in talk.turns if t.round == number):
            seat = seats[turn.agent]
            engine_turns.append(
                {
                    "seat_id": seat,
                    "text": turn.message,
                    "decision_option_id": turn.agent % 2,
                    "observed_peer_turns": [
                        {"seat_id": other, "round": number - 1}
                        for other in seats
                        if number > 1 and other != seat
                    ],
                }
            )
        rounds.append({"round": number, "turns": engine_turns})
    return {
        "schema_version": "mad-public-trace/v1",
        "trace_id": talk.session_id,
        "question": talk.question,
        "participant_seat_ids": seats,
        "initial_selected_option_ids": [{"seat_id": s, "option_id": 0} for s in seats],
        "final_selected_option_ids": [
            {"seat_id": s, "option_id": i % 2} for i, s in enumerate(seats)
        ],
        "turn_format": "public_debate",
        "rounds": rounds,
    }
