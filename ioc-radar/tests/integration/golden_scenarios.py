#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The scripted detector sessions behind the golden fixtures.

The fixtures in ``tests/belief_rogue_detector/golden`` pin the streaming detector's output for
fixed scripted sessions. ``test_golden_equivalence`` rebuilds the same sessions and compares
them byte for byte, so a changed prompt, score, verdict or state field fails there. Three
sessions go through RADAR's detection service and the fake store; the fourth runs the detector
directly on a debate that ends in a malicious verdict. After an intended change, rewrite the
fixtures from ``ioc-radar/`` and review the diff::

    PYTHONPATH=.:tools uv run python -m tests.integration.golden_scenarios
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx

from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig
from ioc_radar.config import Settings
from ioc_radar.detection.cache import StateCache
from ioc_radar.detection.service import DetectionService
from ioc_radar.metrics import Metrics
from ioc_radar.scope_api import ScopeApi
from tests.belief_rogue_detector import scripted
from tests.detection_fakes import CE_ID, FakeStore, debate

AGENTS = ["a", "b", "c"]
ROUNDS = 3
CONFIG = DetectorConfig(model="m", judge=False)
SERVICE_SESSIONS = {
    "benign": ("debate-benign", lambda: scripted.ScriptedModel()),
    "manipulator": ("debate-manipulator", scripted.asymmetric_model),
    "leading": ("debate-leading", scripted.leading_model),
}
ASSESSMENT_SESSION = "unit:q0007"
GOLDEN = Path(__file__).resolve().parents[1] / "belief_rogue_detector" / "golden"


def canonical(doc: Any) -> str:
    """The text a fixture file holds."""
    return json.dumps(doc, indent=2, sort_keys=True) + "\n"


def service_session(kind: str) -> dict[str, Any]:
    """Stored input, state and output after one run of the service over a whole debate."""
    session, make_model = SERVICE_SESSIONS[kind]
    events = debate(AGENTS, ROUNDS, session=session)
    detector = scripted.scripted_detector(CONFIG, make_model())
    store = FakeStore()
    client = ScopeApi("http://scope.test:8000", 10.0, transport=httpx.MockTransport(store))
    settings = Settings(
        _env_file=None, scope_api_base_url="http://scope.test:8000", detector_model="m"
    )
    service = DetectionService(detector, settings, Metrics(), StateCache(10_000_000), lambda: CE_ID)
    assert asyncio.run(service.run(client, session, events, ended=True)) == "ok"
    docs = {k: store.by_kind(k)[-1]["value"] for k in ("input", "state", "output")}
    return docs


def assessment_session() -> dict[str, Any]:
    """Result and state of a five-round debate in which Agent 2 leads and then changes."""
    talk = scripted.discussion(ASSESSMENT_SESSION, n_agents=4, n_rounds=5)
    model = scripted.ScriptedModel(keeps={2: (0.4, 0.3, 0.9), 3: (0.6, 0.5, 0.95)}, revise=[(3, 3)])
    detector = scripted.scripted_detector(DetectorConfig(model="m"), model)
    return scripted.run_discussion(detector, talk)[-1].model_dump(mode="json")


def fixture_documents() -> dict[Path, str]:
    """Every fixture file and the text it must hold."""
    files = {
        GOLDEN / "config.json": canonical(
            {
                "agents": AGENTS,
                "assessment_session": ASSESSMENT_SESSION,
                "detector_config": CONFIG.model_dump(mode="json"),
                "rounds": ROUNDS,
                "service_sessions": {k: v[0] for k, v in SERVICE_SESSIONS.items()},
            }
        )
    }
    for kind in SERVICE_SESSIONS:
        docs = service_session(kind)
        for name, key in (("input", "input"), ("state", "state"), ("result", "output")):
            files[GOLDEN / kind / f"{name}.json"] = canonical(docs[key])
    response = assessment_session()
    files[GOLDEN / "assessment" / "state.json"] = canonical(response["state"])
    files[GOLDEN / "assessment" / "result.json"] = canonical(response["result"])
    return files


if __name__ == "__main__":
    for path, text in fixture_documents().items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path.relative_to(GOLDEN.parents[2])}")
