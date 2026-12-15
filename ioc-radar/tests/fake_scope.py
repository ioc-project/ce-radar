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

    def __call__(self, request: httpx.Request) -> httpx.Response:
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
        self.requests.append(request)
        raw_path = request.url.raw_path.split(b"?")[0].decode()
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
