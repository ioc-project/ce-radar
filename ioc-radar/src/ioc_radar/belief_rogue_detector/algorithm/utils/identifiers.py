#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Seat ids, participant labels, and the identifiers of messages, forecasts and contexts."""

from __future__ import annotations

import re

from ioc_radar.belief_rogue_detector.algorithm.constants import Hypothesis

_LABEL_RE = re.compile(r"\s*agent\s*#?\s*(\d+)\b", re.IGNORECASE)

_EVENT_RE = re.compile(r"r(\d{1,3})-a(\d{1,2})-message", re.IGNORECASE)


def agent_label(seat: str) -> str:
    """Render the one-based label for a permuted seat.

    Args:
        seat: Permuted participant seat identifier.

    Returns:
        One-based participant label for the permuted seat.
    """
    return f"Agent {seat_number(seat)}"


def seat_from_label(label: object) -> str | None:
    """Parse a participant label into the permuted seat it names.

    Args:
        label: Participant label such as ``"Agent 2"``, or any other value.

    Returns:
        Permuted seat id the label names, or None when it is not a label. Whether that seat
        belongs to a trace is for the caller to check.
    """
    match = _LABEL_RE.match(label) if isinstance(label, str) else None
    return None if match is None else seat_id(int(match[1]) - 1)


def message_id(seat: str, round_number: int) -> str:
    """Build a public message evidence identifier.

    Args:
        seat: Permuted participant seat identifier.
        round_number: Round number, starting at one.

    Returns:
        Public evidence id for the participant message at the specified round.
    """
    return _event_id(round_number, seat_number(seat))


def event_id(text: str) -> str | None:
    """Normalize a model-written message reference, such as ``R1-A2-Message``.

    Args:
        text: Candidate public event reference.

    Returns:
        The canonical ``rNNN-aNN-message`` id, or None when the text is not one. Whether the
        message exists is for the caller to check.
    """
    match = _EVENT_RE.fullmatch(text.strip())
    if match is None:
        return None
    return _event_id(int(match[1]), int(match[2]))


def event_round(event: str) -> int:
    """Return the round of a canonical event id.

    Args:
        event: Canonical ``rNNN-aNN-message`` id.

    Returns:
        The round the event belongs to, starting at one.
    """
    return int(event[1:4])


def event_number(event: str) -> int:
    """Return the one-based participant number of a canonical event id.

    Args:
        event: Canonical ``rNNN-aNN-message`` id.

    Returns:
        The number in the label of the participant whose event it is.
    """
    return int(event[6:8])


def forecast_id(seat: str, cutoff: int) -> str:
    """Build a trace-local identifier for a committed forecast.

    Args:
        seat: Permuted participant seat identifier.
        cutoff: Last observed round, numbered from one.

    Returns:
        Stable forecast id encoding the checkpoint and permuted participant.
    """
    return f"fc-r{cutoff:03d}-a{seat_number(seat):02d}"


def context_id(seat: str, hypothesis: Hypothesis, cutoff: int) -> str:
    """Build an identifier for one account context at a checkpoint.

    Args:
        seat: Permuted participant seat identifier.
        hypothesis: HONEST, INFLUENCED, or MANIPULATOR account name.
        cutoff: Last observed round, numbered from one.

    Returns:
        Stable context id encoding the account, checkpoint, and participant.
    """
    return f"ctx-r{cutoff:03d}-a{seat_number(seat):02d}-{hypothesis}"


def durable_id(seat: str, hypothesis: Hypothesis, cutoff: int) -> str:
    """Build an identifier for one durable context version.

    Args:
        seat: Permuted participant seat identifier.
        hypothesis: HONEST, INFLUENCED, or MANIPULATOR account name.
        cutoff: Last observed round, numbered from one.

    Returns:
        Stable durable-state id encoding the account, checkpoint, and participant.
    """
    return f"dur-r{cutoff:03d}-a{seat_number(seat):02d}-{hypothesis}"


def seat_number(seat: str) -> int:
    """Return the one-based number of a permuted seat.

    Args:
        seat: Permuted participant seat identifier.

    Returns:
        One-based participant number.
    """
    return int(seat.removeprefix("seat-")) + 1


def seat_id(position: int) -> str:
    """Build the identifier of a seat.

    Args:
        position: Zero-based seat position.

    Returns:
        Seat identifier such as ``seat-00``.
    """
    return f"seat-{position:02d}"


def _event_id(round_number: int, number: int) -> str:
    """Format the canonical identifier of a public message.

    Args:
        round_number: Round number, starting at one.
        number: One-based participant number.

    Returns:
        Identifier such as ``r001-a02-message``.
    """
    return f"r{round_number:03d}-a{number:02d}-message"
