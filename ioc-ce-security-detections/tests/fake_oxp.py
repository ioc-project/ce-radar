#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""A minimal in-memory OXP session events endpoint for ``httpx.MockTransport``."""

from __future__ import annotations

import json
import re
from urllib.parse import unquote

import httpx

PATH = re.compile(r"^/api/v1/realtime/sessions/(?P<sid>[^/]+)/events$")


def make_event(session_id: str, n: int) -> dict:
    return {
        "event_id": f"e{n:06d}",
        "type": "llm.started",
        "session": {"id": session_id, "sequence": n},
        "input": f"SECRET-INPUT-{n}",
        "output": f"SECRET-OUTPUT-{n}",
    }


class FakeOxp:
    """Serves ``events[session_id]`` in order, honouring ``start_event_id`` (inclusive) and
    ``limit`` like the real endpoint. Unknown sessions get a 404."""

    def __init__(self) -> None:
        self.events: dict[str, list[dict]] = {}
        self.requests: list[httpx.Request] = []
        self.fail: dict[str, httpx.Response | Exception] = {}
        self.stored: list[dict] = []
        self.store_response: httpx.Response | Exception | None = None

    def add(self, session_id: str, first: int, last: int) -> None:
        self.events.setdefault(session_id, []).extend(
            make_event(session_id, n) for n in range(first, last + 1)
        )

    def queries(self) -> list[dict[str, str]]:
        return [dict(r.url.params) for r in self.requests]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/api/v1/cognition-store/store":
            self.stored.append(json.loads(request.content))
            if isinstance(self.store_response, Exception):
                raise self.store_response
            return self.store_response or httpx.Response(
                200, json={**self.stored[-1], "timestamp": "2026-01-01T00:00:00Z"}
            )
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
