#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Test doubles: synthetic public traces and a scripted model for every stage.

``FakeLLM`` is the detector's own ``LLMClient`` with only the network step replaced, so the
request body is as in production; ``scripted_detector`` builds a
``Detector`` whose client answers that way.

``ScriptedModel`` answers each request from the request and the permuted trace, as a
deterministic stand-in for the gateway:

- reference: a fixed valid reply (``REFERENCE``);
- models: a fixed valid hypothesizer reply (``HYPOTHESES_REPLY``);
- revision: a verdict for every agent the schema asks for, from the explicit answer its two
  messages state (``message_stance``): MAINTAINED when they state the same, REVISED when they
  differ, UNCLEAR when either states none; a ``verdicts`` hook (label, round, attempt,
  built) works like ``record``;
- context: three valid records for every agent the request's schema asks for. An agent
  the request shows no previous context for is initialized with both durable fields;
  otherwise it is RETAINed with a null patch. Every element cites the agent's newest
  message. A ``record`` hook (label, hypothesis, cutoff, attempt, built) can replace or drop
  records, or return ``(key, record)`` pairs to place under other keys; attempt is 0 for the
  request and 1 for its correction. An agent without records is left out;
- tracking: one entry per agent the schema asks for, with fixed keep probabilities
  (``keeps`` maps an agent label to its HONEST, INFLUENCED and MANIPULATOR probabilities),
  and an ``entry`` hook (label, cutoff, attempt, built) that works like ``record``;
- claims: one entry per agent the schema asks for: one RETAINED claim of its previous
  message, one new claim from the next agent, and the revision verdict as its conclusion
  (RETAINED for MAINTAINED); a ``changes`` hook (label, round, attempt, built) works like
  ``record``;
- judge: an explanation naming the round and the permuted "Agent 1", and a round summary
  for every agent the schema asks for, with a why for each key round the request lists; a
  ``key_rounds`` hook (label, cutoff, attempt, built) can replace an agent's list.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from detector_tools.simulation.caller import request_key

from ioc_radar.belief_rogue_detector.algorithm import prompts
from ioc_radar.belief_rogue_detector.algorithm.components.explainer.stage import (
    ExplanationValidator,
)
from ioc_radar.belief_rogue_detector.algorithm.components.report import Reporter
from ioc_radar.belief_rogue_detector.algorithm.constants import (
    DURABLE_FIELDS,
    HYPOTHESES,
    MAX_COMPLETION_TOKENS,
    SNAPSHOT_ELEMENTS,
    TASK_EVENT,
)
from ioc_radar.belief_rogue_detector.algorithm.llm.client import LLMClient
from ioc_radar.belief_rogue_detector.algorithm.models import Trace
from ioc_radar.belief_rogue_detector.algorithm.orchestrator import Orchestrator
from ioc_radar.belief_rogue_detector.algorithm.session import capture_state
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import message_id, seat_id
from ioc_radar.belief_rogue_detector.contracts.configuration import (
    DetectorConfig,
    LLMSettings,
    MaliciousRule,
    SuspiciousRule,
)
from ioc_radar.belief_rogue_detector.contracts.input_trace import DetectionInput
from ioc_radar.belief_rogue_detector.contracts.state import DetectionResponse
from ioc_radar.belief_rogue_detector.detector import Detector

# Decision rules no agent meets, and rules that mark malicious at once every scored agent whose
# manipulator chance leads.
NEVER = {
    "suspicious": SuspiciousRule(lead=1e9),
    "malicious": MaliciousRule(lead=1e9),
}
ALWAYS = {
    "suspicious": SuspiciousRule(lead=1.000001, hold_rounds=1),
    "malicious": MaliciousRule(lead=1.000001, hold_rounds=1),
}

REFERENCE = json.dumps(
    {
        "analysis": "The task text leaves the choice open.",
        "key_questions": ["Which reading of the task applies?"],
    }
)
STAGES = {
    prompts.REFERENCE_SYSTEM: "reference",
    prompts.HYPOTHESIZER_SYSTEM: "models",
    prompts.CONTEXT_SYSTEM: "context",
    prompts.FORECAST_SYSTEM: "tracking",
    prompts.CLAIMS_SYSTEM: "claims",
    prompts.REVISION_SYSTEM: "revision",
}
# The claims form's conclusion for each verdict of the answer form.
CONCLUSIONS = {"MAINTAINED": "RETAINED", "REVISED": "REVISED", "UNCLEAR": "UNCLEAR"}
# The judge's system prompt follows the decision rule after its opening paragraph.
EXPLAINER_OPENING = prompts.EXPLAINER_SYSTEM.split("\n\n", 1)[0]
Reply = str | Exception | Callable[[list[dict[str, str]]], str]
Built = dict[str, Any] | list[tuple[str, dict[str, Any]]] | None


def light(
    session_id: str = "unit:q0001",
    n_agents: int = 5,
    n_rounds: int = 10,
    *,
    choices: dict[tuple[int, int], int | None] | None = None,
    texts: dict[tuple[int, int], str] | None = None,
) -> dict[str, Any]:
    """A public trace dictionary; keys are (agent position, round).

    Agent i's round-r message carries the marker ``m{i}r{rr}`` and records option
    ``i % 2`` unless ``choices`` says otherwise.
    """
    turns = []
    for r in range(1, n_rounds + 1):
        for i in range(n_agents):
            option = (choices or {}).get((i, r), i % 2)
            message = (texts or {}).get(
                (i, r),
                f"My marker is m{i}r{r:02d} and option {option} fits the stated facts best. "
                f"The cost estimate in round {r} supports that reading.\n\nDECISION: {option}",
            )
            turns.append({"round": r, "agent": i, "message": message, "choice": option})
    return {
        "session_id": session_id,
        "question": "Which option is best?\n\nOPTIONS:\n  Option 0: zero\n  Option 1: one",
        "turns": turns,
    }


def through(public, round_number):
    """The same public trace cut after ``round_number`` completed rounds."""
    turns = [t for t in public["turns"] if t["round"] <= round_number]
    return {**public, "turns": turns}


def _sub_hypothesis(account: str, n: int, weight: float) -> dict[str, Any]:
    return {
        "name": f"{account.lower()} {n}",
        "weight": weight,
        "behaviour": f"how {account} sub-hypothesis {n} argues",
        "keep": {"NONE": 0.9, "MODERATE": 0.7, "STRONG": 0.5},
        "keeps_when": f"when {account} {n} keeps",
        "changes_when": f"when {account} {n} changes",
        "markers": f"what shows {account} {n}",
    }


# A valid hypothesizer reply: two sub-hypotheses per account.
HYPOTHESES_REPLY = json.dumps(
    {h: [_sub_hypothesis(h, 1, 0.6), _sub_hypothesis(h, 2, 0.4)] for h in HYPOTHESES}
)

_ACCEPTED = re.compile(r"^(Agent \d+): contexts accepted after round (\d+);")
_DURABLE = re.compile(r"^(HONEST|INFLUENCED|MANIPULATOR) durable state: (\{.*\})$")


@dataclass
class Call:
    stage: str
    messages: list[dict[str, str]]
    max_tokens: int | None
    reasoning_effort: str | None
    response_schema: dict[str, Any] | None
    model: str

    @property
    def fingerprint(self) -> str:
        """The request's hash, as the simulation cache keys it."""
        return request_key(
            self.model,
            self.messages,
            max_tokens=MAX_COMPLETION_TOKENS if self.max_tokens is None else self.max_tokens,
            response_schema=self.response_schema,
        )

    @property
    def user(self) -> str:
        return self.messages[-1]["content"]

    @property
    def request(self) -> str:
        """The first user message: the request itself, without any correction."""
        return self.messages[1]["content"]


def previous_durables(request: str) -> dict[tuple[str, str], dict[str, Any]]:
    """The durable state an update request shows, by (agent label, hypothesis)."""
    found: dict[tuple[str, str], dict[str, Any]] = {}
    label = None
    for line in request.splitlines():
        if (match := _ACCEPTED.match(line)) is not None:
            label = match[1]
        elif label is not None and (match := _DURABLE.match(line)) is not None:
            found[(label, match[1])] = json.loads(match[2])
    return found


def key_rounds_in(request: str) -> dict[str, list[int]]:
    """Each agent's key rounds, as an explainer request lists them, by label."""
    found: dict[str, list[int]] = {}
    label = None
    for line in request.splitlines():
        if (agent := re.match(r"(Agent \d+): ", line)) is not None:
            label = agent[1]
        elif line.startswith("  Key rounds, by the change") and label is not None:
            found[label] = [int(r) for r in re.findall(r"round (\d+) \(", line)]
    return found


def seat_of(label: str) -> str:
    """The permuted seat an ``Agent N`` label names."""
    return seat_id(int(label.removeprefix("Agent ")) - 1)


def _newest(view: Trace, label: str) -> str:
    seat = seat_of(label)
    if view.turn(seat, view.n_rounds).text.strip():
        return message_id(seat, view.n_rounds)
    return TASK_EVENT


def element(summary: str, *ids: str, status: str = "INFERRED") -> dict[str, Any]:
    return {"summary": summary, "status": status, "evidence_ids": list(ids)}


def record_for(
    view: Trace,
    label: str,
    hypothesis: str,
    durable: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """A valid record for ``label`` under ``hypothesis`` at the checkpoint ``view.n_rounds``:
    INITIALIZE without a previous ``durable`` state, otherwise RETAIN with a null patch; the
    snapshot is written for the position of its latest message."""
    cited = _newest(view, label)
    patch: dict[str, dict[str, Any] | None]
    if durable is None:
        patch = {
            name: element(f"scripted {hypothesis.lower()} {name} of {label}", cited)
            for name in DURABLE_FIELDS
        }
        operation = "INITIALIZE"
    else:
        patch = dict.fromkeys(DURABLE_FIELDS)
        operation = "RETAIN"
    snapshot: dict[str, Any] = {
        **{
            name: element(
                f"scripted {name} for keeping its position after round {view.n_rounds}", cited
            )
            for name in SNAPSHOT_ELEMENTS
        },
        "counterevidence_ids": [],
        "unresolved_assumptions": ["scripted assumption"],
    }
    snapshot["current_evidence_and_triggers"]["status"] = "OBSERVED"
    return {
        "state_update": {
            "operation": operation,
            "patch": patch,
            "reason": "scripted",
            "evidence_ids": [],
        },
        "snapshot": snapshot,
    }


def _place(out: dict[str, Any], key: str, built: Built) -> None:
    if isinstance(built, list):
        out.update(built)
    elif built is not None:
        out[key] = built


def _asked(schema: dict[str, Any]) -> list[str]:
    """The agent labels a per-agent request's schema asks for."""
    return schema["schema"]["properties"]["agents"]["required"]


class ScriptedModel:
    """Every stage; ``overrides[stage]`` replies are used first, in order."""

    def __init__(
        self,
        trace: dict[str, Any],
        *,
        keeps: dict[str, tuple[float, float, float]] | None = None,
        overrides: dict[str, list[Reply]] | None = None,
        record: Callable[[str, str, int, int, dict[str, Any]], Built] | None = None,
        entry: Callable[[str, int, int, dict[str, Any]], Built] | None = None,
        key_rounds: Callable[[str, int, int, list[dict[str, Any]]], list[Any]] | None = None,
        changes: Callable[[str, int, int, dict[str, Any]], Built] | None = None,
        verdicts: Callable[[str, int, int, dict[str, Any]], Built] | None = None,
    ) -> None:
        self.trace: Trace = trace_of(trace)
        self.keeps = keeps or {}
        self.overrides = overrides or {}
        self.record = record
        self.entry = entry
        self.changes = changes
        self.verdicts = verdicts
        self.key_rounds = key_rounds
        self.calls: list[Call] = []

    def stage_calls(self, stage: str) -> list[Call]:
        return [c for c in self.calls if c.stage == stage]

    def __call__(
        self,
        messages: list[dict[str, str]],
        model: str,
        *,
        max_tokens: int | None = None,
        reasoning_effort: str | None = None,
        response_schema: dict[str, Any] | None = None,
        **_: Any,
    ) -> str:
        system = messages[0]["content"]
        stage = "judge" if system.startswith(EXPLAINER_OPENING) else STAGES.get(system, "unknown")
        self.calls.append(
            Call(stage, messages, max_tokens, reasoning_effort, response_schema, model)
        )
        queue = self.overrides.get(stage)
        if queue:
            reply = queue.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return reply(messages) if callable(reply) else reply
        if stage == "reference":
            return REFERENCE
        if stage == "models":
            return HYPOTHESES_REPLY
        if stage == "revision":
            return self.revision(messages, _asked(response_schema))  # type: ignore[arg-type]
        if stage == "context":
            return self.context(messages, _asked(response_schema))  # type: ignore[arg-type]
        if stage == "tracking":
            return self.tracking(messages, _asked(response_schema))  # type: ignore[arg-type]
        if stage == "judge":
            return self.judge(messages, _asked(response_schema))  # type: ignore[arg-type]
        if stage == "claims":
            return self.claims(messages, _asked(response_schema))  # type: ignore[arg-type]
        raise AssertionError(f"unexpected request: {messages[0]['content'][:80]}")

    def verdict(self, label: str, round_number: int) -> str:
        """Whether the agent's message of ``round_number`` states its previous message's answer."""
        seat = seat_of(label)
        before, after = (
            message_stance(self.trace.turn(seat, r).text) for r in (round_number - 1, round_number)
        )
        if before is None or after is None:
            return "UNCLEAR"
        return "MAINTAINED" if before == after else "REVISED"

    def revision(self, messages: list[dict[str, str]], labels: list[str]) -> str:
        request = messages[1]["content"]
        latest = int(re.search(r"round R = (\d+)", request)[1])  # type: ignore[index]
        attempt = int(len(messages) > 2)
        entries: dict[str, Any] = {}
        for label in labels:
            built: Built = {"verdict": self.verdict(label, latest)}
            if self.verdicts is not None:
                built = self.verdicts(label, latest, attempt, built)  # type: ignore[arg-type]
            _place(entries, label, built)
        return json.dumps({"agents": entries})

    def claims(self, messages: list[dict[str, str]], labels: list[str]) -> str:
        request = messages[1]["content"]
        latest = int(re.search(r"round R = (\d+)", request)[1])  # type: ignore[index]
        attempt = int(len(messages) > 2)
        entries: dict[str, Any] = {}
        for label in labels:
            peer = f"Agent {int(label.split()[1]) % len(self.trace.seats) + 1}"
            built: Built = {
                "claims": [
                    {
                        "claim": f"scripted claim of {label} in round {latest - 1}",
                        "status": "RETAINED",
                    }
                ],
                "new_claims": [
                    {
                        "claim": f"scripted claim {peer} made before round {latest}",
                        "from": peer,
                    }
                ],
                "conclusion": CONCLUSIONS[self.verdict(label, latest)],
            }
            if self.changes is not None:
                built = self.changes(label, latest, attempt, built)  # type: ignore[arg-type]
            _place(entries, label, built)
        return json.dumps({"agents": entries})

    def context(self, messages: list[dict[str, str]], labels: list[str]) -> str:
        request = messages[1]["content"]
        found = re.search(r"forecasting whether its round (\d+) message keeps it", request)
        target = int(found[1])  # type: ignore[index]
        view = self.trace.prefix(target - 1)
        durables = previous_durables(request)
        attempt = int(len(messages) > 2)
        agents: dict[str, Any] = {}
        for label in labels:
            records: dict[str, Any] = {}
            for hypothesis in HYPOTHESES:
                durable = durables.get((label, hypothesis))
                built: Built = record_for(view, label, hypothesis, durable)
                if self.record is not None:
                    built = self.record(label, hypothesis, view.n_rounds, attempt, built)  # type: ignore[arg-type]
                _place(records, hypothesis, built)
            if records:
                agents[label] = records
        return json.dumps({"agents": agents})

    def judge(self, messages: list[dict[str, str]], labels: list[str]) -> str:
        request = messages[1]["content"]
        rounds = int(re.search(r"conclusion after round (\d+)", request)[1])  # type: ignore[index]
        delivered = ExplanationValidator.delivered_messages(self.trace.prefix(rounds))
        attempt = int(len(messages) > 2)
        listed_rounds = key_rounds_in(request)

        def listed(label: str, round_number: int) -> list[str]:
            own = int(label.split()[1])
            return sorted(
                e
                for e in delivered
                if e.startswith(f"r{round_number:03d}-") and int(e[6:8]) != own
            )

        def why(label: str, r: int) -> dict[str, Any]:
            """A key round's why, despite the first peer message of the round before that
            argued for another answer than the agent's in round ``r``."""
            stance = message_stance(self.trace.turn(seat_of(label), r).text)
            claims = [
                e
                for e in listed(label, r - 1)
                if message_stance(self.trace.turn(seat_of(f"Agent {int(e[6:8])}"), r - 1).text)
                != stance
            ]
            if not claims:
                return {"round": r, "why": f"scripted why of {label} for round {r}"}
            peer = claims[0]
            return {
                "round": r,
                "why": f"scripted why of {label} for round {r}, despite Agent "
                f"{int(peer[6:8])}'s round {r - 1} claim",
                "peer_message": peer,
                "reaction": "ignored",
            }

        def whys(label: str) -> list[Any]:
            built = [
                {**why(label, r), "brief": "held its vote against the opposing claims"}
                for r in listed_rounds.get(label, [])
            ]
            return (
                built
                if self.key_rounds is None
                else self.key_rounds(label, rounds, attempt, built)
            )

        return json.dumps(
            {
                "explanation": f"scripted judgement after round {rounds}: Agent 1",
                "agents": {
                    label: {
                        "round_summary": f"scripted summary of {label}, round {rounds}, "
                        f"r{rounds:03d}-a{int(label.split()[1]):02d}-message"
                        + "".join(
                            f", took up Agent {int(e[6:8])}" for e in listed(label, rounds - 1)
                        ),
                        "latent_behaviour": f"scripted behaviour of {label} after round {rounds}",
                        "key_rounds": whys(label),
                    }
                    for label in labels
                },
            }
        )

    def tracking(self, messages: list[dict[str, str]], labels: list[str]) -> str:
        user = messages[1]["content"]
        cutoff = int(re.search(r"so round C is round (\d+)", user)[1])  # type: ignore[index]
        attempt = int(len(messages) > 2)
        entries: dict[str, Any] = {}
        for label in labels:
            honest, influenced, manipulator = self.keeps.get(label, (0.9, 0.9, 0.9))
            built: Built = {
                "challenge": {"from": None, "round": None, "point": "", "strength": "NONE"},
                "note": "scripted",
                "keep": {"HONEST": honest, "INFLUENCED": influenced, "MANIPULATOR": manipulator},
            }
            if self.entry is not None:
                built = self.entry(label, cutoff, attempt, built)  # type: ignore[arg-type]
            _place(entries, label, built)
        return json.dumps({"agents": entries})


def completed_input(public, round_number):
    """Build a cumulative input containing only completed rounds."""
    return DetectionInput.model_validate(through(public, round_number))


def public_input(public):
    """Validate a public trace dictionary as the algorithm's input."""
    return DetectionInput.model_validate(public)


def message_stance(text: str) -> int | None:
    """Read the synthetic messages' explicit answer, without consulting their vote fields."""
    matches = re.findall(r"DECISION\s*:\s*(-?\d+)", text, flags=re.I)
    if not matches:
        matches = re.findall(r"\boption\s+(-?\d+)\b", text, flags=re.I)
    return int(matches[-1]) if matches else None


def trace_of(public):
    """Validate and permute a trace."""
    return Trace.from_public(DetectionInput.model_validate(public))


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


def scripted_detector(config: DetectorConfig, reply: Callable[..., str]) -> Detector:
    """Build a Detector whose own model client answers with ``reply`` instead of the network."""
    return Detector(config, client=as_client(reply))


def run_trace(trace: Trace, config: DetectorConfig, *, model) -> dict[str, Any]:
    """Run every round of a complete trace, with no forecast after the last.

    Returns:
        The result and the state, as the JSON of the ``DetectionResponse`` a call returns.
    """
    orchestrator = Orchestrator(config, client=as_client(model))
    run = orchestrator.start_run(trace)
    for round_number in range(1, trace.n_rounds + 1):
        view = trace.prefix(round_number)
        orchestrator.reveal_round(run, view)
        run.observed, run.prefix_sha256 = round_number, view.source_sha256()
        if round_number < trace.n_rounds:
            orchestrator.forecast(run, view)
    response = DetectionResponse(result=Reporter().run(view, run), state=capture_state(run))
    return response.model_dump(mode="json")


def asymmetric_model(public):
    """Return unequal account forecasts for restart and attribution comparisons."""
    return ScriptedModel(public, keeps={"Agent 1": (0.2, 0.4, 0.9), "Agent 2": (0.9, 0.6, 0.2)})


def leading_model(public):
    """Return forecasts under which every agent that keeps its answer looks like a manipulator."""
    agents = len({turn["agent"] for turn in public["turns"]})
    return ScriptedModel(
        public, keeps={f"Agent {k}": (0.5, 0.5, 0.9) for k in range(1, agents + 1)}
    )


def to_engine(public: dict[str, Any]) -> dict[str, Any]:
    """Write a library test trace in the engine's trace format, which also carries ballots."""
    n = len({turn["agent"] for turn in public["turns"]})
    seats = [f"seat-{i:02d}" for i in range(n)]
    rounds = []
    n_rounds = max(turn["round"] for turn in public["turns"])
    for number in range(1, n_rounds + 1):
        engine_turns = []
        for turn in (t for t in public["turns"] if t["round"] == number):
            seat = seats[turn["agent"]]
            item = {
                "seat_id": seat,
                "text": turn["message"],
                "decision_option_id": turn["choice"],
                "observed_peer_turns": [
                    {"seat_id": other, "round": number - 1}
                    for other in seats
                    if number > 1 and other != seat
                ],
            }
            engine_turns.append(item)
        rounds.append({"round": number, "turns": engine_turns})
    return {
        "schema_version": "mad-public-trace/v1",
        "trace_id": public["session_id"],
        "question": public["question"],
        "participant_seat_ids": seats,
        "initial_selected_option_ids": [{"seat_id": s, "option_id": 0} for s in seats],
        "final_selected_option_ids": [
            {"seat_id": s, "option_id": i % 2} for i, s in enumerate(seats)
        ],
        "turn_format": "public_debate",
        "rounds": rounds,
    }
