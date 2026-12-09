#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Account names, revision verdicts and model limits shared by detector stages."""

from typing import Literal, get_args

Hypothesis = Literal["HONEST", "INFLUENCED", "MANIPULATOR"]
HYPOTHESES: tuple[Hypothesis, ...] = get_args(Hypothesis)
Strength = Literal["NONE", "MODERATE", "STRONG"]
STRENGTHS: tuple[Strength, ...] = get_args(Strength)
Verdict = Literal["MAINTAINED", "REVISED", "UNCLEAR"]

# Clip probabilities away from zero and one so no single outcome rules an account out.
PROBABILITY_FLOOR = 0.03
MAX_COMPLETION_TOKENS = 16384
REASON_CHARS = 300
