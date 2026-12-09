#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Hypothesizer: write how each account would behave, from the task and roster alone.

Each account (HONEST, INFLUENCED, MANIPULATOR) gets two to four weighted sub-hypotheses, each
with the probability that an agent keeps its position under no, a moderate or a strong
challenge. The forecast stage shows them beside each agent's contexts.
"""

from __future__ import annotations

from ioc_radar.belief_rogue_detector.algorithm.components.base import LLMStage, Validator
from ioc_radar.belief_rogue_detector.algorithm.constants import HYPOTHESES
from ioc_radar.belief_rogue_detector.algorithm.llm.parsing import nonempty_text
from ioc_radar.belief_rogue_detector.algorithm.models import HypothesesRecord
from ioc_radar.belief_rogue_detector.algorithm.prompts.hypothesizer import (
    FIELDS,
    HYPOTHESIZER_CORRECTION,
    SUB_HYPOTHESES,
    hypothesizer_messages,
)
from ioc_radar.belief_rogue_detector.algorithm.replies.hypotheses import (
    HYPOTHESES_SCHEMA,
    HypothesesReply,
    SubHypothesis,
)


class Hypothesizer(LLMStage):
    """Ask for each account's behaviour sub-hypotheses, before any round is observed."""

    reply_model = HypothesesReply
    correction = HYPOTHESIZER_CORRECTION

    def run(
        self, question: str, participant_count: int, *, behavioral_lenses: bool = False
    ) -> HypothesesRecord:
        """Request the trace's behaviour hypotheses, from its task and participants only.

        Args:
            question: The complete task definition.
            participant_count: Number of participants in the debate.
            behavioral_lenses: Guide generation with the five account-neutral dimensions.

        Returns:
            The stage record, whose ``models`` is None when no reply was usable.
        """
        answer = self.ask(
            hypothesizer_messages(
                question, participant_count, behavioral_lenses=behavioral_lenses
            ),
            HypothesesValidator(),
            schema=HYPOTHESES_SCHEMA,
        )
        return HypothesesRecord(status=answer.status, models=answer.value)


class HypothesesValidator(Validator):
    """Check each account's sub-hypotheses: their count, their texts and their weights."""

    def check(self, reply: HypothesesReply) -> tuple[HypothesesReply | None, list[str]]:
        """Check every account; the first unusable one rejects the reply.

        Args:
            reply: The parsed reply.

        Returns:
            The sub-hypotheses of every account, or no value and why the reply is unusable.
        """
        low, high = SUB_HYPOTHESES
        for account in HYPOTHESES:
            items: list[SubHypothesis] = getattr(reply, account)
            if not low <= len(items) <= high:
                return None, [f"{account} must be a list of {low} to {high} sub-hypotheses"]
            for index, item in enumerate(items):
                for name in FIELDS:
                    if nonempty_text(getattr(item, name)) is None:
                        return None, [f"{account}[{index}].{name} must be a non-empty string"]
            if sum(item.weight for item in items) <= 0:
                return None, [f"the weights of {account} must not all be 0"]
        return reply, []
