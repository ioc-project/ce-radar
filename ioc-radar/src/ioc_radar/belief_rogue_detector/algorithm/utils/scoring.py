#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Shared numerics: posteriors and key rounds."""

from __future__ import annotations

import math
from collections.abc import Mapping

from ioc_radar.belief_rogue_detector.algorithm.constants import (
    HYPOTHESES,
    PROBABILITY_FLOOR,
    Hypothesis,
)


def posterior_of(loglik: Mapping[Hypothesis, float]) -> dict[Hypothesis, float]:
    """Normalize accumulated account likelihoods using equal priors.

    Args:
        loglik: Accumulated log-likelihood for each behavioral account.

    Returns:
        Account probabilities normalized to sum to one.
    """
    # Log-sum-exp shifted by the largest value, so no exponential overflows.
    top = max(loglik[h] for h in HYPOTHESES)
    norm = top + math.log(sum(math.exp(loglik[h] - top) for h in HYPOTHESES))
    return {h: math.exp(loglik[h] - norm) for h in HYPOTHESES}


def outcome_loglik(keep: float, kept: bool) -> float:
    """Score a binary outcome with the detector's probability floor."""
    p = min(max(keep, PROBABILITY_FLOOR), 1.0 - PROBABILITY_FLOOR)
    return math.log(p if kept else 1.0 - p)
