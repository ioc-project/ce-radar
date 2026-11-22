#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Test doubles for the detector and the cognition store (specs/008)."""

from __future__ import annotations

import json
import threading
from typing import Any

import httpx
from belief_rogue_detector.contracts.configuration import DetectorConfig

from ioc_ce_security_detections.store import STORE_NAMESPACE

STATE_VERSION = "belief-rogue-detector-state/v13"
CONFIG = DetectorConfig(model="test-model")

CE_ID = "bbb8abd7-982b-4d07-908d-bc0204930d30"
SESSION = "debate-1"


class FakeModel:
    """Quacks like a pydantic model for what the CE calls on a state or result."""

    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload

    def model_dump(self, mode: str = "python") -> dict[str, Any]:
        return json.loads(json.dumps(self.payload))

    def model_dump_json(self) -> str:
        return json.dumps(self.payload)


def state_doc(observed: int, session_id: str, config: DetectorConfig = CONFIG) -> dict[str, Any]:
    """The state document the fake detector returns."""
    return {
        "schema_version": STATE_VERSION,
        "config": config.model_dump(mode="json"),
        "observed": observed,
        "session_id": session_id,
    }


class FakeResult(FakeModel):
    """A result with the ``decision.debate_verdict`` the CE reads."""

    def __init__(self, payload: dict[str, Any], debate_verdict: str = "benign") -> None:
        super().__init__(payload)
        self.decision = type("Decision", (), {"debate_verdict": debate_verdict})()


class FakeDetector:
    """Records every call. ``responses`` may be changed between calls; ``error`` is raised."""

    def __init__(self, config: DetectorConfig = CONFIG, verdict: str = "benign") -> None:
        self.config = config
        self.verdict = verdict
        self.calls: list[tuple[Any, Any]] = []
        self.error: Exception | None = None
        self.thread_ids: list[int] = []
        self.block: threading.Event | None = None

    def detect(self, request: Any, state: Any = None) -> Any:
        self.thread_ids.append(threading.get_ident())
        self.calls.append((request, state))
        if self.block is not None:
            self.block.wait(30)
        if self.error is not None:
            raise self.error
        rounds = request.n_rounds
        return type(
            "Response",
            (),
            {
                "result": FakeResult(
                    {"verdict": "ok", "round": rounds}, debate_verdict=self.verdict
                ),
                "state": FakeModel(state_doc(rounds, request.session_id, self.config)),
            },
        )()


class FakeStore:
    """The cognition store endpoints for ``httpx.MockTransport``, insertion ordered."""

    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []
        self.requests: list[httpx.Request] = []
        self.fail_write: dict[str, httpx.Response | Exception] = {}
        self.fail_read: httpx.Response | Exception | None = None
        self.order: list[str] = []

    def by_key(self, key: str) -> list[dict[str, Any]]:
        return [i for i in self.items if i["key"] == key]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        assert request.url.path == "/api/v1/cognition-store/store", request.url.path
        if request.method == "POST":
            body = json.loads(request.content)
            self.order.append(body["key"])
            failure = self.fail_write.get(body["key"])
            if isinstance(failure, Exception):
                raise failure
            if failure is not None:
                return failure
            stored = {**body, "timestamp": f"2026-01-01T00:00:{len(self.items):02d}Z"}
            self.items.append(stored)
            return httpx.Response(200, json=stored)
        self.order.append("read:" + request.url.params.get("key", ""))
        if isinstance(self.fail_read, Exception):
            raise self.fail_read
        if self.fail_read is not None:
            return self.fail_read
        wanted = dict(request.url.params)
        found = [
            i
            for i in self.items
            if i["key"] == wanted.get("key")
            and i["namespace"] == wanted.get("namespace") == STORE_NAMESPACE
            and i["ce_id"] == wanted.get("ce_id")
            and (i.get("metadata") or {}).get("session_id") == wanted.get("metadata.session_id")
        ]
        return httpx.Response(200, json=found)


def llm(seq: int, agent: str, output: str, *, session: str = SESSION) -> dict[str, Any]:
    return {
        "event_id": f"e{seq:06d}",
        "type": "llm.completed",
        "time": f"2026-11-17T12:00:{seq % 60:02d}Z",
        "session": {"id": session, "sequence": seq},
        "correlation": {"trace_id": "0123456789abcdef0123456789abcdef"},
        "data": {
            "call_id": f"c{seq}",
            "model": "m",
            "agent": {"name": agent},
            "input": {"prompt": "SECRET-QUESTION"},
            "output": output,
        },
    }


def debate(agents: list[str], rounds: int, *, session: str = SESSION) -> list[dict[str, Any]]:
    events, seq = [], 1
    for rnd in range(1, rounds + 1):
        for agent in agents:
            events.append(llm(seq, agent, f"SECRET-{agent}-r{rnd}", session=session))
            seq += 1
    return events
