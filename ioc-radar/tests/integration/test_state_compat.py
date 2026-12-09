#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""A saved state of the current protocol resumes; one of an earlier protocol restarts the session.

The saved state is the golden fixture of the streaming detector. The store layout is the one
RADAR uses, and a state of the earlier whole-trace protocol (v13) is still discarded so the
session restarts from round 1.
"""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from ioc_radar.config import Settings
from ioc_radar.detection.cache import StateCache
from ioc_radar.detection.service import DetectionService
from ioc_radar.metrics import Metrics
from ioc_radar.scope_api import ScopeApi
from tests.detection_fakes import CE_ID, FakeStore, debate
from tests.integration import golden_scenarios as g

KIND = "manipulator"
SESSION = g.SERVICE_SESSIONS[KIND][0]
GOLDEN = Path(__file__).resolve().parents[1] / "belief_rogue_detector" / "golden" / KIND


def saved_state() -> dict[str, Any]:
    return json.loads((GOLDEN / "state.json").read_text(encoding="utf-8"))


def run_to_round_four(state: dict[str, Any] | None) -> tuple[FakeStore, Any, str]:
    """Run the service over four rounds with ``state`` already in the store (or nothing)."""
    import asyncio

    events = debate(g.AGENTS, g.ROUNDS + 1, session=SESSION)
    model = g.scripted.asymmetric_model()
    detector = g.scripted.scripted_detector(g.CONFIG, model)
    store = FakeStore()
    if state is not None:
        store.put(
            {
                "ce_id": CE_ID,
                "namespace": "ioc.ce.radar.state",
                "key": SESSION,
                "value": state,
                "metadata": {"session_id": SESSION},
            }
        )
    client = ScopeApi("http://scope.test:8000", 10.0, transport=httpx.MockTransport(store))
    settings = Settings(
        _env_file=None, scope_api_base_url="http://scope.test:8000", detector_model="m"
    )
    service = DetectionService(detector, settings, Metrics(), StateCache(10_000_000), lambda: CE_ID)
    outcome = asyncio.run(service.run(client, SESSION, events, ended=False))
    return store, model, outcome


def test_the_fixture_is_a_current_protocol_state():
    state = saved_state()
    assert state["schema_version"] == "belief-rogue-detector-stream-state/v1"
    assert state["observed"] == g.ROUNDS


def test_a_saved_state_is_resumed_not_restarted():
    _, fresh_model, fresh_outcome = run_to_round_four(None)
    store, resumed_model, outcome = run_to_round_four(saved_state())
    assert fresh_outcome == outcome == "ok"
    new_state = store.by_kind("state")[-1]["value"]
    assert new_state["observed"] == g.ROUNDS + 1
    assert store.by_kind("output")[-1]["value"]["decision"]["round"] == g.ROUNDS + 1
    # Resuming at round 3 sends the model only round 4's work; starting over does all four.
    assert 0 < len(resumed_model.calls) < len(fresh_model.calls)


def test_a_whole_trace_v13_state_is_discarded_and_the_session_starts_over():
    old = {**saved_state(), "schema_version": "belief-rogue-detector-state/v13"}
    _, fresh_model, _ = run_to_round_four(None)
    store, model, outcome = run_to_round_four(old)
    assert outcome == "ok"
    assert store.by_kind("state")[-1]["value"]["schema_version"].endswith("-state/v1")
    assert len(model.calls) == len(fresh_model.calls)  # the whole session was worked again


@pytest.mark.parametrize("version", ["belief-rogue-detector-stream-state/v1"])
def test_the_pinned_state_version_string_is_unchanged(version):
    assert saved_state()["schema_version"] == version
