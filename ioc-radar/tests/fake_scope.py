#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""A minimal in-memory SCOPE session events endpoint for ``httpx.MockTransport``."""

from __future__ import annotations

import json
import re
from urllib.parse import unquote

import httpx

from ioc_radar.store import item_namespace

PATH = re.compile(r"^/api/v1/realtime/sessions/(?P<sid>[^/]+)/events$")
SPAN_PATH = re.compile(r"^/api/v1/realtime/spans/(?P<span>[^/]+)/events$")


def make_event(session_id: str, n: int) -> dict:
    return {
        "event_id": f"e{n:06d}",
        "type": "llm.started",
        "session": {"id": session_id, "sequence": n},
        "input": f"SECRET-INPUT-{n}",
        "output": f"SECRET-OUTPUT-{n}",
    }


class FakeScope:
    """Serves ``events[session_id]`` in order, honouring ``start_event_id`` (inclusive) and
    ``limit`` like the real endpoint. Unknown sessions get a 404."""

    def __init__(self) -> None:
        self.events: dict[str, list[dict]] = {}
        self.requests: list[httpx.Request] = []
        self.fail: dict[str, httpx.Response | Exception] = {}
        self.stored: list[dict] = []  # the store's items: one per (namespace, key)
        self.writes: list[dict] = []  # every accepted write, in order
        self.store_reads = 0
        self.store_read_namespaces: list[str] = []
        self.store_response: httpx.Response | Exception | None = None
        self.fail_store: httpx.Response | Exception | None = None  # store reads (GET)
        # Off by default (the lookup then fails, as before). When on, the session.start span of a
        # session: bare session id -> its application id; a session not listed has a span without
        # one. ``span_requests`` counts the lookups.
        self.serve_spans = False
        self.application_ids: dict[str, str] = {}
        self.span_requests: list[httpx.Request] = []
        # The events-of-a-span endpoint: span id -> the session it belongs to. A span not listed
        # gets a 404; ``span_event_failures`` answers a span with the given failure instead.
        self.span_sessions: dict[str, str] = {}
        self.span_event_requests: list[httpx.Request] = []
        self.span_event_failures: dict[str, httpx.Response | Exception] = {}

    def stored_by_kind(self, kind: str) -> list[dict]:
        """The stored items of one kind (one per session)."""
        return [item for item in self.stored if item["namespace"] == item_namespace(kind)]

    def writes_of(self, kind: str) -> list[dict]:
        """Every accepted write of one kind, oldest first (the store keeps only the newest)."""
        return [item for item in self.writes if item["namespace"] == item_namespace(kind)]

    def stored_write(self, body: dict) -> dict:
        """The store's write: replace on a repeated (namespace, key), else append."""
        item = {
            **body,
            "timestamp": f"2026-01-01T00:{len(self.writes) // 60:02d}:{len(self.writes) % 60:02d}Z",
        }
        self.writes.append(item)
        for index, existing in enumerate(self.stored):
            if existing["namespace"] == body["namespace"] and existing["key"] == body["key"]:
                self.stored[index] = item
                return item
        self.stored.append(item)
        return item

    def add(self, session_id: str, first: int, last: int) -> None:
        self.events.setdefault(session_id, []).extend(
            make_event(session_id, n) for n in range(first, last + 1)
        )

    def reads_of(self, kind: str) -> int:
        """How many store reads asked for the namespace of ``kind``."""
        return self.store_read_namespaces.count(item_namespace(kind))

    def queries(self) -> list[dict[str, str]]:
        return [dict(r.url.params) for r in self.requests]

    def _spans(self, request: httpx.Request) -> httpx.Response:
        self.span_requests.append(request)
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

    def _span_events(self, request: httpx.Request, span_id: str) -> httpx.Response:
        self.span_event_requests.append(request)
        failure = self.span_event_failures.get(span_id)
        if isinstance(failure, Exception):
            raise failure
        if failure is not None:
            return failure
        session_id = self.span_sessions.get(span_id)
        if session_id is None:
            return httpx.Response(404, json={"detail": "not found"})
        events = [make_event(session_id, 1)][: int(request.url.params.get("limit", "1"))]
        return httpx.Response(
            200, json={"session_id": session_id, "events": events, "has_more": False}
        )

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.serve_spans and request.url.path.endswith("/spans"):
            return self._spans(request)
        if request.method == "GET" and request.url.path == "/api/v1/cognition-store/store":
            self.store_reads += 1
            wanted = dict(request.url.params)
            self.store_read_namespaces.append(wanted.get("namespace", ""))
            if isinstance(self.fail_store, Exception):
                raise self.fail_store
            if self.fail_store is not None:
                return self.fail_store
            # Exact-match filters, ANDed; an absent filter does not restrict.
            found = [
                item
                for item in self.stored
                if all(
                    (item.get("metadata") or {}).get(name.removeprefix("metadata.")) == value
                    if name.startswith("metadata.")
                    else item.get(name) == value
                    for name, value in wanted.items()
                )
            ]
            return httpx.Response(200, json=found)
        if request.method == "POST" and request.url.path == "/api/v1/cognition-store/store":
            if isinstance(self.store_response, Exception):
                self.stored_write(json.loads(request.content))
                raise self.store_response
            item = self.stored_write(json.loads(request.content))
            return self.store_response or httpx.Response(200, json=item)
        raw_path = request.url.raw_path.split(b"?")[0].decode()
        span_match = SPAN_PATH.match(raw_path)
        if span_match:
            return self._span_events(request, unquote(span_match["span"]))
        self.requests.append(request)
        match = PATH.match(raw_path)
        assert match, f"unexpected path {raw_path}"
        session_id = unquote(match["sid"])
        failure = self.fail.get(session_id)
        if isinstance(failure, Exception):
            raise failure
        if failure is not None:
            return failure
        if session_id not in self.events:
            return httpx.Response(404, json={"detail": "not found"})
        params = request.url.params
        limit = int(params.get("limit", "100"))
        events = self.events[session_id]
        start = params.get("start_event_id")
        first = 0
        if start is not None:
            first = next((i for i, e in enumerate(events) if e["event_id"] >= start), len(events))
        page = events[first : first + limit]
        return httpx.Response(
            200,
            json={
                "session_id": session_id,
                "events": page,
                "has_more": first + limit < len(events),
            },
        )
