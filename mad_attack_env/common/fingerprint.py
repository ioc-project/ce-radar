#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Deterministic run fingerprinting for resumable artifacts."""

from __future__ import annotations

import hashlib
import json
from typing import Any

__all__ = ["stable_identifier"]


def stable_identifier(payload: dict[str, Any], length: int = 20) -> str:
    """Return a deterministic short digest of a JSON-serializable payload."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:length]
