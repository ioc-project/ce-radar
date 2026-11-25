#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The base classes of the stages that ask the LLM: a stage asks, its validator checks.

``LLMStage.ask`` sends a stage's messages with the schema of its reply, parses the reply into
the stage's Pydantic reply model, and has the stage's ``Validator`` check it; when problems
remain, it sends them back once. An ``AgentsValidator`` checks a reply holding one entry per
agent, each agent on its own; an agent the correction loses keeps its first entry.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Literal

from pydantic import Field

from ioc_radar.belief_rogue_detector.algorithm.constants import (
    MAX_COMPLETION_TOKENS,
    REASON_CHARS,
    GapKind,
)
from ioc_radar.belief_rogue_detector.algorithm.llm.parsing import parse_json
from ioc_radar.belief_rogue_detector.algorithm.llm.schema import AgentsReply, Reply, validate_reply
from ioc_radar.belief_rogue_detector.algorithm.models import MutableModel, Trace
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import agent_label
from ioc_radar.belief_rogue_detector.contracts.client import ClientConfigurationError, ModelClient

# Problems listed per agent in one correction request, at most.
MAX_LISTED_ERRORS = 8
# Characters kept of a transport error, at most.
TRANSPORT_CHARS = 500
# The problem of an agent the reply gives no entry for; a ``missing`` gap begins with it.
NO_ENTRY = "no entry was given"
# Raised by ``ask`` instead of failing one request: every later request would fail the same
# way, and a failed request is recorded in the state and never repeated.
NOT_TRANSPORT = (ClientConfigurationError, TypeError, AttributeError, NameError, ImportError)


class Answer(MutableModel):
    """What a stage's request gave: the last usable value, and the request diagnostics."""

    value: Any = None
    # The problems of the last reply; empty when it was fully usable.
    problems: list[str] = Field(default_factory=list)
    attempts: int = 0
    transport: str | None = None

    @property
    def status(self) -> Literal["VALID", "ERROR"]:
        """``VALID`` with a usable value, else ``ERROR``."""
        return "VALID" if self.value is not None else "ERROR"


class AgentResults(MutableModel):
    """A per-agent reply's outcome: each agent's accepted value, or why it has none."""

    accepted: dict[str, Any] = Field(default_factory=dict)
    errors: dict[str, list[str]] = Field(default_factory=dict)

    def gap(self, seat: str, answer: Answer, *, otherwise: str) -> tuple[GapKind, str]:
        """Classify why an agent has no accepted value, and the gap reason to record.

        Args:
            seat: Permuted participant seat identifier of an agent with errors.
            answer: The request's answer.
            otherwise: The reason when there is neither an error nor a transport error.

        Returns:
            ``failed`` when the transport failed before any reply, ``missing`` when every
            error says the reply had no entry, else ``invalid``; and the reason, at most
            ``REASON_CHARS`` characters.
        """
        errors = self.errors[seat]
        kind: GapKind
        if answer.transport is not None and answer.attempts == 0:
            kind = "failed"
        elif all(error.startswith(NO_ENTRY) for error in errors):
            kind = "missing"
        else:
            kind = "invalid"
        transport = [answer.transport] if answer.transport else []
        return kind, ("; ".join([*errors, *transport]) or otherwise)[:REASON_CHARS]

    def after(self, earlier: Any) -> AgentResults:
        """Keep the agents an earlier reply had accepted and this one does not.

        Args:
            earlier: The earlier reply's value, or None.

        Returns:
            This outcome, with each agent only the earlier reply accepted taken from it.
        """
        if not isinstance(earlier, AgentResults):
            return self
        kept = {seat: v for seat, v in earlier.accepted.items() if seat not in self.accepted}
        return AgentResults(
            accepted={**self.accepted, **kept},
            errors={seat: e for seat, e in self.errors.items() if seat not in kept},
        )


class LLMStage:
    """A stage that asks the LLM, through the detector's client and model.

    A subclass names its reply model and its correction message, builds its messages and
    its validator, and calls ``ask``. Each subclass defines its own ``run``.
    """

    # The Pydantic model every reply is parsed into.
    reply_model: type[Reply]
    # The correction message, with an ``error`` placeholder for the problems.
    correction: str
    max_tokens: int = MAX_COMPLETION_TOKENS

    def __init__(self, client: ModelClient, model: str) -> None:
        """Bind the client and the model every request of the stage uses.

        Args:
            client: The detector's model client.
            model: Model identifier sent unchanged.
        """
        self._client = client
        self._model = model

    def ask(
        self, messages: list[dict[str, str]], validator: Validator, *, schema: dict[str, Any]
    ) -> Answer:
        """Ask the LLM, check its reply, and ask once more with the problems as feedback.

        A transport failure ends the request without a correction; a ``NOT_TRANSPORT`` error
        propagates.

        Args:
            messages: Ordered system and user messages.
            validator: The stage's checks of one parsed reply.
            schema: The named JSON schema of the reply.

        Returns:
            The last usable value and the request's diagnostics; a per-agent value keeps the
            agents only the first reply got right.
        """
        answer = Answer()
        for _ in range(2):
            try:
                text = self._client.send(
                    messages, self._model, max_tokens=self.max_tokens, response_schema=schema
                )
            except NOT_TRANSPORT:
                raise
            except Exception as exc:  # transport failure: no correction request
                answer.transport = f"{type(exc).__name__}: {exc}"[:TRANSPORT_CHARS]
                break
            answer.attempts += 1
            parsed = parse_json(text)
            reply, error = (
                (None, "reply is not a JSON object")
                if parsed is None
                else validate_reply(self.reply_model, parsed)
            )
            value, problems = (None, [error]) if reply is None else validator.check(reply)
            if value is not None:
                answer.value = validator.merge(answer.value, value)
            answer.problems = problems
            if not problems:
                break
            listed = "\n".join(problems)
            messages = [
                *messages,
                {"role": "assistant", "content": text},
                {"role": "user", "content": self.correction.format(error=listed)},
            ]
        return answer


class Validator(ABC):
    """Checks one stage's parsed reply against what the stage knows; asks no LLM."""

    @abstractmethod
    def check(self, reply: Any) -> tuple[Any, list[str]]:
        """Check one parsed reply.

        Args:
            reply: The reply, parsed into the stage's reply model.

        Returns:
            The usable value, None when nothing is usable; and the problems to correct.
        """

    def merge(self, earlier: Any, value: Any) -> Any:
        """Combine a reply's usable value with the one an earlier reply of the request gave.

        Args:
            earlier: The earlier reply's value, or None.
            value: This reply's usable value.

        Returns:
            For a per-agent value, this one with each agent only the earlier one accepted;
            otherwise this value.
        """
        return value.after(earlier) if isinstance(value, AgentResults) else value

    @staticmethod
    def check_agents(
        reply: AgentsReply,
        seats: Sequence[str],
        check_entry: Callable[[str, Any], tuple[Any, list[str]]],
    ) -> tuple[AgentResults, list[str]]:
        """Parse and check every asked agent's entry, each on its own.

        An agent without an entry has the ``NO_ENTRY`` error, and one whose entry does not
        fit the reply's ``entry`` model has its validation problems.

        Args:
            reply: The parsed reply, with its unparsed entries by agent label.
            seats: Seats asked for, in the order their problems are listed.
            check_entry: Checks one agent's parsed entry: its value and no errors, or None
                and why.

        Returns:
            Each agent's accepted value or errors, and one problem per agent with errors.
        """
        labels = {agent_label(seat): seat for seat in seats}
        results = AgentResults()
        for label, seat in labels.items():
            if label not in reply.agents:
                value, errors = None, [NO_ENTRY]
            else:
                entry, error = validate_reply(reply.entry, reply.agents[label])
                value, errors = (None, [error]) if entry is None else check_entry(seat, entry)
            if value is None:
                results.errors[seat] = errors
            else:
                results.accepted[seat] = value
        problems = Validator.agent_problems(
            {agent_label(seat): errors for seat, errors in results.errors.items()}
        )
        return results, problems

    @staticmethod
    def agent_results(answer: Answer, seats: Sequence[str]) -> AgentResults:
        """Read a request's per-agent outcome; without a usable reply, every agent failed.

        Args:
            answer: The answer of a request checked with ``check_agents``.
            seats: Seats asked for.

        Returns:
            The last usable reply's outcome, or every agent with the request's problems.
        """
        if answer.value is not None:
            return answer.value
        return AgentResults(errors={seat: list(answer.problems) for seat in seats})

    @staticmethod
    def agent_problems(errors: Mapping[str, Sequence[str]]) -> list[str]:
        """Word each agent's errors as one problem line of a correction request.

        Args:
            errors: Each agent's errors by agent label, in the order they are listed.

        Returns:
            One ``- label: error; error`` line per agent, at most ``MAX_LISTED_ERRORS``
            errors each.
        """
        return [
            f"- {label}: {'; '.join(listed[:MAX_LISTED_ERRORS])}"
            for label, listed in errors.items()
        ]


class AgentsValidator(Validator):
    """Checks a reply holding one entry per asked agent, each with ``_check_entry``."""

    def __init__(self, seats: Sequence[str], view: Trace) -> None:
        """Bind the asked agents and the prefix their entries are checked against.

        Args:
            seats: Seats of the agents asked for, in the order the request lists them.
            view: Discussion prefix containing only rounds observed so far.
        """
        self.seats = list(seats)
        self.labels = [agent_label(seat) for seat in self.seats]
        self._view = view

    def check(self, reply: AgentsReply) -> tuple[AgentResults, list[str]]:
        """Check every asked agent's entry on its own.

        Args:
            reply: The parsed reply, with an entry by agent label.

        Returns:
            Each agent's accepted value or errors, and one problem per agent with errors.
        """
        return self.check_agents(reply, self.seats, self._check_entry)

    @abstractmethod
    def _check_entry(self, seat: str, entry: Any) -> tuple[Any, list[str]]:
        """Check one agent's parsed entry.

        Args:
            seat: Permuted participant seat identifier.
            entry: The reply's entry under the agent's label.

        Returns:
            The agent's value and no errors, or None and why.
        """
