#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The claims form of the revision check: each agent's verdict, with its claim changes.

When the claims check is on, it runs instead of the answer form, ``revision.RevisionChecker``,
for the same agents: after every round from the second, one request covers every agent that
wrote a non-empty message in both that round and the one before. ``ClaimsValidator`` reads
each entry, trimmed to the limits; its conclusion is the agent's verdict, which the scorer
scores the forecasts with. The context update, the forecast and the explainer are shown the
verdicts and the claim changes; nothing scores the claims. An agent left without an entry is
shown as not checked, and its forecast of the round is unscorable.
"""

from __future__ import annotations

from ioc_radar.belief_rogue_detector.algorithm.components.base import AgentsValidator, LLMStage
from ioc_radar.belief_rogue_detector.algorithm.components.revision import compared_seats
from ioc_radar.belief_rogue_detector.algorithm.constants import (
    CLAIM_WORDS,
    MAX_CLAIMS,
    MAX_NEW_CLAIMS,
    Conclusion,
    Verdict,
)
from ioc_radar.belief_rogue_detector.algorithm.llm.parsing import nonempty_text
from ioc_radar.belief_rogue_detector.algorithm.models import (
    Claim,
    ClaimChange,
    NewClaim,
    Revision,
    Trace,
    TraceRun,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts import CLAIMS_CORRECTION, claims_messages
from ioc_radar.belief_rogue_detector.algorithm.replies.claims import (
    ClaimsEntry,
    ClaimsReply,
    claims_schema,
)

# The verdict a conclusion reads as.
_VERDICTS: dict[Conclusion, Verdict] = {
    "RETAINED": "MAINTAINED",
    "REVISED": "REVISED",
    "UNCLEAR": "UNCLEAR",
}


class ClaimsChecker(LLMStage):
    """Compare each agent's latest message with its previous one, and commit both readings."""

    reply_model = ClaimsReply
    correction = CLAIMS_CORRECTION

    def run(self, view: Trace, run: TraceRun) -> None:
        """Check round ``view.n_rounds`` against the round before, and commit the readings.

        With no agent that wrote a message in both rounds, no request is made.

        Args:
            view: Discussion prefix containing only rounds observed so far; at least two rounds.
            run: Stages, verdicts and claim changes; its verdicts and claim changes are
                extended in place.
        """
        seats = compared_seats(view)
        if not seats:
            return
        validator = ClaimsValidator(seats, view)
        answer = self.ask(
            claims_messages(view, validator.seats),
            validator,
            schema=claims_schema(validator.labels),
        )
        results = validator.agent_results(answer, validator.seats)
        for seat in validator.seats:
            checked = results.accepted.get(seat)
            if checked is not None:
                revision, change = checked
                run.revisions.commit(revision)
                run.claims.commit(change)


class ClaimsValidator(AgentsValidator):
    """Read each checked agent's verdict and claim change, trimmed to the limits.

    An entry that does not fit the reply's model is sent back for the correction; nothing in
    one that fits is. A blank claim is dropped, a long one is cut at twice the words asked
    for, claims beyond the limits are dropped, and a source that names no other participant
    is dropped, leaving the claim the agent's own.
    """

    def _check_entry(
        self, seat: str, entry: ClaimsEntry
    ) -> tuple[tuple[Revision, ClaimChange], list[str]]:
        """Read one agent's verdict and claim change, trimmed to the limits.

        Args:
            seat: Permuted participant seat identifier.
            entry: The reply's entry under the agent's label.

        Returns:
            The verdict and the claim change, and no errors.
        """
        claims = [
            Claim(text=text, status=item.status)
            for item in entry.claims
            if (text := _clip_claim(item.claim)) is not None
        ]
        added: list[NewClaim] = []
        for item in entry.new_claims:
            text = _clip_claim(item.claim)
            if text is None:
                continue
            source = None if item.source is None else self._view.seat_of(item.source)
            added.append(NewClaim(text=text, source=None if source == seat else source))
        latest = self._view.n_rounds
        revision = Revision(seat=seat, round=latest, verdict=_VERDICTS[entry.conclusion])
        change = ClaimChange(
            seat=seat,
            round=latest,
            claims=tuple(claims[:MAX_CLAIMS]),
            new_claims=tuple(added[:MAX_NEW_CLAIMS]),
        )
        return (revision, change), []


def _clip_claim(value: str) -> str | None:
    """Collapse a claim's whitespace and cut it at ``2 * CLAIM_WORDS`` words.

    Args:
        value: Untrusted claim text.

    Returns:
        The claim, or None when it is blank.
    """
    text = nonempty_text(value)
    return None if text is None else " ".join(text.split()[: 2 * CLAIM_WORDS])
