#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The pipeline against the real ``ioc_radar.belief_rogue_detector`` (scripted model, no network).

Uses the detector's own test doubles (``tests/belief_rogue_detector/scripted.py``).
"""

import httpx

from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig
from ioc_radar.belief_rogue_detector.contracts.result import DetectionResult
from ioc_radar.belief_rogue_detector.contracts.state import StreamingState
from ioc_radar.config import Settings
from ioc_radar.detection.cache import StateCache
from ioc_radar.detection.service import DetectionService
from ioc_radar.metrics import Metrics
from ioc_radar.scope_api import ScopeApi
from tests.belief_rogue_detector import scripted
from tests.detection_fakes import CE_ID, FakeStore, debate

SESSION = "debate-1"


def service(store: FakeStore, detector) -> tuple[DetectionService, ScopeApi, StateCache]:
    client = ScopeApi("http://scope.test:8000", 10.0, transport=httpx.MockTransport(store))
    settings = Settings(_env_file=None, scope_api_base_url="http://scope.test:8000")
    cache = StateCache(10_000_000)
    return DetectionService(detector, settings, Metrics(), cache, lambda: CE_ID), client, cache


async def test_two_rounds_then_a_restart_with_the_real_detector():
    events = debate(["a", "b", "c"], 3)
    model = scripted.asymmetric_model()
    detector = scripted.scripted_detector(DetectorConfig(model="m", judge=False), model)
    store = FakeStore()

    first, client, cache = service(store, detector)
    assert await first.run(client, SESSION, events[:6], ended=False) == "ok"  # rounds 1-2
    result = DetectionResult.model_validate(store.by_kind("output")[-1]["value"])
    state = StreamingState.model_validate(store.by_kind("state")[-1]["value"])
    assert result.decision.round == 2 and state.observed == 2
    stored_input = store.by_kind("input")[-1]["value"]
    assert stored_input["round"] == 2 and stored_input["turns"][0]["agent"] == 0
    assert stored_input["schema_version"].endswith("/v1") and "question" in stored_input
    assert state.schema_version == "belief-rogue-detector-stream-state/v1"
    assert result.decision.debate_verdict in ("benign", "suspicious", "malicious")
    calls_after_first = len(model.calls)

    # A restart: empty cache, so the stored state goes back into the real detector, which
    # takes up at round 2 (resent, no model calls) and adds round 3.
    second, client2, _ = service(store, detector)
    assert await second.run(client2, SESSION, events, ended=False) == "ok"  # rounds 2-3
    result = DetectionResult.model_validate(store.by_kind("output")[-1]["value"])
    assert result.decision.round == 3
    assert StreamingState.model_validate(store.by_kind("state")[-1]["value"]).observed == 3
    assert cache.get(SESSION) is not None
    # One observation, context and forecast request for round 3; none again for round 2.
    assert [c[0] for c in model.calls[calls_after_first:]] == [
        "streaming_observation",
        "streaming_context",
        "streaming_forecast",
    ]
