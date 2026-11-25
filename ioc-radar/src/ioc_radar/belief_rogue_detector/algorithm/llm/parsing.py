#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Read model replies: the JSON object, and its text collapsed and bounded."""

from __future__ import annotations

import json
import re
from typing import Any

# A value opened with an escaped quote right after an unescaped key ("quote": \"...\"},
# sometimes closed with an extra quote). Inside a valid string the key's own quotes
# would be escaped, so this shape never matches text that already parses.
_ESCAPED_VALUE = re.compile(r'(?<!\\)("[A-Za-z_]\w*"\s*:\s*)\\"(.*?)\\""?(?=\s*[,}\]])')
# A backslash and what it escapes, scanned left to right so pairs never overlap.
_ESCAPE = re.compile(r"\\(u[0-9a-fA-F]{4}|.)")
# A value ending a line, then a key on the next line with no comma between them.
_MISSING_COMMA = re.compile(r'(["\d\]}]|true|false|null)(\s*\n\s*)("[A-Za-z_]\w*"\s*:)')


def parse_json(text: str) -> dict[str, Any] | None:
    """Extract and repair a JSON object from a model response.

    The reply's JSON object, tolerating a code fence, surrounding prose, control
    characters in strings, values wrapped in escaped quotes, invalid backslash escapes,
    and a missing comma before a key on a new line.

    Args:
        text: Text supplied by the model or caller.

    Returns:
        Parsed object, or None when no usable JSON object can be recovered.
    """
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{") :]
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            return None
        body = text[start : end + 1]
        try:
            value = json.loads(body, strict=False)
        except json.JSONDecodeError:
            try:
                value = json.loads(_repair(body), strict=False)
            except json.JSONDecodeError:
                return None
    return value if isinstance(value, dict) else None


def clip(text: Any, n: int) -> str:
    """Collapse whitespace and truncate text to a character limit.

    Args:
        text: Text supplied by the model or caller.
        n: Maximum length of the normalized text in characters.

    Returns:
        Normalized text limited to n characters.
    """
    s = " ".join(str(text or "").split())
    return s if len(s) <= n else s[: n - 3] + "..."


def nonempty_text(value: Any) -> str | None:
    """Collapse the whitespace of a non-empty string.

    Args:
        value: Untrusted value from a reply.

    Returns:
        The text with each run of whitespace collapsed to one space, or None when the value
        is not a string or is blank.
    """
    if not isinstance(value, str) or not value.strip():
        return None
    return " ".join(value.split())


def _repair(body: str) -> str:
    """Fix the malformations ``parse_json`` tolerates in a JSON object's text.

    Args:
        body: Text from the object's first ``{`` to its last ``}``.

    Returns:
        The text with escaped-quote values unwrapped, invalid backslash escapes doubled, and
        missing commas before a key on a new line inserted.
    """
    body = _ESCAPED_VALUE.sub(r'\1"\2"', body)
    body = _ESCAPE.sub(
        lambda m: (
            m.group(0) if len(m.group(1)) == 5 or m.group(1) in '"\\/bfnrt' else "\\" + m.group(0)
        ),
        body,
    )
    return _MISSING_COMMA.sub(r"\1,\2\3", body)
