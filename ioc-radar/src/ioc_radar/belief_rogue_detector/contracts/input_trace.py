#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The streaming input contract for one completed round."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ParticipantTurn(BaseModel):
    """One participant's message; a turn carries no structured vote."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    round: int = Field(ge=1, description="The round number. Must match RoundInput.round.")
    agent: int = Field(ge=0, description="The writer's position, 0 to N - 1.")
    message: str = Field(description="The public message, as written; '' if none.")


class RoundInput(BaseModel):
    """The public messages from one completed round of a streaming session.

    Start at round 1 with the question. With a saved checkpoint, send round
    ``state.observed + 1`` to advance or round ``state.observed`` to retry the same messages.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    schema_version: Literal["belief-rogue-detector-round/v1"] = "belief-rogue-detector-round/v1"
    session_id: str = Field(min_length=1, max_length=256)
    round: int = Field(
        ge=1,
        le=2**63 - 2,
        description="Completed round number, starting at 1. Every turn must match it.",
    )
    question: str | None = Field(
        default=None,
        max_length=4000,
        description="The full task, required in round 1. If repeated, it must match the original.",
    )
    turns: tuple[ParticipantTurn, ...] = Field(
        min_length=1,
        max_length=16,
        strict=False,
        description="One turn per agent in this round. Keep the same agent indices across rounds.",
    )

    @model_validator(mode="after")
    def _check_round(self) -> RoundInput:
        if self.round == 1 and self.question is None:
            raise ValueError("round 1 requires the task in question")
        if any(turn.round != self.round for turn in self.turns):
            raise ValueError("every turn must belong to the supplied round")
        if sorted(turn.agent for turn in self.turns) != list(range(len(self.turns))):
            raise ValueError("a round must have one turn per agent, 0..N-1")
        if sum(len(turn.message.encode("utf-8")) for turn in self.turns) > 16_000:
            raise ValueError("the streaming round exceeds 16,000 UTF-8 bytes")
        return self
