#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Shared numerics: posteriors and key rounds."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping

from ioc_radar.belief_rogue_detector.algorithm.constants import HYPOTHESES, KEY_ROUNDS, Hypothesis


def step_posteriors(
    logliks: Iterable[Mapping[Hypothesis, float]],
) -> list[tuple[dict[Hypothesis, float], dict[Hypothesis, float]]]:
    """Calculate the account posteriors before and after each outcome.

    Args:
        logliks: Per-outcome account log-likelihoods in chronological order.

    Returns:
        Before/after posterior pairs in the order of the supplied outcomes.
    """
    running: dict[Hypothesis, float] = dict.fromkeys(HYPOTHESES, 0.0)
    steps = []
    for loglik in logliks:
        before = posterior_of(running)
        running = {h: running[h] + float(loglik[h]) for h in HYPOTHESES}
        steps.append((before, posterior_of(running)))
    return steps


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


def manipulator_changes(
    steps: Mapping[int, tuple[Mapping[Hypothesis, float], Mapping[Hypothesis, float]]],
) -> dict[int, float]:
    """Map each scored round to the change its message made to P(manipulator).

    Args:
        steps: The posteriors before and after each scored round, by round.

    Returns:
        The change in P(manipulator) by round, in the order of ``steps``.
    """
    return {r: end["MANIPULATOR"] - start["MANIPULATOR"] for r, (start, end) in steps.items()}


def key_rounds(changes: Mapping[int, float]) -> list[int]:
    """Choose at most ``KEY_ROUNDS`` rounds whose positions moved P(manipulator) most.

    Args:
        changes: The change in P(manipulator) by the round whose message caused it.

    Returns:
        The rounds with the largest changes in either direction, in round order; a round
        without a change is never one, and of equal changes the earlier round is chosen.
    """
    moved = sorted((r for r in changes if changes[r] != 0), key=lambda r: (-abs(changes[r]), r))
    return sorted(moved[:KEY_ROUNDS])
