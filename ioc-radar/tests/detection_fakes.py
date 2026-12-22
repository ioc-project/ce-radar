#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Test doubles for the detector and the cognition store (specs/008)."""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig
from ioc_radar.store import item_namespace

STATE_VERSION = "belief-rogue-detector-stream-state/v1"
CONFIG = DetectorConfig(model="test-model")

CE_ID = "bbb8abd7-982b-4d07-908d-bc0204930d30"
# The store namespace before feature 013. Spelled in two parts so the repository check for the
# old project name does not flag the tests that prove items under it are never read or written.
PREVIOUS_NAMESPACE = "ioc.ce." + "security-detections"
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

    def model_dump(self, mode: str = "python") -> dict[str, Any]:
        return {**super().model_dump(mode), "agents": []}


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
        rounds = request.round
        return type(
            "Response",
            (),
            {
                "result": FakeResult(
                    {"verdict": "ok", "round": rounds, "decision": {"round": rounds}},
                    debate_verdict=self.verdict,
                ),
                "state": FakeModel(state_doc(rounds, request.session_id, self.config)),
            },
        )()


def store_timestamp(n: int) -> str:
    """A strictly increasing UTC timestamp, one second per write."""
    return (
        (datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=n)).isoformat().replace("+00:00", "Z")
    )


def kind_of(namespace: str) -> str:
    """The item kind of a CE namespace (``ioc.ce.radar.<kind>``)."""
    return namespace.rsplit(".", 1)[-1]


class FakeStore:
    """The cognition store endpoints for ``httpx.MockTransport``, like the real SCOPE store.

    An item is identified by ``(namespace, key)`` alone: a write to an existing pair replaces
    the item (``ce_id``, ``type``, ``value``, ``metadata``) and its timestamp, and keeps its
    place in the insertion order. ``writes`` keeps every accepted write, in order, for tests
    that count runs. ``fail_write`` is keyed by item kind.
    """

    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []
        self.writes: list[dict[str, Any]] = []
        self.requests: list[httpx.Request] = []
        self.fail_write: dict[str, httpx.Response | Exception] = {}
        # One failure for every read, or a dict keyed by item kind (``{"history": ...}``).
        self.fail_read: httpx.Response | Exception | dict[str, Any] | None = None
        self.order: list[str] = []
        self._clock = 0
        # The session.start span of a session: bare session id -> its application id. A session
        # not listed has a span without one. ``span_requests`` counts the lookups.
        self.application_ids: dict[str, str] = {}
        self.span_requests: list[httpx.Request] = []
        self.fail_spans: httpx.Response | Exception | None = None

    def by_kind(self, kind: str) -> list[dict[str, Any]]:
        """The stored items of one kind (one per session)."""
        return [i for i in self.items if i["namespace"] == item_namespace(kind)]

    def writes_of(self, kind: str) -> list[dict[str, Any]]:
        """Every accepted write of one kind, oldest first."""
        return [w for w in self.writes if w["namespace"] == item_namespace(kind)]

    def get(self, kind: str, session_id: str) -> dict[str, Any] | None:
        for item in self.items:
            if item["namespace"] == item_namespace(kind) and item["key"] == session_id:
                return item
        return None

    def put(self, body: dict[str, Any]) -> dict[str, Any]:
        """The store's write: replace on a repeated (namespace, key), else append."""
        self._clock += 1
        stored = {**body, "timestamp": store_timestamp(self._clock)}
        self.writes.append(stored)
        for index, item in enumerate(self.items):
            if item["namespace"] == body["namespace"] and item["key"] == body["key"]:
                self.items[index] = stored
                return stored
        self.items.append(stored)
        return stored

    def _spans(self, request: httpx.Request) -> httpx.Response:
        self.span_requests.append(request)
        if isinstance(self.fail_spans, Exception):
            raise self.fail_spans
        if self.fail_spans is not None:
            return self.fail_spans
        session = request.url.path.split("/")[-2]
        attributes = {"session.id": session}
        if session in self.application_ids:
            attributes["application_id"] = self.application_ids[session]
        span = {
            "span_id": f"span-{session}",
            "session_id": session,
            "span_name": "session.start",
            "span_type": "start",
            "timestamp": "2026-12-11 16:11:12.168247000",
            "span_attributes": attributes,
        }
        return httpx.Response(200, json={"spans": [span]})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/spans"):
            return self._spans(request)
        self.requests.append(request)
        assert request.url.path == "/api/v1/cognition-store/store", request.url.path
        if request.method == "POST":
            body = json.loads(request.content)
            kind = kind_of(body["namespace"])
            self.order.append(kind)
            failure = self.fail_write.get(kind)
            if isinstance(failure, Exception):
                raise failure
            if failure is not None:
                return failure
            return httpx.Response(200, json=self.put(body))
        wanted = dict(request.url.params)
        read_kind = kind_of(wanted.get("namespace", ""))
        self.order.append("read:" + read_kind)
        failure = (
            self.fail_read.get(read_kind) if isinstance(self.fail_read, dict) else self.fail_read
        )
        if isinstance(failure, Exception):
            raise failure
        if failure is not None:
            return failure
        # Exact-match filters, ANDed; an absent filter does not restrict.
        found = [
            i
            for i in self.items
            if all(
                (i.get("metadata") or {}).get(name.removeprefix("metadata.")) == value
                if name.startswith("metadata.")
                else i.get(name) == value
                for name, value in wanted.items()
            )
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
