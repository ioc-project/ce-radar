#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The revision check: whether each agent's latest message keeps the position of its previous one.

After every round from the second, one request covers every agent that wrote a non-empty
message in both that round and the one before, and gives each a verdict: MAINTAINED, REVISED
or UNCLEAR. Its answer form, ``RevisionChecker``, asks for the verdicts alone; its claims
form, ``claims.ClaimsChecker``, which runs instead when the claims check is on, asks for each
verdict with the agent's claim changes. The scorer scores the forecasts that targeted the
round with the verdicts, and every later request is shown them. An agent left without a
verdict is shown as not checked, and its forecast of the round is unscorable.
"""

from __future__ import annotations

from ioc_radar.belief_rogue_detector.algorithm.components.base import AgentsValidator, LLMStage
from ioc_radar.belief_rogue_detector.algorithm.models import Revision, Trace, TraceRun
from ioc_radar.belief_rogue_detector.algorithm.prompts import (
    REVISION_CORRECTION,
    revision_messages,
)
from ioc_radar.belief_rogue_detector.algorithm.replies.revision import (
    RevisionEntry,
    RevisionReply,
    revision_schema,
)


class RevisionChecker(LLMStage):
    """Compare each agent's latest message with its previous one, and commit the verdicts."""

    reply_model = RevisionReply
    correction = REVISION_CORRECTION

    def run(self, view: Trace, run: TraceRun) -> None:
        """Check round ``view.n_rounds`` against the round before, and commit the verdicts.

        With no agent that wrote a message in both rounds, no request is made.

        Args:
            view: Discussion prefix containing only rounds observed so far; at least two rounds.
            run: Stages and verdicts; its verdicts are extended in place.
        """
        seats = compared_seats(view)
        if not seats:
            return
        validator = RevisionValidator(seats, view)
        answer = self.ask(
            revision_messages(view, validator.seats),
            validator,
            schema=revision_schema(validator.labels),
        )
        results = validator.agent_results(answer, validator.seats)
        for seat in validator.seats:
            revision = results.accepted.get(seat)
            if revision is not None:
                run.revisions.commit(revision)


class RevisionValidator(AgentsValidator):
    """Read each checked agent's verdict.

    An entry that does not fit the reply's model is sent back for the correction; every
    entry that fits is accepted.
    """

    def _check_entry(self, seat: str, entry: RevisionEntry) -> tuple[Revision, list[str]]:
        """Read one agent's verdict for the latest round.

        Args:
            seat: Permuted participant seat identifier.
            entry: The reply's entry under the agent's label.

        Returns:
            The verdict, and no errors.
        """
        return Revision(seat=seat, round=self._view.n_rounds, verdict=entry.verdict), []


def compared_seats(view: Trace) -> list[str]:
    """List the agents whose latest message the revision check compares with the one before.

    Args:
        view: Discussion prefix containing only rounds observed so far; at least two rounds.

    Returns:
        The seats with a non-empty message in both of the last two rounds, in seat order.
    """
    latest = view.n_rounds
    return [
        seat
        for seat in view.seats
        if view.has_message(seat, latest - 1) and view.has_message(seat, latest)
    ]
