#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import json
import time

import pytest

from tests.conftest import FIXTURES

JSON = {"content-type": "application/json"}


def load(name: str, session_id: str | None = None) -> dict:
    event = json.loads((FIXTURES / "valid" / f"{name}.json").read_text())
    if session_id is not None:
        event["session"]["id"] = session_id
    return event


def post(client, event):
    return client.post("/callback", content=json.dumps(event), headers=JSON)


def test_started_makes_the_session_running(client):
    r = post(client, load("topology.session.started", "sess-A"))
    assert (r.status_code, r.json()) == (200, {"status": "accepted"})
    store = client.app.state.sessions
    assert store.get("sess-A").state == "running"
    assert (store.running_count, store.ended_count) == (1, 0)


def test_completed_ends_the_session(client):
    post(client, load("topology.session.started", "sess-A"))
    r = post(client, load("topology.session.completed", "sess-A"))
    assert (r.status_code, r.json()) == (200, {"status": "accepted"})
    store = client.app.state.sessions
    session = store.get("sess-A")
    assert session.state == "ended" and session.ended_at.year == 2026
    assert (store.running_count, store.ended_count) == (0, 1)


def test_the_store_is_updated_before_the_response_returns(client):
    start = time.monotonic()
    post(client, load("topology.session.started", "sess-A"))
    assert client.app.state.sessions.get("sess-A") is not None
    assert time.monotonic() - start < 1.0  # SC-001


def test_completed_before_started_ends_up_ended(client):
    post(client, load("topology.session.completed", "sess-A"))
    post(client, load("topology.session.started", "sess-A"))
    assert client.app.state.sessions.get("sess-A").state == "ended"


def test_duplicates_do_not_create_extra_sessions(client):
    for _ in range(3):
        post(client, load("topology.session.started", "sess-A"))
    assert client.app.state.sessions.running_count == 1


@pytest.mark.parametrize(
    "name",
    [
        "llm.started",
        "tool.started",
        "topology.node.started",
        "topology.node.completed",
        "topology.edge.updated",
        "mcp.message.sent",
    ],
)
def test_other_event_types_do_not_change_sessions(client, name):
    r = post(client, load(name, "sess-A"))
    assert r.status_code == 200
    store = client.app.state.sessions
    assert store.get("sess-A") is None and (store.running_count, store.ended_count) == (0, 0)


def test_an_empty_session_id_is_rejected_by_the_schema_and_tracks_nothing(client):
    assert post(client, load("topology.session.started", "")).status_code == 422
    assert client.app.state.sessions.running_count == 0


@pytest.mark.parametrize(
    ("body", "headers", "status"),
    [
        (b"not json", JSON, 400),
        (b"", JSON, 400),
        (b'{"type": "topology.session.started"}', JSON, 422),
        (json.dumps(load("topology.session.started", "sess-A")).encode(), {}, 415),
    ],
)
def test_rejected_deliveries_change_nothing(client, body, headers, status):
    assert client.post("/callback", content=body, headers=headers).status_code == status
    store = client.app.state.sessions
    assert (store.running_count, store.ended_count) == (0, 0)


def test_an_oversized_delivery_changes_nothing(client, settings):
    event = load("topology.session.started", "sess-A")
    event["data"] = {"pad": "x" * (settings.max_body_bytes + 1)}
    assert post(client, event).status_code == 413
    assert client.app.state.sessions.get("sess-A") is None


def test_an_invalid_session_event_changes_nothing(client):
    event = load("topology.session.started", "sess-A")
    event["data"] = {"unexpected": 1}  # session data must be empty
    assert post(client, event).status_code == 422
    assert client.app.state.sessions.get("sess-A") is None
