#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The session state: what the caller stores between calls and sends back.

Every call returns a ``DetectionResponse``: the ``DetectionResult`` to act on and the
``SessionState`` to store, ``belief-rogue-detector-state/v13``. The caller indexes the state
by ``session_id`` if it likes, and sends it back unchanged with the next round.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig
from ioc_radar.belief_rogue_detector.contracts.result import DetectionResult


class SessionState(BaseModel):
    """Everything needed to continue one session: the document the caller keeps.

    Store it, for example as a JSON column, and send it back unchanged with the next
    request. ``session_id`` and ``observed`` (the rounds it covers) are the fields worth
    indexing. The detector refuses a state whose ``config`` or ``fingerprint`` (protocol,
    prompts and request settings) differs from its own, and a request that changes the
    rounds ``prefix_sha256`` covers. ``pipeline`` is the detector's memory of the
    discussion; it is opaque to the caller, and the detector validates it on every call.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    schema_version: Literal["belief-rogue-detector-state/v13"] = "belief-rogue-detector-state/v13"
    session_id: str
    observed: Annotated[int, Field(ge=1)]
    config: DetectorConfig
    fingerprint: str
    prefix_sha256: str
    pipeline: dict[str, Any]


class DetectionResponse(BaseModel):
    """One call's answer: the result to act on and the state to send with the next call."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    result: DetectionResult
    state: SessionState
