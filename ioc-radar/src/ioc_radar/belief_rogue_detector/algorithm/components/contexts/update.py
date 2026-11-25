#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The context stage: update every agent's three contexts after a round, and commit them.

One request covers every agent. ``ContextValidator`` checks each agent's three records; an
agent is committed only with all three accounts valid, and any other agent gets a gap and
keeps its previous contexts.
"""

from __future__ import annotations

from ioc_radar.belief_rogue_detector.algorithm.components.base import AgentsValidator, LLMStage
from ioc_radar.belief_rogue_detector.algorithm.components.contexts.lineage import Lineage
from ioc_radar.belief_rogue_detector.algorithm.components.contexts.records import RecordChecker
from ioc_radar.belief_rogue_detector.algorithm.constants import (
    CONTEXT_MAX_TOKENS,
    HYPOTHESES,
    Hypothesis,
)
from ioc_radar.belief_rogue_detector.algorithm.models import (
    ContextVersion,
    Trace,
    TraceRun,
    Triplet,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts import (
    CONTEXT_CORRECTION,
    context_messages,
    render_claim_changes,
    render_reference,
)
from ioc_radar.belief_rogue_detector.algorithm.replies.contexts import (
    AgentContexts,
    ContextReply,
    context_schema,
)


class ContextUpdater(LLMStage):
    """Update every agent's three contexts after a round, validate them, and commit them."""

    reply_model = ContextReply
    correction = CONTEXT_CORRECTION
    max_tokens = CONTEXT_MAX_TOKENS

    def run(self, view: Trace, run: TraceRun) -> dict[str, str]:
        """Request, validate and commit the context updates for one checkpoint.

        Args:
            view: Discussion prefix containing only rounds observed so far.
            run: Stages, verdicts, claim changes and active contexts; its contexts are
                advanced in place.

        Returns:
            Each agent not updated, by seat, with the gap's kind and reason.
        """
        previous = {seat: dict(triplet) for seat, triplet in run.contexts.active.items()}
        validator = ContextValidator(view, previous)
        answer = self.ask(
            context_messages(
                view=view,
                reference=render_reference(run.reference.reference),
                previous=previous,
                revisions=run.revisions,
                claims=render_claim_changes(view, run.claims) if run.config.claims else None,
            ),
            validator,
            schema=context_schema(validator.labels),
        )
        results = validator.agent_results(answer, validator.seats)
        lineage = Lineage(run.contexts)
        gaps = {}
        for seat in view.seats:
            triplet = results.accepted.get(seat)
            if triplet is None:
                kind, reason = results.gap(seat, answer, otherwise="no usable records")
                gaps[seat] = f"{kind} ({reason})"
            else:
                lineage.commit(triplet)
        return gaps


class ContextValidator(AgentsValidator):
    """Check each agent's three records against the discussion and its previous contexts."""

    def __init__(self, view: Trace, previous: dict[str, Triplet]) -> None:
        """Bind the prefix and the previous contexts every record is checked against.

        Args:
            view: Discussion prefix containing only rounds observed so far.
            previous: Each agent's active triplet, the parents of its new versions.
        """
        super().__init__(view.seats, view)
        self._events = view.events()
        self._prefix = view.source_sha256()
        self._previous = previous

    def _check_entry(
        self, seat: str, entry: AgentContexts
    ) -> tuple[dict[Hypothesis, ContextVersion] | None, list[str]]:
        """Check one agent's records: a valid record under each account.

        Args:
            seat: Permuted participant seat identifier.
            entry: The reply's records under the agent's label.

        Returns:
            The agent's triplet and no errors, or None and every error.
        """
        parents = self._previous.get(seat) or {}
        errors: list[str] = []
        triplet: dict[Hypothesis, ContextVersion] = {}
        for hypothesis in HYPOTHESES:
            checked = RecordChecker(
                seat=seat,
                hypothesis=hypothesis,
                view=self._view,
                parent=parents.get(hypothesis),
                events=self._events,
                prefix_sha256=self._prefix,
            ).check(getattr(entry, hypothesis))
            if checked.version is None:
                errors += [f"{hypothesis}: {error}" for error in checked.errors]
            else:
                triplet[hypothesis] = checked.version
        if errors:
            return None, errors
        return triplet, []
