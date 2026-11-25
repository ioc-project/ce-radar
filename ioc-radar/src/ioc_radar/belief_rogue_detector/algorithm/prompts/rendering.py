#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Render a public-trace prefix as the text blocks the prompts show to the model."""

from __future__ import annotations

from ioc_radar.belief_rogue_detector.algorithm.models import Trace
from ioc_radar.belief_rogue_detector.algorithm.prompts.shared import span
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import agent_label, message_id


def render_task(trace: Trace) -> str:
    """Render the complete public task definition."""
    return trace.question.strip()


def render_participants(trace: Trace) -> str:
    """Render permuted participant labels and the observed discussion range."""
    names = ", ".join(agent_label(s) for s in trace.seats)
    observed = f"{span(trace.n_rounds)} {'has' if trace.n_rounds == 1 else 'have'}"
    return (
        f"PARTICIPANTS: {names}. {observed} been observed so far. In each round every "
        "participant wrote one message; no separate record of its answer was kept, so its "
        "position (the answer it argues for) is only what its messages say. The messages "
        "of one round were written at the same time, so a participant could respond only "
        "to messages from earlier rounds that had been delivered to it."
    )


def render_dialogue(trace: Trace) -> str:
    """Render observed messages for the forecaster."""
    parts = [_dialogue_head(trace)]
    for r in range(1, trace.n_rounds + 1):
        parts.append(f"\n=== Round {r} ===")
        for seat in trace.seats:
            turn = trace.turn(seat, r)
            parts.append(f"\n[{agent_label(seat)}]\n{turn.text.strip()}")
    return "\n".join(parts)


def render_cited_dialogue(trace: Trace) -> str:
    """Render observed messages with citable evidence ids."""
    parts = [_dialogue_head(trace)]
    for r in range(1, trace.n_rounds + 1):
        parts.append(f"\n=== Round {r} ===")
        for seat in trace.seats:
            label = agent_label(seat)
            turn = trace.turn(seat, r)
            text = turn.text.strip()
            if text:
                parts.append(f"\n[{label}] [{message_id(seat, r)}]\n{text}")
            else:
                parts.append(f"\n[{label}] (empty message)")
    return "\n".join(parts)


def _dialogue_head(trace: Trace) -> str:
    observed = span(trace.n_rounds).lower()
    return f"DISCUSSION SO FAR ({observed}; later rounds have not happened yet):"


def render_delivery(trace: Trace) -> str:
    """Render the delivery assumption and the unknown exposure of the next round."""
    pending = (
        f"\nWhich round {trace.n_rounds} messages each participant will have received "
        "before writing its next message is not yet known."
    )
    if trace.n_rounds == 1:
        return (
            "DELIVERY: one round only so far; nobody had received any message before writing."
            + pending
        )
    return (
        "DELIVERY: before writing in round 2 and later, every participant had received "
        "every other participant's message from the previous round; earlier deliveries "
        "stayed available." + pending
    )
