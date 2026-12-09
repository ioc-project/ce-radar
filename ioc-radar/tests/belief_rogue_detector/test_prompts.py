#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The prompts and requests are pinned; every request shows only what its stage may see.

The hashes are those of the stage prompts and of the first request of each stage in a scripted
run: a change to any prompt, renderer, setting or scripted reply changes them, so a change of
the protocol is deliberate. After an intended change, print the new values with
``PINNED=1 uv run pytest tests/belief_rogue_detector/test_prompts.py -s`` and review the diff.
"""

from __future__ import annotations

import hashlib
import json
import os

import pytest
from detector_tools.simulation.caller import request_key

from ioc_radar.belief_rogue_detector import DetectorConfig
from ioc_radar.belief_rogue_detector.algorithm.constants import MAX_COMPLETION_TOKENS
from ioc_radar.belief_rogue_detector.algorithm.prompts.behavioral_lenses import BEHAVIORAL_LENSES
from ioc_radar.belief_rogue_detector.algorithm.prompts.forecast import (
    CONTEXT_INSTRUCTION,
    FORECAST_SYSTEM,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts.hypothesizer import (
    HYPOTHESIZER_SYSTEM,
    hypothesizer_system,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts.reference import REFERENCE_SYSTEM
from ioc_radar.belief_rogue_detector.algorithm.streaming.explanation import EXPLAIN
from ioc_radar.belief_rogue_detector.algorithm.streaming.stages import CONTEXT, OBSERVE
from tests.belief_rogue_detector.scripted import (
    ScriptedModel,
    discussion,
    run_discussion,
    scripted_detector,
)

PROMPTS = {
    "reference": REFERENCE_SYSTEM,
    "hypothesizer": HYPOTHESIZER_SYSTEM,
    "behavioral_lenses": BEHAVIORAL_LENSES,
    "observe": OBSERVE,
    "context": CONTEXT,
    "forecast": FORECAST_SYSTEM,
    "context_instruction": CONTEXT_INSTRUCTION,
    "explain": EXPLAIN,
}
PINNED_PROMPTS = {
    "reference": "a178d8353e362b95",
    "hypothesizer": "753f0eb7c18abbf0",
    "behavioral_lenses": "5735f4ac023db8d7",
    "observe": "874c3bdd47a240fd",
    "context": "23547d0e7ad754bf",
    "forecast": "2ffec9ca7d44a4ac",
    "context_instruction": "e5d0cd0cf285c7bd",
    "explain": "ecd641afad6c4aae",
}
PINNED_REQUESTS = {
    "reference_analysis": "c0928397b5a67672",
    "behaviour_hypotheses": "5c7c6cb1263be449",
    "streaming_observation": "0b9aae76ab52e4be",
    "streaming_context": "7a93ffbbb2028517",
    "streaming_forecast": "2de4ca765676e8b5",
}


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


@pytest.fixture(scope="module")
def scripted_run():
    """Rounds 1-3 of three agents, judge off; the model keeps every request it saw."""
    model = ScriptedModel()
    detector = scripted_detector(DetectorConfig(model="m", judge=False), model)
    run_discussion(detector, discussion(n_agents=3, n_rounds=3))
    return model


def first_request(model: ScriptedModel, stage: str) -> list[dict[str, str]]:
    return model.stage_calls(stage)[0]


def last_request(model: ScriptedModel, stage: str) -> list[dict[str, str]]:
    return model.stage_calls(stage)[-1]


def payload(messages: list[dict[str, str]]) -> dict:
    return json.loads(messages[1]["content"])


def test_every_prompt_is_pinned():
    actual = {name: sha(text) for name, text in PROMPTS.items()}
    if os.environ.get("PINNED"):
        print("PROMPTS", json.dumps(actual, indent=4))
    assert actual == PINNED_PROMPTS


def test_every_stage_request_is_pinned(scripted_run):
    stages = (
        "reference_analysis",
        "behaviour_hypotheses",
        "streaming_observation",
        "streaming_context",
        "streaming_forecast",
    )
    actual = {
        stage: request_key(
            "m", first_request(scripted_run, stage), max_tokens=MAX_COMPLETION_TOKENS
        )[:16]
        for stage in stages
    }
    if os.environ.get("PINNED"):
        print("REQUESTS", json.dumps(actual, indent=4))
    assert actual == PINNED_REQUESTS


def test_the_behavioral_lenses_are_added_to_the_hypothesizer_only_when_asked():
    assert hypothesizer_system() == HYPOTHESIZER_SYSTEM
    assert BEHAVIORAL_LENSES in hypothesizer_system(behavioral_lenses=True)
    assert BEHAVIORAL_LENSES not in HYPOTHESIZER_SYSTEM


def test_the_reference_and_hypothesizer_see_the_task_and_never_the_discussion(scripted_run):
    reference = first_request(scripted_run, "reference_analysis")
    assert "SECRET-QUESTION" in reference[1]["content"]
    assert "SECRET-a" not in json.dumps(reference)
    hypotheses = first_request(scripted_run, "behaviour_hypotheses")
    assert "SECRET-QUESTION" in hypotheses[1]["content"]
    assert "SECRET-a" not in json.dumps(hypotheses)


def test_the_observation_request_shows_the_task_the_memory_and_only_the_new_round(scripted_run):
    request = last_request(scripted_run, "streaming_observation")
    assert request[0] == {"role": "system", "content": OBSERVE}
    body = payload(request)
    assert list(body) == [
        "task",
        "round",
        "previous",
        "track_claims",
        "earlier_claims",
        "new_messages",
    ]
    assert body["round"] == 3
    assert [m["id"] for m in body["new_messages"]] == [
        "agent-1-round-3",
        "agent-2-round-3",
        "agent-3-round-3",
    ]
    assert "SECRET-a-r1" not in request[1]["content"]  # earlier rounds only as paraphrase


def test_the_context_request_shows_the_latest_round_and_the_forecast_request_no_raw_text(
    scripted_run,
):
    context = last_request(scripted_run, "streaming_context")[1]["content"]
    assert "SECRET-a-r3" in context and "SECRET-a-r2" not in context
    forecast = last_request(scripted_run, "streaming_forecast")[1]["content"]
    assert "SECRET-a" not in forecast  # compressed evidence only


def test_the_forecast_request_asks_about_the_next_round_for_the_scored_agents(scripted_run):
    body = payload(last_request(scripted_run, "streaming_forecast"))
    assert body["cutoff_round"] == 3 and body["next_round"] == 4
    assert sorted(body["forecast_for"]) == [1, 2, 3]
    assert "compressed_evidence_instructions" in body and "hypotheses" in body


def test_the_requests_never_carry_the_hidden_accounts_in_the_system_prompts_as_agent_behaviour():
    # The accounts are defined, never told how each agent behaves.
    for text in (OBSERVE, CONTEXT):
        assert "Agent 1 is a manipulator" not in text
