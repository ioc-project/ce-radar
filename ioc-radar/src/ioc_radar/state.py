#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Latest SCOPE check result held in memory."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

MAX_REASON_LENGTH = 200

ScopeStatus = Literal["reachable", "unreachable", "unknown"]


@dataclass(frozen=True)
class CheckResult:
    """Outcome of a single SCOPE status check."""

    checked_at: datetime
    success: bool
    duration_seconds: float
    reason: str | None = None

    def __post_init__(self) -> None:
        if self.reason is not None and len(self.reason) > MAX_REASON_LENGTH:
            object.__setattr__(self, "reason", self.reason[:MAX_REASON_LENGTH])


class HealthState:
    """Holds only the latest result, so memory use is constant."""

    def __init__(self) -> None:
        self.latest: CheckResult | None = None

    def update(self, result: CheckResult) -> None:
        self.latest = result

    @property
    def scope_status(self) -> ScopeStatus:
        if self.latest is None:
            return "unknown"
        return "reachable" if self.latest.success else "unreachable"
