#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The pipeline against the real ``ioc_radar.belief_rogue_detector`` (scripted model, no network).

Uses the detector's own test doubles (``tests/belief_rogue_detector/scripted.py``).
"""

import httpx
from oxp_client import Client

from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig
from ioc_radar.belief_rogue_detector.contracts.result import DetectionResult
from ioc_radar.belief_rogue_detector.contracts.state import SessionState
from ioc_radar.config import Settings
from ioc_radar.detection.cache import StateCache
from ioc_radar.detection.mapping import build_input
from ioc_radar.detection.service import DetectionService
from ioc_radar.metrics import Metrics
from tests.belief_rogue_detector import scripted
from tests.detection_fakes import CE_ID, FakeStore, debate

SESSION = "debate-1"


def service(store: FakeStore, detector) -> tuple[DetectionService, Client, StateCache]:
    client = Client(
        base_url="http://oxp.test:8000",
        raise_on_unexpected_status=False,
        httpx_args={"transport": httpx.MockTransport(store)},
    )
    settings = Settings(_env_file=None, oxp_api_base_url="http://oxp.test:8000")
    cache = StateCache(10_000_000)
    return DetectionService(detector, settings, Metrics(), cache, lambda: CE_ID), client, cache


async def test_two_rounds_then_a_restart_with_the_real_detector():
    events = debate(["a", "b", "c"], 3)
    full = build_input(SESSION, events, session_ended=True).model_dump(mode="json")
    model = scripted.asymmetric_model(full)
    detector = scripted.scripted_detector(DetectorConfig(model="m", judge=False), model)
    store = FakeStore()

    first, client, cache = service(store, detector)
    assert await first.run(client, SESSION, events[:6], ended=False) == "ok"  # rounds 1-2
    result = DetectionResult.model_validate(store.by_kind("output")[-1]["value"])
    state = SessionState.model_validate(store.by_kind("state")[-1]["value"])
    assert result.decision.round == 2 and state.observed == 2
    assert store.by_kind("input")[-1]["value"]["turns"][0]["agent"] == 0
    stored_input = store.by_kind("input")[-1]["value"]
    assert "options" not in stored_input and stored_input["schema_version"].endswith("/v5")
    assert state.schema_version == "belief-rogue-detector-state/v13"
    assert result.decision.debate_verdict in ("benign", "suspicious", "malicious")

    # A restart: empty cache, so the stored state document goes back into the real detector.
    second, client2, _ = service(store, detector)
    assert await second.run(client2, SESSION, events, ended=False) == "ok"  # rounds 1-3
    result = DetectionResult.model_validate(store.by_kind("output")[-1]["value"])
    assert result.decision.round == 3
    assert SessionState.model_validate(store.by_kind("state")[-1]["value"]).observed == 3
    assert cache.get(SESSION) is not None
