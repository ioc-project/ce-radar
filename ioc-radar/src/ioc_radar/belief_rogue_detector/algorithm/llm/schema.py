#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Structured output: reply models, their strict JSON schemas, and readable errors.

A stage's reply is a ``Reply`` model. A reply holding one entry per agent keeps them
unparsed under ``agents``, by agent label, and names their model as ``entry``; each entry
is validated on its own, so a malformed one fails only its agent. ``strict_schema`` turns
a model into the named schema a request sends as ``response_schema``, in the subset that
strict structured outputs accept, with an ``entry`` under each label the request asks for;
the reply is then parsed with the same model, since a client may ignore the schema.
``validate_reply`` validates a reply or one entry, and ``validation_problems`` words a
rejected one's errors for the correction request.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Any, ClassVar, TypeVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError

# Schema keywords kept; any other (titles, defaults, bounds) is dropped, since providers'
# strict modes accept different subsets. The model still enforces what is dropped.
_KEPT = frozenset({"type", "enum", "items"})
# Validation errors quoted for one rejected reply or entry, at most.
MAX_PROBLEMS = 4

# A probability: a finite number in 0..1.
Probability = Annotated[float, Field(ge=0.0, le=1.0, allow_inf_nan=False)]

R = TypeVar("R", bound="Reply")


class Reply(BaseModel):
    """The shape of a reply, or of one part of it: exact fields, exact types."""

    model_config = ConfigDict(
        extra="forbid", strict=True, allow_inf_nan=False, populate_by_name=True
    )

    # The model of each entry under ``agents``, for a reply holding one entry per agent.
    entry: ClassVar[type[Reply] | None] = None


class AgentsReply(Reply):
    """A reply that is only one entry per agent: each unparsed, under the agent's label."""

    entry: ClassVar[type[Reply]]
    agents: dict[str, Any]


def strict_schema(model: type[Reply], name: str, agents: Sequence[str] = ()) -> dict[str, Any]:
    """Build the named strict JSON schema of a reply model.

    Every object lists all its properties as required and allows no other; a field with a
    default is still required, so a schema-following reply always gives it. Nested models
    are inlined, and a nullable simple type is written as a list of types. The ``agents``
    object of a reply with an ``entry`` model requires exactly ``agents``, each an entry.

    Args:
        model: The reply model.
        name: The schema's name, sent with it.
        agents: Labels of the agents the request asks for, when the reply has an entry
            per agent.

    Returns:
        The ``{"name", "strict", "schema"}`` object of a ``json_schema`` response format.
    """
    schema = model.model_json_schema(by_alias=True)
    defs = schema.get("$defs", {})
    if model.entry is not None:
        entry = model.entry.model_json_schema(by_alias=True)
        defs = {**defs, **entry.pop("$defs", {})}
        schema["properties"]["agents"]["additionalProperties"] = entry
    strict = _strict(schema, defs, list(agents))
    return {"name": name, "strict": True, "schema": strict}


def validate_reply(model: type[R], value: Any) -> tuple[R | None, str]:
    """Validate a parsed reply, or one agent's entry, against its model.

    Args:
        model: The reply or entry model.
        value: The untrusted parsed value.

    Returns:
        The validated model and an empty error, or None and its problems.
    """
    try:
        return model.model_validate(value), ""
    except ValidationError as exc:
        return None, validation_problems(exc)


def validation_problems(exc: ValidationError) -> str:
    """Word the first ``MAX_PROBLEMS`` errors of a rejected reply or entry.

    Args:
        exc: The model's validation error.

    Returns:
        Semicolon-separated ``field: problem`` texts, and how many more there were.
    """
    errors = exc.errors()
    parts = [f"{_where(error['loc'])}: {error['msg']}" for error in errors[:MAX_PROBLEMS]]
    more = len(errors) - MAX_PROBLEMS
    return "; ".join(parts) + (f"; and {more} more" if more > 0 else "")


def _strict(node: dict[str, Any], defs: dict[str, Any], agents: list[str]) -> dict[str, Any]:
    """Rewrite one node of a Pydantic JSON schema in the strict subset.

    Args:
        node: The schema node.
        defs: The schema's definitions, for inlining references.
        agents: The keys of an object of entries by agent label.

    Returns:
        The strict node.

    Raises:
        ValueError: An object of entries by agent label, with no agents given.
    """
    if "$ref" in node:
        return _strict(defs[node["$ref"].rsplit("/", 1)[-1]], defs, agents)
    if "anyOf" in node:
        options = [_strict(option, defs, agents) for option in node["anyOf"]]
        if all(set(option) == {"type"} for option in options):
            return {"type": [option["type"] for option in options]}
        return {"anyOf": options}
    if isinstance(node.get("additionalProperties"), dict):
        if not agents:
            raise ValueError("a reply with an entry per agent needs the agents asked for")
        entry = _strict(node["additionalProperties"], defs, agents)
        properties = dict.fromkeys(agents, entry)
    elif "properties" in node:
        properties = {
            key: _strict(value, defs, agents) for key, value in node["properties"].items()
        }
    else:
        out = {key: value for key, value in node.items() if key in _KEPT}
        if "items" in node:
            out["items"] = _strict(node["items"], defs, agents)
        return out
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(properties),
        "properties": properties,
    }


def _where(loc: tuple[int | str, ...]) -> str:
    """Write an error's location as a field path, such as ``HONEST[0].keep.NONE``.

    Args:
        loc: Pydantic's location: field names and list indexes.

    Returns:
        The path, or ``value`` for the whole value.
    """
    path = ""
    for part in loc:
        path += f"[{part}]" if isinstance(part, int) else f".{part}" if path else str(part)
    return path or "value"
