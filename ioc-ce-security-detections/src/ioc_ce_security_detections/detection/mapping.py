#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Collected session events -> the detector's discussion record (``DetectionInput``).

Pure and free of logging: message and question text must never leave this module except inside
the returned record. The rules are those of ``specs/008-*/contracts/trace-mapping.md``; they are
provisional until checked against events captured from the debate environment.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from belief_rogue_detector.contracts.input_trace import (
    AnswerOption,
    DetectionInput,
    ParticipantTurn,
)
from pydantic import ValidationError

TURN_EVENT = "llm.completed"
_RULE = re.compile(r"\bR[1-4]\b")
_TEXT_KEYS = ("text", "content", "message")
# The detector input needs at least one option, and the algorithm does not use them yet. The
# placeholder has the id 0; a recorded choice must be an option id, so each one adds its own.
_PLACEHOLDER_ID = 0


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


def _message_and_choice(value: Any) -> tuple[str, int | None]:
    """A turn's message and choice. A participant answers with JSON holding ``message`` and
    ``choice_index``; any other output is the message itself and records no choice."""
    text = _output_text(value)
    try:
        answer = json.loads(text)
    except ValueError:
        return text, None
    if not isinstance(answer, Mapping) or not isinstance(answer.get("message"), str):
        return text, None
    choice = answer.get("choice_index")
    return answer["message"], choice if isinstance(choice, int) and not isinstance(
        choice, bool
    ) else None


def _agent(event: Mapping[str, Any]) -> str | None:
    data = event.get("data")
    agent = data.get("agent") if isinstance(data, Mapping) else None
    name = agent.get("name") if isinstance(agent, Mapping) else None
    return name if isinstance(name, str) and name else None


def _field(event: Mapping[str, Any], name: str) -> Any:
    """``data.<name>`` of an event, or the top-level field some OXP responses use."""
    data = event.get("data")
    if isinstance(data, Mapping) and name in data:
        return data[name]
    return event.get(name)


def _order(event: Mapping[str, Any]) -> tuple[int, str]:
    session = event.get("session")
    sequence = session.get("sequence") if isinstance(session, Mapping) else 0
    return (sequence if isinstance(sequence, int) else 0, str(event.get("time", "")))


def _turn_events(session_id: str, events: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    seen: set[str] = set()
    chosen = []
    for event in sorted(events, key=_order):
        session = event.get("session")
        if (
            event.get("type") != TURN_EVENT
            or not isinstance(session, Mapping)
            or session.get("id") != session_id
            or _agent(event) is None
        ):
            continue
        key = event.get("event_id")
        if isinstance(key, str):
            if key in seen:
                continue
            seen.add(key)
        chosen.append(event)
    return chosen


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
) -> DetectionInput | None:
    """The whole discussion so far, from every event collected for the session.

    While the session runs, only rounds in which every participant has a turn are returned,
    and none until some agent has spoken twice. A round missing a participant, and every later
    one, is held back because a submitted round can never be revised. Once the session has
    ended, missing turns are filled with an empty message and no choice and every round with at
    least one real turn is kept. Returns None when there is
    nothing to submit; raises ``MappingError`` when the record breaks the input rules.
    """
    per_agent: dict[str, list[tuple[str, int | None]]] = {}
    question: str | None = None
    for event in _turn_events(session_id, events):
        name = _agent(event)
        assert name is not None
        if question is None:
            question = _text(_field(event, "input"), ("prompt", *_TEXT_KEYS))
        per_agent.setdefault(name, []).append(_message_and_choice(_field(event, "output")))
    if not per_agent:
        return None
    lengths = [len(messages) for messages in per_agent.values()]
    if not session_ended and max(lengths) < 2:
        # The participants are the turns of round 1, so until some agent speaks a second time
        # a single early speaker would look like a complete round of one and the others would
        # revise it later, which the detector refuses.
        return None
    n_rounds = max(lengths) if session_ended else min(lengths)
    turns = [
        ParticipantTurn(
            round=rnd + 1,
            agent=position,
            message=answers[rnd][0] if rnd < len(answers) else "",
            choice=answers[rnd][1] if rnd < len(answers) else None,
        )
        for rnd in range(n_rounds)
        for position, answers in enumerate(per_agent.values())
    ]
    option_ids = {_PLACEHOLDER_ID} | {t.choice for t in turns if t.choice is not None}
    try:
        return DetectionInput(
            session_id=session_id,
            question=question or "",
            options=tuple(AnswerOption(id=i, text="") for i in sorted(option_ids)),
            turns=tuple(turns),
        )
    except ValueError as exc:  # pydantic's ValidationError is a ValueError
        raise MappingError(_rule(exc)) from None
