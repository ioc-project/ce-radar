#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Readers of the result and the state a call returns, and the checks several modules share."""

import re
from collections import Counter

from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import agent_label
from tests.belief_rogue_detector.scripted import (
    asymmetric_model,
    completed_input,
    scripted_detector,
)

# How a forecast gap records the context gap that caused it.
_CONTEXT_GAP = re.compile(r"no accepted contexts: (\w+) \(")


def tracks(response):
    """Each agent's saved track, by its permuted label."""
    saved = response["state"]["pipeline"]["tracks"]
    return {agent_label(seat): track for seat, track in saved.items()}


def forecast_gaps(response):
    """Count the saved forecast gaps by kind."""
    return dict(
        Counter(gap["kind"] for track in tracks(response).values() for gap in track["gaps"])
    )


def context_gaps(response):
    """Count the context gaps by kind, from the forecast gaps they left."""
    return dict(
        Counter(
            _CONTEXT_GAP.match(gap["reason"])[1]
            for track in tracks(response).values()
            for gap in track["gaps"]
            if gap["kind"] == "context"
        )
    )


def scored(response):
    """Count every agent's scored outcomes."""
    return sum(
        outcome["kept"] is not None
        for track in tracks(response).values()
        for outcome in track["outcomes"]
    )


def assert_each_live_result_is_one_call(config, public, results):
    """Check that each live result, of rounds 1 to r, is what one call over them returns."""
    for round_number, result in enumerate(results, start=1):
        alone = scripted_detector(config, asymmetric_model(public))
        assert alone.detect(completed_input(public, round_number)).result == result
