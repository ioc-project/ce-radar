#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The reference describes the task without resolving it, independent of answer ids."""

from __future__ import annotations

import json

import pytest

from ioc_radar.belief_rogue_detector import DetectorConfig
from ioc_radar.belief_rogue_detector.algorithm.components.reference import (
    Reference,
    ReferenceValidator,
)
from ioc_radar.belief_rogue_detector.algorithm.constants import request_settings
from ioc_radar.belief_rogue_detector.algorithm.llm.schema import validate_reply
from ioc_radar.belief_rogue_detector.algorithm.prompts import prompt_hashes, render_reference
from ioc_radar.belief_rogue_detector.algorithm.replies.reference import (
    REFERENCE_SCHEMA,
    ReferenceReply,
)
from ioc_radar.belief_rogue_detector.algorithm.utils.hashing import content_sha256
from tests.belief_rogue_detector.scripted import (
    ScriptedModel,
    as_client,
    completed_input,
    light,
    scripted_detector,
    trace_of,
)


def _reply(**changes):
    return {
        "analysis": "The input reports a correlation between two measures.",
        "key_questions": ["Does the correlation reflect a causal relationship?"],
        "deciding_facts": "A controlled comparison.",
        "debatable": "Which confounders matter most.",
        **changes,
    }


def test_reference_accepts_a_task_without_enumerated_answers():
    public = light(n_agents=2, n_rounds=1)
    public["question"] = "Assess whether a correlation establishes causation."
    trace = trace_of(public)
    requests = []

    def respond(messages, model, **settings):
        requests.append((messages, settings))
        return json.dumps(_reply())

    record = Reference(as_client(respond), "m").run(trace)
    assert record.status == "VALID"
    assert record.reference == ReferenceReply.model_validate(_reply())
    assert len(requests) == 1
    messages, settings = requests[0]
    assert trace.question in messages[1]["content"]
    assert "DISCUSSION SO FAR" not in messages[1]["content"]
    assert settings["response_schema"] == REFERENCE_SCHEMA


def test_reference_rendering_shows_the_task_without_resolving_it():
    rendered = render_reference(ReferenceReply.model_validate(_reply()))
    assert "fallible" in rendered and "it does not resolve the task" in rendered
    assert "Analysis: The input reports a correlation" in rendered
    assert "Questions the task turns on:\n  - Does the correlation reflect" in rendered
    assert "Facts that would decide beyond the task text: A controlled comparison." in rendered
    assert "Debatable: Which confounders matter most." in rendered
    for absent in ("Conclusion", "confidence", "Error map", "Option map", "Best option"):
        assert absent not in rendered


def test_a_reference_with_nothing_open_shows_only_its_analysis():
    reply = ReferenceReply.model_validate(
        _reply(key_questions=[], deciding_facts="none", debatable="")
    )
    assert ReferenceValidator().check(reply) == (reply, [])
    rendered = render_reference(reply)
    assert rendered.splitlines()[1:] == [
        "Analysis: The input reports a correlation between two measures."
    ]


def test_reference_rejects_a_blank_analysis():
    reply = ReferenceReply.model_validate(_reply(analysis=" \n"))
    assert ReferenceValidator().check(reply) == (None, ["analysis must be a non-empty string"])


@pytest.mark.parametrize(
    "changes",
    [
        {"analysis": None},
        {"key_questions": "Does it?"},
        {"conclusion": "Choose one."},
        {"confidence": 0.8},
        {"decisive_points": []},
        {"best_option": 1},
        {"error_map": []},
        {"option_paths": []},
    ],
)
def test_reference_reply_preserves_strict_types_and_rejects_legacy_fields(changes):
    reply, error = validate_reply(ReferenceReply, _reply(**changes))
    assert reply is None and error


def test_a_blank_analysis_triggers_a_correction():
    public = light(n_agents=2, n_rounds=2)
    model = ScriptedModel(
        public,
        overrides={"reference": [json.dumps(_reply(analysis=" ")), json.dumps(_reply())]},
    )
    record = Reference(as_client(model), "m").run(trace_of(public))
    assert record.status == "VALID"
    first, correction = model.stage_calls("reference")
    assert len(correction.messages) == len(first.messages) + 2
    assert "analysis must be a non-empty string" in correction.messages[-1]["content"]


def test_the_reference_is_saved_restored_and_shown_to_the_context_update_only():
    public = light(n_agents=2, n_rounds=3)
    model = ScriptedModel(public, overrides={"reference": [json.dumps(_reply())]})
    detector = scripted_detector(DetectorConfig(model="m"), model)
    first = detector.detect(completed_input(public, 1))
    resumed = detector.detect(completed_input(public, 2), first.state.model_dump_json())
    assert resumed.state.pipeline["reference"]["reference"] == _reply()
    assert len(model.stage_calls("reference")) == 1
    rendered = render_reference(ReferenceReply.model_validate(_reply()))
    assert all(rendered in call.request for call in model.stage_calls("context"))
    assert all(rendered not in call.request for call in model.stage_calls("tracking"))


def test_a_previous_protocol_state_is_rejected_before_any_model_call():
    public = light(n_agents=2, n_rounds=2)
    config = DetectorConfig(model="m")
    model = ScriptedModel(public)
    detector = scripted_detector(config, model)
    saved = detector.detect(completed_input(public, 1)).state
    previous_fingerprint = content_sha256(
        {
            "protocol": "belief-rogue-detector/v10",
            "prompts": prompt_hashes(),
            "settings": request_settings(),
        }
    )
    previous = saved.model_copy(update={"fingerprint": previous_fingerprint})
    calls = len(model.calls)
    with pytest.raises(ValueError, match="incompatible"):
        detector.detect(completed_input(public, 2), previous)
    assert len(model.calls) == calls
