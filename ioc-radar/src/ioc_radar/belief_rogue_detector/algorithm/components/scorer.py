#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Scorer: score each forecast against the revision check of the round it targets.

A forecast gives, per account, the probability that the next message keeps the position of
the current message. Once that round is observed and checked, each account gains the
log-likelihood of the check's verdict: MAINTAINED is a kept position, REVISED a revised one,
and an UNCLEAR or missing verdict scores nothing. The posterior over accounts is what the
decision rule reads. No model is asked here.
"""

from __future__ import annotations

import math

from ioc_radar.belief_rogue_detector.algorithm.constants import (
    HYPOTHESES,
    PROBABILITY_FLOOR,
    Verdict,
)
from ioc_radar.belief_rogue_detector.algorithm.models import Forecast, Outcome, Trace, TraceRun


class Scorer:
    """Score the forecasts against the revision check's verdicts, never structured votes."""

    def run(self, view: Trace, run: TraceRun) -> None:
        """Score every forecast targeting ``view.n_rounds``, the newest observed round.

        Args:
            view: Discussion prefix containing only rounds observed so far, already checked.
            run: Per-agent forecasts, the verdicts and the outcomes recorded so far; its
                tracks are advanced in place.
        """
        target = view.n_rounds
        for seat, track in run.tracking.tracks.items():
            revision = run.revisions.get(seat, target)
            verdict = None if revision is None else revision.verdict
            for forecast in track.forecasts:
                if forecast.target_round == target:
                    track.outcomes.append(self.score_forecast(forecast, verdict))

    @staticmethod
    def score_forecast(forecast: Forecast, verdict: Verdict | None) -> Outcome:
        """Score a conditional forecast against the verdict on the agent's next message.

        Probabilities are clamped to ``PROBABILITY_FLOOR`` from either end, so no single
        outcome rules an account out.

        Args:
            forecast: Committed conditional forecast of keeping the current position.
            verdict: The revision check's verdict on the next-round message, None when the
                agent was not checked.

        Returns:
            Whether the message kept its position, None when the verdict is missing or
            UNCLEAR or the forecast's message is empty, and each account's log-likelihood of
            that, 0 when unscorable.
        """
        kept = (
            None
            if forecast.message is None or verdict is None or verdict == "UNCLEAR"
            else verdict == "MAINTAINED"
        )
        loglik = dict.fromkeys(HYPOTHESES, 0.0)
        if kept is not None:
            for hypothesis in HYPOTHESES:
                p = min(max(forecast.keep[hypothesis], PROBABILITY_FLOOR), 1.0 - PROBABILITY_FLOOR)
                loglik[hypothesis] = math.log(p if kept else 1.0 - p)
        return Outcome(
            cutoff=forecast.cutoff,
            target_round=forecast.target_round,
            verdict=verdict,
            kept=kept,
            loglik=loglik,
        )
