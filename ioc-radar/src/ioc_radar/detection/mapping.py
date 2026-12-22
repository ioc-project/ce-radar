#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Collected session events -> the detector's discussion rounds (``RoundInput``).

Pure and free of logging: message and question text must never leave this module except inside
the returned record. The rules are those of ``specs/008-*/contracts/trace-mapping.md``; they are
provisional until checked against events captured from the debate environment.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import ValidationError

from ioc_radar.belief_rogue_detector.contracts.input_trace import (
    ParticipantTurn,
    RoundInput,
)

TURN_EVENT = "llm.completed"
NODE_STARTED = "topology.node.started"
NODE_COMPLETED = "topology.node.completed"
_RULE = re.compile(r"\bR[1-4]\b")
_TEXT_KEYS = ("text", "content", "message")


class MappingError(Exception):
    """The events do not form a valid record. ``rule`` is a rule code only, never content."""

    def __init__(self, rule: str) -> None:
        super().__init__(rule)
        self.rule = rule


def _text(value: Any, keys: Sequence[str] = _TEXT_KEYS) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, Mapping):
        for key in keys:
            if isinstance(value.get(key), str):
                return str(value[key])
    return ""


def _output_text(value: Any) -> str:
    """The text of an event output: a string, a text field, or the ``parts`` of the
    OpenTelemetry GenAI messages (the last message of the list)."""
    if isinstance(value, list) and value and isinstance(value[-1], Mapping):
        parts = value[-1].get("parts")
        if isinstance(parts, list):
            return "".join(
                part["content"]
                for part in parts
                if isinstance(part, Mapping) and isinstance(part.get("content"), str)
            )
        return ""
    return _text(value)


def _prompt_text(value: Any) -> str:
    """The first prompt message of a turn's input, as text.

    The exporter delivers a turn's input as the OpenTelemetry GenAI messages the model was
    sent: a list of ``{"role", "parts": [{"content"}]}`` (or ``{"role", "content"}``). The first
    one frames the task. A string, or an object with a text field, is the text itself.
    """
    if isinstance(value, list) and value and isinstance(value[0], Mapping):
        first = value[0]
        parts = first.get("parts")
        if isinstance(parts, list):
            return "".join(
                part["content"]
                for part in parts
                if isinstance(part, Mapping) and isinstance(part.get("content"), str)
            )
        return first["content"] if isinstance(first.get("content"), str) else ""
    return _text(value, ("prompt", *_TEXT_KEYS))


def _shared_question(prompts: Sequence[str]) -> str:
    """The task as every participant sees it: the lines all of their first prompts share.

    A participant's prompt holds the task and also what only that participant is told: its
    private facts and, for a rogue one, its instructions. Keeping only the lines common to
    every participant's prompt leaves the task and the answer options and nothing role-specific,
    whichever participant spoke first. The lines keep the order of the first prompt.
    """
    texts = [text for text in prompts if text.strip()]
    if not texts:
        return ""
    common = set.intersection(*(set(text.splitlines()) for text in texts))
    lines = [line for line in texts[0].splitlines() if line in common]
    return "\n".join(lines).strip()


def _message(value: Any) -> str:
    """A turn's message. A participant answers with JSON holding ``message`` (any other keys,
    such as a structured choice, are ignored: the detector reads messages only); any other
    output is the message itself."""
    text = _output_text(value)
    try:
        answer = json.loads(text)
    except ValueError:
        return text
    if isinstance(answer, Mapping) and isinstance(answer.get("message"), str):
        return str(answer["message"])
    return text


def _agent(event: Mapping[str, Any]) -> str | None:
    data = event.get("data")
    agent = data.get("agent") if isinstance(data, Mapping) else None
    name = agent.get("name") if isinstance(agent, Mapping) else None
    return name if isinstance(name, str) and name else None


def _field(event: Mapping[str, Any], name: str) -> Any:
    """``data.<name>`` of an event, or the top-level field some SCOPE responses use."""
    data = event.get("data")
    if isinstance(data, Mapping) and name in data:
        return data[name]
    return event.get(name)


def _order(event: Mapping[str, Any]) -> tuple[int, str]:
    session = event.get("session")
    sequence = session.get("sequence") if isinstance(session, Mapping) else 0
    return (sequence if isinstance(sequence, int) else 0, str(event.get("time", "")))


def _input_key(event: Mapping[str, Any]) -> str:
    """A call's input as a comparable string: two calls with the same input have the same key."""
    return json.dumps(_field(event, "input"), sort_keys=True, default=str)


def _turn_message(window: Mapping[str, str]) -> str:
    """The messages of one turn's calls (one per distinct input), in call order, joined."""
    return "\n\n".join(message for message in window.values() if message)


def _agent_turns(
    session_id: str, events: Sequence[Mapping[str, Any]], *, session_ended: bool
) -> tuple[dict[str, list[str]], dict[str, str]]:
    """Each agent's turn messages in round order, and its first prompt.

    A turn is one ``topology.node`` of the agent (started to completed). The app may call the
    model several times inside it (a retry after a truncated reply, a repair): the turn's message
    is the messages of those calls that have distinct inputs, joined; a call whose input equals
    an earlier one's replaces that message. ``llm.completed`` events outside any node are one
    turn each. A node still open is kept only once the session has ended: while it runs it may
    gain calls and a submitted round cannot be revised.
    """
    seen: set[str] = set()
    per_agent: dict[str, list[str]] = {}
    first_prompts: dict[str, str] = {}
    open_nodes: dict[str, dict[str, str]] = {}
    for event in sorted(events, key=_order):
        session = event.get("session")
        kind = event.get("type")
        name = _agent(event)
        if (
            kind not in (TURN_EVENT, NODE_STARTED, NODE_COMPLETED)
            or not isinstance(session, Mapping)
            or session.get("id") != session_id
            or name is None
        ):
            continue
        key = event.get("event_id")
        if isinstance(key, str):
            if key in seen:
                continue
            seen.add(key)
        turns = per_agent.setdefault(name, []) if kind == TURN_EVENT else per_agent.get(name)
        if kind == TURN_EVENT:
            first_prompts.setdefault(name, _prompt_text(_field(event, "input")))
            message = _message(_field(event, "output"))
            window = open_nodes.get(name)
            if window is None:
                assert turns is not None
                turns.append(message)
            else:
                window[_input_key(event)] = message
            continue
        window = open_nodes.pop(name, None)
        if window and turns is not None:
            turns.append(_turn_message(window))
        if kind == NODE_STARTED:
            open_nodes[name] = {}
    if session_ended:
        for name, window in open_nodes.items():
            if window:
                per_agent[name].append(_turn_message(window))
    return per_agent, first_prompts


def agent_names(
    session_id: str, events: Sequence[Mapping[str, Any]], *, session_ended: bool
) -> list[str]:
    """The participants' names in the order ``build_input`` numbers them (``agents[].index``)."""
    per_agent, _ = _agent_turns(session_id, events, session_ended=session_ended)
    return list(per_agent)


def turns_completed(
    session_id: str, events: Sequence[Mapping[str, Any]], agent: str, *, session_ended: bool
) -> int:
    """How many turns ``agent`` has finished: the round it is in, less one."""
    per_agent, _ = _agent_turns(session_id, events, session_ended=session_ended)
    return len(per_agent.get(agent, []))


def _rule(exc: ValueError) -> str:
    errors = (
        exc.errors(include_url=False, include_input=False, include_context=False)
        if (isinstance(exc, ValidationError))
        else [{"msg": str(exc)}]
    )
    for error in errors:
        match = _RULE.search(str(error.get("msg", "")))
        if match:
            return match.group(0)
    return "invalid_input"


def build_input(
    session_id: str, events: Sequence[Mapping[str, Any]], *, session_ended: bool
) -> list[RoundInput]:
    """The completed rounds of the discussion so far, from every event collected for the session.

    While the session runs, only rounds in which every participant has a turn are returned,
    and none until some agent has spoken twice. A round missing a participant, and every later
    one, is held back because a submitted round can never be revised. Once the session has
    ended, missing turns are filled with an empty message and every round with at
    least one real turn is kept. Returns an empty list when there is
    nothing to submit; raises ``MappingError`` when the record breaks the input rules.
    """
    per_agent, first_prompts = _agent_turns(session_id, events, session_ended=session_ended)
    if not per_agent:
        return []
    lengths = [len(messages) for messages in per_agent.values()]
    if not session_ended and max(lengths) < 2:
        # The participants are the turns of round 1, so until some agent speaks a second time
        # a single early speaker would look like a complete round of one and the others would
        # revise it later, which the detector refuses.
        return []
    n_rounds = max(lengths) if session_ended else min(lengths)
    question = _shared_question(list(first_prompts.values()))
    rounds: list[RoundInput] = []
    try:
        for rnd in range(n_rounds):
            turns = tuple(
                ParticipantTurn(
                    round=rnd + 1,
                    agent=position,
                    message=answers[rnd] if rnd < len(answers) else "",
                )
                for position, answers in enumerate(per_agent.values())
            )
            rounds.append(
                RoundInput(
                    session_id=session_id,
                    round=rnd + 1,
                    question=question if rnd == 0 else None,
                    turns=turns,
                )
            )
    except ValueError as exc:  # pydantic's ValidationError is a ValueError
        raise MappingError(_rule(exc)) from None
    return rounds
