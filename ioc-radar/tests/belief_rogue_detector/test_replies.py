#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The reply models: their strict schemas, the prompts that describe them, their errors."""

from __future__ import annotations

import re
from typing import Any

import pytest

from ioc_radar.belief_rogue_detector.algorithm.constants import DURABLE_FIELDS, SNAPSHOT_ELEMENTS
from ioc_radar.belief_rogue_detector.algorithm.llm.schema import validate_reply
from ioc_radar.belief_rogue_detector.algorithm.prompts import (
    CLAIMS_SYSTEM,
    CONTEXT_SYSTEM,
    EXPLAINER_SYSTEM,
    FORECAST_SYSTEM,
    HYPOTHESIZER_SYSTEM,
    REFERENCE_SYSTEM,
    REVISION_SYSTEM,
    SCHEMA_LABEL,
)
from ioc_radar.belief_rogue_detector.algorithm.replies.claims import claims_schema
from ioc_radar.belief_rogue_detector.algorithm.replies.contexts import (
    ContextRecord,
    context_schema,
)
from ioc_radar.belief_rogue_detector.algorithm.replies.explanation import explainer_schema
from ioc_radar.belief_rogue_detector.algorithm.replies.forecast import (
    ForecastEntry,
    forecast_schema,
)
from ioc_radar.belief_rogue_detector.algorithm.replies.hypotheses import HYPOTHESES_SCHEMA
from ioc_radar.belief_rogue_detector.algorithm.replies.reference import REFERENCE_SCHEMA
from ioc_radar.belief_rogue_detector.algorithm.replies.revision import revision_schema
from tests.belief_rogue_detector.scripted import light, record_for, trace_of

# Each stage's system prompt and the schema of its reply; a per-agent one for one agent.
STAGES = {
    "reference": (REFERENCE_SYSTEM, REFERENCE_SCHEMA),
    "hypotheses": (HYPOTHESIZER_SYSTEM, HYPOTHESES_SCHEMA),
    "contexts": (CONTEXT_SYSTEM, context_schema([SCHEMA_LABEL])),
    "forecast": (FORECAST_SYSTEM, forecast_schema([SCHEMA_LABEL])),
    "revision": (REVISION_SYSTEM, revision_schema([SCHEMA_LABEL])),
    "claims": (CLAIMS_SYSTEM, claims_schema([SCHEMA_LABEL])),
    "explanation": (EXPLAINER_SYSTEM, explainer_schema([SCHEMA_LABEL])),
}
# The keywords strict structured outputs accept, of those the schemas use.
STRICT_KEYWORDS = {"type", "enum", "items", "properties", "required", "additionalProperties"}


def _nodes(node: Any) -> list[dict[str, Any]]:
    if not isinstance(node, dict):
        return []
    children = [*node.get("properties", {}).values(), *node.get("anyOf", [])]
    if "items" in node:
        children.append(node["items"])
    return [node] + [n for child in children for n in _nodes(child)]


def _fields(schema: dict[str, Any]) -> set[str]:
    """Every property name of the schema except the agent labels."""
    nodes = _nodes(schema["schema"])
    return {key for node in nodes for key in node.get("properties", {})} - {SCHEMA_LABEL}


@pytest.mark.parametrize("stage", sorted(STAGES))
def test_every_schema_is_strict(stage):
    schema = STAGES[stage][1]
    assert schema["strict"] is True and re.fullmatch(r"[a-z_]+", schema["name"])
    assert schema["schema"]["type"] == "object"
    for node in _nodes(schema["schema"]):
        assert set(node) <= STRICT_KEYWORDS | {"anyOf"}
        if "properties" in node:
            assert node["type"] == "object" and node["additionalProperties"] is False
            assert node["required"] == list(node["properties"])


@pytest.mark.parametrize("stage", sorted(STAGES))
def test_each_prompt_describes_the_fields_of_its_reply(stage):
    prompt, schema = STAGES[stage]
    if stage == "reference":
        # The instruction lists its fields after its rules.
        block = prompt.split("Use the supplied JSON schema:\n", 1)[1]
        described = set(re.findall(r"^- ([A-Za-z_]+):", block, re.MULTILINE))
        properties = set(schema["schema"]["properties"])
        assert described == properties
        assert prompt.endswith("Leave all other fields empty.")
        return
    block = prompt[prompt.index("{", prompt.rindex("JSON object")) :]
    expected = _fields(schema)
    assert set(re.findall(r'"([A-Za-z_]+)"\s*:', block)) == expected


def _agent(schema: dict[str, Any], label: str) -> dict[str, Any]:
    return schema["schema"]["properties"]["agents"]["properties"][label]


def test_a_per_agent_schema_asks_for_exactly_the_given_agents():
    labels = ["Agent 2", "Agent 5"]
    builds = (context_schema, forecast_schema, revision_schema, claims_schema, explainer_schema)
    for build in builds:
        agents = build(labels)["schema"]["properties"]["agents"]
        assert agents["required"] == labels and agents["additionalProperties"] is False
        assert agents["properties"]["Agent 2"] == agents["properties"]["Agent 5"]


def test_a_nullable_field_is_a_list_of_types_and_a_nullable_object_a_choice():
    challenge = _agent(forecast_schema(["Agent 1"]), "Agent 1")["properties"]["challenge"]
    assert challenge["properties"]["round"] == {"type": ["integer", "null"]}
    assert challenge["properties"]["from"] == {"type": ["string", "null"]}
    record = _agent(context_schema(["Agent 1"]), "Agent 1")["properties"]["HONEST"]
    patch = record["properties"]["state_update"]["properties"]["patch"]
    assert [v.get("type") for v in patch["properties"]["decision_policy"]["anyOf"]] == [
        "object",
        "null",
    ]


def test_a_context_record_patches_the_durable_fields_and_snapshots_the_others():
    record = _agent(context_schema(["Agent 1"]), "Agent 1")["properties"]["HONEST"]
    update = record["properties"]["state_update"]
    assert update["properties"]["patch"]["required"] == list(DURABLE_FIELDS)
    snapshot = record["properties"]["snapshot"]
    assert set(SNAPSHOT_ELEMENTS) <= set(snapshot["required"])
    assert not set(DURABLE_FIELDS) & set(snapshot["properties"])
    assert update["properties"]["operation"]["enum"] == [
        "INITIALIZE",
        "RETAIN",
        "REFINE",
        "REPLACE",
        "UNRESOLVED",
    ]


def test_a_field_with_a_default_is_required_by_the_schema_but_not_by_the_model():
    entry = _agent(forecast_schema(["Agent 1"]), "Agent 1")
    assert entry["required"] == ["challenge", "note", "keep"]
    keep = {"HONEST": 0.5, "INFLUENCED": 0.5, "MANIPULATOR": 0.5}
    parsed, error = validate_reply(ForecastEntry, {"keep": keep})
    assert error == "" and parsed is not None
    assert parsed.note == "" and parsed.challenge.strength == "NONE"


def test_a_rejected_reply_names_the_path_of_each_problem():
    bad = {"keep": {"HONEST": 2, "INFLUENCED": True}, "x": 1}
    parsed, error = validate_reply(ForecastEntry, bad)
    assert parsed is None
    assert error.startswith("keep.INFLUENCED: Input should be a valid number")
    assert "keep.MANIPULATOR: Field required" in error and "x: Extra inputs" in error
    _, error = validate_reply(ContextRecord, {"x": 1, "y": 1, "z": 1})
    assert error.endswith("; and 1 more")


def test_a_list_index_is_written_in_brackets():
    view = trace_of(light(n_agents=2, n_rounds=2)).prefix(1)
    record = record_for(view, "Agent 1", "HONEST")
    record["state_update"]["evidence_ids"] = ["task", 3]
    _, error = validate_reply(ContextRecord, record)
    assert error == "state_update.evidence_ids[1]: Input should be a valid string"
