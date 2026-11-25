#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Validation of callback bodies against the event exporter's JSON Schema.

Issues are built from schema keywords and JSON pointers only. ``jsonschema``'s own
messages embed the offending value, which may be sensitive free-form content, so
they are never used.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import SchemaError, ValidationError

SETTING = "IOCCE_EVENT_SCHEMA_PATH"
MAX_ISSUES = 10


class SchemaLoadError(Exception):
    """The event schema could not be loaded. The message never includes schema content."""


@dataclass(frozen=True)
class ValidationIssue:
    path: str
    keyword: str
    detail: str


def _pointer(parts: Any) -> str:
    return "".join("/" + str(p).replace("~", "~0").replace("/", "~1") for p in parts)


def _detail(error: ValidationError) -> str:
    keyword = str(error.validator)
    expected = error.validator_value
    if keyword == "required" and isinstance(error.instance, dict) and isinstance(expected, list):
        missing = [name for name in expected if name not in error.instance]
        return "missing required property " + ", ".join(repr(name) for name in missing)
    if keyword == "type":
        return f"must be of type {expected}"
    if keyword == "additionalProperties":
        return "unexpected additional property"
    if keyword == "enum":
        return "value is not one of the allowed values"
    if keyword == "const":
        return "value does not match the required constant"
    if keyword == "pattern":
        return "does not match the required pattern"
    if keyword == "format":
        return f"must be a valid {expected}"
    if keyword in ("minLength", "minimum", "minItems"):
        return f"must be at least {expected}"
    if keyword in ("maxLength", "maximum", "maxItems"):
        return f"must be at most {expected}"
    if keyword in ("oneOf", "anyOf"):
        return "does not match any allowed shape"
    return f"does not satisfy '{keyword}'"


def _flatten(error: ValidationError) -> list[ValidationError]:
    """Replace a oneOf/anyOf failure with the errors of the branch that fits best."""
    if error.validator not in ("oneOf", "anyOf") or not error.context:
        return [error]
    branches: dict[int, list[ValidationError]] = {}
    for sub in error.context:
        branches.setdefault(int(sub.relative_schema_path[0]), []).append(sub)
    # The branch whose "type" check passed is the one the sender meant.
    for subs in branches.values():
        if not any(list(s.absolute_path) == ["type"] for s in subs):
            return [e for sub in subs for e in _flatten(sub)]
    # No branch recognizes the type: report that alone, not every branch's complaint.
    return [next(s for s in error.context if list(s.absolute_path) == ["type"])]


class EventValidator:
    def __init__(self, validator: Draft202012Validator) -> None:
        self._validator = validator

    @classmethod
    def load(cls, path: str | Path) -> EventValidator:
        try:
            schema = json.loads(Path(path).read_text(encoding="utf-8"))
        except OSError:
            raise SchemaLoadError(f"{SETTING}: the schema file cannot be read") from None
        except ValueError:
            raise SchemaLoadError(f"{SETTING}: the schema file is not valid JSON") from None
        try:
            Draft202012Validator.check_schema(schema)
        except SchemaError:
            raise SchemaLoadError(f"{SETTING}: the file is not a valid JSON Schema") from None
        return cls(Draft202012Validator(schema, format_checker=FormatChecker()))

    def validate(self, event: Any) -> list[ValidationIssue]:
        """Return the issues found; an empty list means the event conforms."""
        issues: list[ValidationIssue] = []
        seen: set[ValidationIssue] = set()
        for top in self._validator.iter_errors(event):
            for error in _flatten(top):
                issue = ValidationIssue(
                    _pointer(error.absolute_path), str(error.validator), _detail(error)
                )
                if issue not in seen:
                    seen.add(issue)
                    issues.append(issue)
        return issues[:MAX_ISSUES]
