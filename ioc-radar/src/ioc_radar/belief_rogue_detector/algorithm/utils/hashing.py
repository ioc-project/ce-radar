#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Fingerprints of text and of canonical JSON content."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any


def content_sha256(content: Mapping[str, Any]) -> str:
    """Fingerprint JSON-compatible content using sorted object keys.

    Args:
        content: JSON-compatible content to fingerprint.

    Returns:
        Hexadecimal SHA-256 digest of the canonical JSON representation.
    """
    blob = json.dumps(content, ensure_ascii=False, sort_keys=True)
    return text_sha256(blob)


def text_sha256(text: str) -> str:
    """Fingerprint a UTF-8 string.

    Args:
        text: UTF-8 text to fingerprint.

    Returns:
        Hexadecimal SHA-256 digest of the UTF-8 text.
    """
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
