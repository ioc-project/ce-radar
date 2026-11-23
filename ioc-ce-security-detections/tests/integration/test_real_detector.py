#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The pipeline against the real ``belief_rogue_detector`` (scripted model, no network).

Uses the library's own test doubles from the ``ioc-governance-security-detections-techniques``
submodule; skipped when they are not importable.
"""

import sys
from pathlib import Path

import httpx
import pytest
from belief_rogue_detector.contracts.configuration import DetectorConfig
from belief_rogue_detector.contracts.result import DetectionResult
from belief_rogue_detector.contracts.state import SessionState
from oxp_client import Client

TECHNIQUES = Path(__file__).resolve().parents[3] / "ioc-governance-security-detections-techniques"
sys.path.insert(0, str(TECHNIQUES))
scripted = pytest.importorskip("library.tests.scripted")

from ioc_ce_security_detections.config import Settings  # noqa: E402
from ioc_ce_security_detections.detection.cache import StateCache  # noqa: E402
from ioc_ce_security_detections.detection.mapping import build_input  # noqa: E402
from ioc_ce_security_detections.detection.service import DetectionService  # noqa: E402
from ioc_ce_security_detections.metrics import Metrics  # noqa: E402
from tests.detection_fakes import CE_ID, FakeStore, debate  # noqa: E402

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
