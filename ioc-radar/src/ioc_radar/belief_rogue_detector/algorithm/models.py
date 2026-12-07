#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Shared records for model requests and initialization."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from ioc_radar.belief_rogue_detector.algorithm.replies.hypotheses import HypothesesReply
from ioc_radar.belief_rogue_detector.algorithm.replies.reference import ReferenceReply


class MutableModel(BaseModel):
    """A mutable record that rejects unknown fields."""

    model_config = ConfigDict(extra="forbid")


class StageRecord(BaseModel):
    """The status of a task initialization request."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    status: Literal["VALID", "ERROR"]


class ReferenceRecord(StageRecord):
    """The reference stage's record: the accepted reference, None when none was usable."""

    reference: ReferenceReply | None


class HypothesesRecord(StageRecord):
    """The hypothesizer's record: the accepted hypotheses, None when none was usable."""

    models: HypothesesReply | None
