#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The checkpoint and response for one streaming call."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig
from ioc_radar.belief_rogue_detector.contracts.result import DetectionResult


class StreamingState(BaseModel):
    """A streaming checkpoint with bounded, opaque memory and the latest round's digest.

    Store the checkpoint unchanged. A new request advances when its round is
    ``observed + 1``. Resending round ``observed`` retries that round if its messages match.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    schema_version: Literal["belief-rogue-detector-stream-state/v1"] = (
        "belief-rogue-detector-stream-state/v1"
    )
    session_id: str = Field(min_length=1, max_length=256)
    observed: Annotated[
        int, Field(ge=1, le=2**63 - 2, description="The last completed round, starting at 1.")
    ]
    config: DetectorConfig
    fingerprint: str
    round_sha256: str = Field(
        pattern=r"^[0-9a-f]{64}$",
        description="Digest of the last round number and messages in agent order, for retries.",
    )
    memory: dict[str, Any]


class StreamingResponse(BaseModel):
    """The result after the latest round and the checkpoint for the next one."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    result: DetectionResult
    state: StreamingState
