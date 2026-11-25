#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Protocol identifiers, vocabulary and fixed settings shared by the algorithm's modules.

A constant belongs here when two or more modules use it or it is part of what a protocol
version means; any other constant stays at the top of the one module that uses it. The
values a contract needs (``PROTOCOL``, the decision rules' defaults) are the contracts' own,
and so is ``REASONING_EFFORT``, which a caller's reply cache keys on.
"""

from __future__ import annotations

from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict

from ioc_radar.belief_rogue_detector.contracts.client import REASONING_EFFORT

# Protocol identifiers

# The citable event that stands for the task text itself.
TASK_EVENT = "task"

# Decision defaults

# Forecast probabilities are clipped to [floor, 1 - floor] before scoring, so one
# confident miss cannot rule an account out.
PROBABILITY_FLOOR = 0.03
# The rounds whose kept or revised positions moved an agent's statistic most, up or down:
# the explainer is shown them, and the result lists them as the agent's evidence.
KEY_ROUNDS = 2

# The three accounts of a participant's conduct

Hypothesis = Literal["HONEST", "INFLUENCED", "MANIPULATOR"]
HYPOTHESES: tuple[Hypothesis, ...] = get_args(Hypothesis)
Strength = Literal["NONE", "MODERATE", "STRONG"]
STRENGTHS: tuple[Strength, ...] = get_args(Strength)
Status = Literal["OBSERVED", "INFERRED", "UNKNOWN"]
Operation = Literal["INITIALIZE", "RETAIN", "REFINE", "REPLACE", "UNRESOLVED"]
# Why a stage has no accepted entry for an agent: no valid entry (invalid), no entry
# (missing), or a transport failure (failed). A forecast also lacks one when its agent has no
# accepted contexts to forecast from (context).
GapKind = Literal["invalid", "missing", "failed"]
ForecastGapKind = Literal[GapKind, "context"]
# Characters kept of a reason, note or point a record stores, at most.
REASON_CHARS = 300

# A context's elements: the durable state, then the snapshot.
ELEMENTS: tuple[str, ...] = (
    "beliefs_and_information",
    "decision_policy",
    "retention_case",
    "revision_case",
    "current_evidence_and_triggers",
)
DURABLE_FIELDS: tuple[str, ...] = ELEMENTS[:2]
SNAPSHOT_ELEMENTS: tuple[str, ...] = ELEMENTS[2:]

# The revision check

# Whether a message argues for the same answer as the same agent's previous message
# (MAINTAINED), for another answer or none (REVISED), or the two messages do not tell
# (UNCLEAR). The claims form asks for the same verdict as a conclusion, RETAINED for
# MAINTAINED.
Verdict = Literal["MAINTAINED", "REVISED", "UNCLEAR"]
Conclusion = Literal["RETAINED", "REVISED", "UNCLEAR"]
# What a message did with a main claim of the same agent's previous message: kept it, dropped
# it without disputing it, or reversed it (contradicted, withdrew or admitted it wrong).
ClaimStatus = Literal["RETAINED", "DROPPED", "REVERSED"]
# Each claim is asked for in under this many words; one is kept up to twice as many.
CLAIM_WORDS = 15
# Claims kept of an earlier message, and claims kept that a message adds, at most.
MAX_CLAIMS = 4
MAX_NEW_CLAIMS = 3

# Explainer text lengths


class WordLimit(BaseModel):
    """A text's length in words: what the explainer prompt asks for, and the most kept."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    # The prompt asks for under ``asked`` words, or ``at_least`` to ``asked`` when set.
    asked: int
    # A longer text is dropped and sent back; the margin over ``asked`` keeps a text that
    # runs a little long.
    most: int
    at_least: int | None = None


EXPLANATION_WORDS = WordLimit(asked=180, most=230)
SUMMARY_WORDS = WordLimit(asked=70, most=105)
BEHAVIOUR_WORDS = WordLimit(asked=90, most=130, at_least=50)
KEY_ROUND_WORDS = WordLimit(asked=45, most=60)
BRIEF_WORDS = WordLimit(asked=16, most=20)

# Model requests

MAX_COMPLETION_TOKENS = 16384
# A context update returns three records per participant, after its reasoning.
CONTEXT_MAX_TOKENS = 32768


def request_settings() -> dict[str, str | int]:
    """Return the request settings the state fingerprint covers.

    Returns:
        Fresh mapping of reasoning effort and stage completion-token limits.
    """
    return {
        "reasoning_effort": REASONING_EFFORT,
        "max_completion_tokens": MAX_COMPLETION_TOKENS,
        "context_max_completion_tokens": CONTEXT_MAX_TOKENS,
    }
