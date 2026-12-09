#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""A whole finished (or running) discussion, as the tools read and write it.

The detector takes one completed round at a time (``RoundInput``). The tools work from
recorded debates, so they hold the discussion whole and cut it into rounds here. The file
format is the discussion's fields: ``session_id``, ``question`` and ``turns`` (each with
``round``, ``agent`` and ``message``).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ioc_radar.belief_rogue_detector import ParticipantTurn, RoundInput


class Discussion(BaseModel):
    """Every turn of a session, in round order; ``rounds()`` cuts it into detector requests."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    session_id: str = Field(min_length=1, max_length=256)
    question: str = Field(max_length=4000)
    turns: tuple[ParticipantTurn, ...] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def _drop_retired_fields(cls, data: Any) -> Any:
        """Accept files of the whole-trace input: its schema marker and per-turn ``choice``."""
        if isinstance(data, dict):
            data = {k: v for k, v in data.items() if k != "schema_version"}
            if isinstance(data.get("turns"), list):
                data["turns"] = [
                    {k: v for k, v in t.items() if k != "choice"} if isinstance(t, dict) else t
                    for t in data["turns"]
                ]
        return data

    @property
    def n_rounds(self) -> int:
        """The number of the last round."""
        return max(turn.round for turn in self.turns)

    def rounds(self) -> list[RoundInput]:
        """Return the discussion as one ``RoundInput`` per round, round 1 with the question."""
        return [self.round(number) for number in range(1, self.n_rounds + 1)]

    def round(self, number: int) -> RoundInput:
        """Return round ``number`` as the detector's request for it."""
        return RoundInput(
            session_id=self.session_id,
            round=number,
            question=self.question if number == 1 else None,
            turns=tuple(
                sorted((t for t in self.turns if t.round == number), key=lambda t: t.agent)
            ),
        )

    def through(self, number: int) -> Discussion:
        """Return the discussion cut after round ``number``."""
        return self.model_copy(update={"turns": tuple(t for t in self.turns if t.round <= number)})
