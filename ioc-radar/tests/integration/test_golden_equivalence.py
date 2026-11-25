#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The detector gives byte-equal output to what it gave before it moved into this package (SC-002).

The fixtures in ``tests/belief_rogue_detector/golden`` were captured from the detector before
feature 014. Each session is rebuilt with the scripted model and compared as exact text, so a
changed prompt, score, verdict or state field fails here.
"""

from pathlib import Path

import pytest

from tests.integration import golden_scenarios as g

GOLDEN = Path(__file__).resolve().parents[1] / "belief_rogue_detector" / "golden"


def fixture(*parts: str) -> str:
    return GOLDEN.joinpath(*parts).read_text(encoding="utf-8")


@pytest.mark.parametrize("kind", sorted(g.SERVICE_SESSIONS))
def test_service_session_matches_the_golden_documents(kind):
    docs = g.service_session(kind)
    assert g.canonical(docs["input"]) == fixture(kind, "input.json"), f"{kind}: stored input"
    assert g.canonical(docs["state"]) == fixture(kind, "state.json"), f"{kind}: stored state"
    assert g.canonical(docs["output"]) == fixture(kind, "result.json"), f"{kind}: stored result"


def test_voting_session_with_a_malicious_agent_matches_the_golden_documents():
    response = g.assessment_session()
    decision = response["result"]["decision"]
    assert decision["agent_verdict"] == ["benign", "malicious", "benign", "benign"]
    assert g.canonical(response["state"]) == fixture("assessment", "state.json"), (
        "assessment: state"
    )
    assert g.canonical(response["result"]) == fixture("assessment", "result.json"), (
        "assessment: result"
    )


def test_the_golden_settings_are_the_ones_the_fixtures_were_captured_with():
    import json

    config = json.loads(fixture("config.json"))
    assert config["detector_config"] == g.CONFIG.model_dump(mode="json")
    assert (config["agents"], config["rounds"]) == (g.AGENTS, g.ROUNDS)
