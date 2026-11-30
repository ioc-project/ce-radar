#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Reference analysis: map the task from its text alone, without a verdict, before any round.

The context updater shows the reference beside the discussion. Forecasts receive the
accepted conditional contexts without the reference itself.
"""

from __future__ import annotations

from ioc_radar.belief_rogue_detector.algorithm.components.base import LLMStage, Validator
from ioc_radar.belief_rogue_detector.algorithm.llm.parsing import nonempty_text
from ioc_radar.belief_rogue_detector.algorithm.models import ReferenceRecord, Trace
from ioc_radar.belief_rogue_detector.algorithm.prompts import (
    REFERENCE_CORRECTION,
    reference_messages,
)
from ioc_radar.belief_rogue_detector.algorithm.replies.reference import (
    REFERENCE_SCHEMA,
    ReferenceReply,
)


class Reference(LLMStage):
    """Ask for the task-only reference analysis: what the task settles and leaves open."""

    reply_model = ReferenceReply
    correction = REFERENCE_CORRECTION

    def run(self, trace: Trace) -> ReferenceRecord:
        """Request the task-only reference analysis.

        Args:
            trace: Public discussion trace to analyze; only its task is shown.

        Returns:
            The stage record, whose ``reference`` is None when no reply was usable.
        """
        answer = self.ask(
            reference_messages(trace),
            ReferenceValidator(),
            schema=REFERENCE_SCHEMA,
        )
        return ReferenceRecord(status=answer.status, reference=answer.value)


class ReferenceValidator(Validator):
    """Check that the reference gives its analysis."""

    def check(self, reply: ReferenceReply) -> tuple[ReferenceReply | None, list[str]]:
        """Check the reference's analysis.

        Args:
            reply: The parsed reply.

        Returns:
            The reference, or no value and why it is unusable.
        """
        if nonempty_text(reply.analysis) is None:
            return None, ["analysis must be a non-empty string"]
        return reply, []
