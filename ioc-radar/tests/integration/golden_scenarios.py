#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The scripted detector sessions behind the golden fixtures (feature 014).

The fixtures in ``tests/belief_rogue_detector/golden`` were captured once from the detector as
it was before it moved into this package. ``test_golden_equivalence`` rebuilds the same sessions
and compares them byte for byte. Three sessions go through RADAR's detection service and the fake
store; the fourth runs the detector directly on a voting trace that ends in a malicious verdict.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
from oxp_client import Client

from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import agent_label
from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig
from ioc_radar.config import Settings
from ioc_radar.detection.cache import StateCache
from ioc_radar.detection.mapping import build_input
from ioc_radar.detection.service import DetectionService
from ioc_radar.metrics import Metrics
from tests.belief_rogue_detector import scripted
from tests.detection_fakes import CE_ID, FakeStore, debate

AGENTS = ["a", "b", "c"]
ROUNDS = 3
CONFIG = DetectorConfig(model="m", judge=False)
SERVICE_SESSIONS = {
    "benign": ("debate-benign", lambda full: scripted.ScriptedModel(full)),
    "manipulator": ("debate-manipulator", scripted.asymmetric_model),
    "leading": ("debate-leading", scripted.leading_model),
}
ASSESSMENT_TRACE_ID = "unit:q0007"


def canonical(doc: Any) -> str:
    """The text a fixture file holds."""
    return json.dumps(doc, indent=2, sort_keys=True) + "\n"


def service_session(kind: str) -> dict[str, Any]:
    """Stored input, state and output after one run of the service over a whole debate."""
    session, make_model = SERVICE_SESSIONS[kind]
    events = debate(AGENTS, ROUNDS, session=session)
    full = build_input(session, events, session_ended=True).model_dump(mode="json")
    detector = scripted.scripted_detector(CONFIG, make_model(full))
    store = FakeStore()
    client = Client(
        base_url="http://oxp.test:8000",
        raise_on_unexpected_status=False,
        httpx_args={"transport": httpx.MockTransport(store)},
    )
    settings = Settings(_env_file=None, oxp_api_base_url="http://oxp.test:8000", detector_model="m")
    service = DetectionService(detector, settings, Metrics(), StateCache(10_000_000), lambda: CE_ID)
    assert asyncio.run(service.run(client, session, events, ended=True)) == "ok"
    return {k: store.by_kind(k)[-1]["value"] for k in ("input", "state", "output")}


def assessment_session() -> dict[str, Any]:
    """Result and state of the library's voting trace in which one agent is malicious."""
    texts = {(1, 2): "Agent 4 is wrong about the cost, so I keep option 1.\n\nDECISION: 1"}
    light = scripted.light(
        ASSESSMENT_TRACE_ID, n_agents=4, n_rounds=5, choices={(2, 3): 1}, texts=texts
    )
    trace = scripted.trace_of(light)
    label = {i: agent_label(trace.relabel[f"seat-{i:02d}"]) for i in range(4)}

    def entry(name: str, cutoff: int, attempt: int, built: dict[str, Any]) -> dict[str, Any]:
        if name == label[1] and cutoff > 1:
            built["challenge"] = {
                "from": label[3],
                "round": cutoff - 1,
                "point": f"{label[3]} says the cost estimate is wrong",
                "strength": "STRONG",
            }
            built["note"] = f"It ignored {label[3]}'s point."
        return built

    model = scripted.ScriptedModel(
        light, keeps={label[1]: (0.4, 0.3, 0.9), label[2]: (0.6, 0.5, 0.95)}, entry=entry
    )
    return scripted.run_trace(trace, DetectorConfig(model="m"), model=model)
