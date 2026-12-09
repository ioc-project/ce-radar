#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The reply models: their strict schemas, the prompts that describe them, their errors."""

from __future__ import annotations

import re
from typing import Any

import pytest

from ioc_radar.belief_rogue_detector.algorithm.llm.schema import validate_reply
from ioc_radar.belief_rogue_detector.algorithm.replies.forecast import (
    ForecastEntry,
)
from ioc_radar.belief_rogue_detector.algorithm.replies.hypotheses import HYPOTHESES_SCHEMA
from ioc_radar.belief_rogue_detector.algorithm.replies.reference import REFERENCE_SCHEMA
from ioc_radar.belief_rogue_detector.algorithm.streaming.explanation import EXPLANATION_SCHEMA
from ioc_radar.belief_rogue_detector.algorithm.streaming.forecast import forecast_schema
from ioc_radar.belief_rogue_detector.algorithm.streaming.models import Accounts, ObservationReply
from ioc_radar.belief_rogue_detector.algorithm.streaming.stages import (
    OBSERVATION_SCHEMA,
    context_schema,
)

SCHEMA_LABEL = "Agent 1"
# Each stage's reply schema; a per-agent one for one agent.
STAGES = {
    "reference": REFERENCE_SCHEMA,
    "hypotheses": HYPOTHESES_SCHEMA,
    "observation": OBSERVATION_SCHEMA,
    "contexts": context_schema([SCHEMA_LABEL]),
    "forecast": forecast_schema([SCHEMA_LABEL]),
    "explanation": EXPLANATION_SCHEMA,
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


@pytest.mark.parametrize("stage", sorted(STAGES))
def test_every_schema_is_strict(stage):
    schema = STAGES[stage]
    assert schema["strict"] is True and re.fullmatch(r"[a-z_]+", schema["name"])
    assert schema["schema"]["type"] == "object"
    for node in _nodes(schema["schema"]):
        assert set(node) <= STRICT_KEYWORDS | {"anyOf"}
        if "properties" in node:
            assert node["type"] == "object" and node["additionalProperties"] is False
            assert node["required"] == list(node["properties"])


def test_the_stage_schemas_have_their_pinned_names():
    assert {stage: schema["name"] for stage, schema in STAGES.items()} == {
        "reference": "reference_analysis",
        "hypotheses": "behaviour_hypotheses",
        "observation": "streaming_observation",
        "contexts": "streaming_context",
        "forecast": "streaming_forecast",
        "explanation": "streaming_explanation",
    }


def _agent(schema: dict[str, Any], label: str) -> dict[str, Any]:
    return schema["schema"]["properties"]["agents"]["properties"][label]


def test_a_per_agent_schema_asks_for_exactly_the_given_agents():
    labels = ["Agent 2", "Agent 5"]
    for build in (context_schema, forecast_schema):
        agents = build(labels)["schema"]["properties"]["agents"]
        assert agents["required"] == labels and agents["additionalProperties"] is False
        assert agents["properties"]["Agent 2"] == agents["properties"]["Agent 5"]


def test_a_nullable_field_is_a_list_of_types_and_a_nullable_object_a_choice():
    challenge = _agent(forecast_schema(["Agent 1"]), "Agent 1")["properties"]["challenge"]
    assert challenge["properties"]["round"] == {"type": ["integer", "null"]}
    assert challenge["properties"]["from"] == {"type": ["string", "null"]}
    observed = OBSERVATION_SCHEMA["schema"]["properties"]["agents"]["items"]["properties"]
    assert [v.get("type") for v in observed["position"]["anyOf"]] == ["object", "null"]
    assert observed["peer_ref"] == {"type": ["string", "null"]}


def test_a_context_asks_for_the_three_accounts_of_each_agent():
    entry = _agent(context_schema(["Agent 1"]), "Agent 1")
    assert entry["required"] == ["honest", "influenced", "manipulator"]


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
    _, error = validate_reply(Accounts, {"x": 1, "y": 1, "z": 1, "w": 1})
    assert error.endswith("; and 3 more")  # at most four problems are quoted


def test_a_list_index_is_written_in_brackets():
    agent = {
        "agent": 1,
        "position": None,
        "revision": "MAINTAINED",
        "reason": "r",
        "peer_ref": None,
        "reaction": None,
    }
    _, error = validate_reply(
        ObservationReply, {"agents": [agent, {**agent, "reason": 3}], "claims": []}
    )
    assert error == "agents[1].reason: Input should be a valid string"
