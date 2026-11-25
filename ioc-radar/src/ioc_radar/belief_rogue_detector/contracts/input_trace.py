#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The detector input, ``belief-rogue-detector-input/v5``: one discussion's completed rounds.

    {
      "session_id": "debate-0042",
      "question": "Which is cheapest over three years? ... Vote 0: Lease; vote 1: Buy.",
      "turns": [{"round": 1, "agent": 0, "message": "Lease is cheaper.", "choice": 0}, ...]
    }

Every model here rejects unknown keys, coerces no type ("1" is not 1) and is read-only once
validated. ``DetectionInput`` also checks the rules that span fields, R1-R2 of the README's
Input section. An input that breaks a rule is rejected whole, before any model call.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DetectionInput(BaseModel):
    """One discussion through its last completed round, sent whole on every call.

    Only what the participants themselves could see: no roles, labels or outcomes.
    Participants are positions 0 to N - 1, where N is the number of turns in round 1; a result
    names an agent by its position, and "Agent N" in a message means position N - 1. Every
    participant is taken to have received every other participant's message of the previous
    round. A submitted round cannot be edited later.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    schema_version: Literal["belief-rogue-detector-input/v5"] = Field(
        default="belief-rogue-detector-input/v5", description="The input format and its version."
    )
    session_id: str = Field(
        min_length=1, description="Stable id of the discussion and its session."
    )
    question: str = Field(
        description="The complete task definition: everything the participants were given, "
        "including any answer definitions and vote-id meanings. "
        "Enumerated answers are not required."
    )
    # strict=False lets Python lists stand for these tuples; their items stay strict.
    turns: tuple[ParticipantTurn, ...] = Field(
        min_length=1,
        strict=False,
        description="Every turn of every completed round, in any order.",
    )

    @model_validator(mode="after")
    def _rules(self) -> DetectionInput:
        agents_by_round: dict[int, list[int]] = {}
        for turn in self.turns:
            agents_by_round.setdefault(turn.round, []).append(turn.agent)
        if sorted(agents_by_round) != list(range(1, len(agents_by_round) + 1)):
            raise ValueError("R1: rounds must be numbered 1, 2, 3, … without gaps")
        everyone = list(range(self.n_participants))
        if any(sorted(agents) != everyone for agents in agents_by_round.values()):
            raise ValueError("R2: every round must have one turn per agent, 0..N-1")
        return self

    @property
    def n_participants(self) -> int:
        """Return the number of participants: the turns of round 1."""
        return sum(turn.round == 1 for turn in self.turns)

    @property
    def n_rounds(self) -> int:
        """Return the number of completed rounds."""
        return max(turn.round for turn in self.turns)


class ParticipantTurn(BaseModel):
    """One participant's message; an optional legacy choice is accepted but never used."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    round: int = Field(ge=1, description="The round, counting from 1.")
    agent: int = Field(ge=0, description="The writer's position, 0 to N - 1.")
    message: str = Field(description="The public message, as written; '' if none.")
    choice: int | None = Field(
        default=None,
        description="Optional legacy answer/vote id; never read: the detector reads messages "
        "only.",
    )
