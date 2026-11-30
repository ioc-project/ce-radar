#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Forecaster: ask for each agent's keep-probability under every account, and commit it.

The forecast event is "the next message keeps the position of the current message": it argues
for the same answer, as the revision check of the next round will read it. Only agents with
contexts accepted at this checkpoint are forecast. The request is sent once per forecast
sample, each with the participants in another order; ``ForecastValidator`` checks each entry
against the observed prefix, and an agent's forecast is the first valid sample's reading with
the mean of its valid samples' probabilities.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from pydantic import ValidationError

from ioc_radar.belief_rogue_detector.algorithm.components.base import (
    AgentResults,
    AgentsValidator,
    Answer,
    LLMStage,
)
from ioc_radar.belief_rogue_detector.algorithm.constants import HYPOTHESES, REASON_CHARS
from ioc_radar.belief_rogue_detector.algorithm.llm.parsing import clip
from ioc_radar.belief_rogue_detector.algorithm.llm.schema import validation_problems
from ioc_radar.belief_rogue_detector.algorithm.models import Challenge, Forecast, Trace, TraceRun
from ioc_radar.belief_rogue_detector.algorithm.prompts import (
    FORECAST_CORRECTION,
    forecast_messages,
    render_claim_changes,
    render_hypotheses,
    sample_order,
)
from ioc_radar.belief_rogue_detector.algorithm.replies.forecast import (
    ChallengeReply,
    ForecastEntry,
    ForecastReply,
    forecast_schema,
)


class Forecaster(LLMStage):
    """Forecast each agent's keep-probability under every account, and commit the forecasts."""

    reply_model = ForecastReply
    correction = FORECAST_CORRECTION

    def run(self, view: Trace, run: TraceRun, context_gaps: Mapping[str, str]) -> None:
        """Request and commit the forecasts for one checkpoint.

        An agent without contexts at this checkpoint gets a ``context`` gap instead of a
        forecast; with no agent left, no request is made. An agent no sample gave a valid
        entry gets the gap of the first sample's request.

        Args:
            view: Discussion prefix containing only rounds observed so far.
            run: Stages, verdicts, claim changes, contexts and participant tracks; its tracks
                are advanced in place.
            context_gaps: Each agent whose contexts this checkpoint did not update, by seat,
                with the gap's kind and reason.
        """
        cutoff = view.n_rounds
        frozen = run.contexts.frozen(cutoff)
        for seat, gap in context_gaps.items():
            reason = f"no accepted contexts: {gap}"
            run.tracking.record_gap(seat, cutoff, "context", reason[:REASON_CHARS])
        if not frozen:
            return
        hypotheses = render_hypotheses(run.models.models)
        claims = render_claim_changes(view, run.claims) if run.config.claims else None
        samples: list[tuple[Answer, AgentResults]] = []
        for sample in range(1, run.config.forecast_samples + 1):
            validator = ForecastValidator(
                [seat for seat in sample_order(view.seats, sample) if seat in frozen], view
            )
            answer = self.ask(
                forecast_messages(
                    view=view,
                    hypotheses=hypotheses,
                    frozen=frozen,
                    revisions=run.revisions,
                    claims=claims,
                    sample=sample,
                ),
                validator,
                schema=forecast_schema(validator.labels),
            )
            samples.append((answer, validator.agent_results(answer, validator.seats)))
        first_answer, first = samples[0]
        for seat in (seat for seat in view.seats if seat in frozen):
            valid = [r.accepted[seat] for _, r in samples if seat in r.accepted]
            if valid:
                run.tracking.commit(seat, _combined(valid))
            else:
                kind, reason = first.gap(seat, first_answer, otherwise="no usable entry")
                run.tracking.record_gap(seat, cutoff, kind, reason)


def _combined(samples: Sequence[Forecast]) -> Forecast:
    """Combine an agent's valid samples: the first one's reading, the mean probabilities.

    Args:
        samples: The agent's valid forecasts, in sample order; at least one.

    Returns:
        The first forecast, with each account's probability the mean over the samples.
    """
    first = samples[0]
    if len(samples) == 1:
        return first
    keep = {h: sum(s.keep[h] for s in samples) / len(samples) for h in HYPOTHESES}
    return first.model_copy(update={"keep": keep})


class ForecastValidator(AgentsValidator):
    """Check each agent's forecast entry against the observed prefix.

    A keep-probability outside 0..1 rejects the entry. A challenge part that does not fit the
    discussion is dropped.
    """

    def _check_entry(self, seat: str, entry: ForecastEntry) -> tuple[Forecast | None, list[str]]:
        """Check one agent's forecast and build it.

        Args:
            seat: Permuted participant seat identifier.
            entry: The reply's entry under the agent's label.

        Returns:
            The forecast and no errors, or None and why it is unusable.
        """
        view = self._view
        cutoff = view.n_rounds
        try:
            forecast = Forecast(
                cutoff=cutoff,
                target_round=cutoff + 1,
                message=view.latest_message(seat),
                challenge=self._challenge(entry.challenge),
                note=clip(entry.note, REASON_CHARS),
                keep={hypothesis: getattr(entry.keep, hypothesis) for hypothesis in HYPOTHESES},
            )
        except ValidationError as exc:
            return None, [validation_problems(exc)]
        return forecast, []

    def _challenge(self, raw: ChallengeReply) -> Challenge:
        """Read the challenge the agent faces, dropping each part not in the discussion.

        Args:
            raw: The entry's challenge.

        Returns:
            The challenge: its source, round, point and strength.
        """
        view = self._view
        round_number = raw.round
        if round_number is not None and not 1 <= round_number <= view.n_rounds:
            round_number = None
        return Challenge(
            seat=None if raw.source is None else view.seat_of(raw.source),
            round=round_number,
            point=clip(raw.point, REASON_CHARS),
            strength=raw.strength,
        )
