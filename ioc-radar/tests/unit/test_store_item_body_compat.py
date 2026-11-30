#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The SCOPE API request RADAR sends is the one the old client sent, and the types of the
``ioc-scope-client`` package accept recorded responses.

``tests/fixtures/scope/store_item_request_*.json`` were recorded from the previous client's
``to_dict()`` before it was removed (specs/015-ioc-scope-api-client, task T008)."""

import json
from pathlib import Path
from uuid import UUID

import httpx
import pytest
from scope_client.models import RealtimeEventPage, StoreItem
from scope_client.types import Unset

from ioc_radar.scope_api import ScopeApi
from ioc_radar.store import build_item

FIXTURES = Path(__file__).parent.parent / "fixtures" / "scope"
REQUESTS = sorted(FIXTURES.glob("store_item_request_*.json"))


@pytest.mark.parametrize("path", REQUESTS, ids=lambda p: p.stem)
async def test_request_body_equals_the_recorded_body(path):
    recorded = json.loads(path.read_text())
    args = recorded["args"]
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json={**recorded["body"], "timestamp": "2026-01-01T00:00:00Z"})

    api = ScopeApi("http://scope.test", 5.0, transport=httpx.MockTransport(handler))
    try:
        item = build_item(
            args["ce_id"], args["session_id"], args["kind"], args["value"], args["trace_id"]
        )
        await api.create_store_item(item)
    finally:
        await api.aclose()
    assert json.loads(sent[0].content) == recorded["body"]


def test_there_are_recorded_requests():
    assert len(REQUESTS) >= 3


def test_build_item_uses_the_session_as_key_and_the_kind_as_namespace():
    item = build_item("11111111-1111-1111-1111-111111111111", "s-9", "history", [], None)
    assert item.ce_id == UUID("11111111-1111-1111-1111-111111111111")
    assert (item.namespace, item.key) == ("ioc.ce.radar.history", "s-9")
    assert not isinstance(item.metadata, (type(None), Unset))
    assert isinstance(item.metadata.trace_id, Unset)  # empty trace id is left out of the body
    assert isinstance(item.metadata.mas_id, Unset)  # the event schema has no MAS id


def test_a_recorded_event_page_loads_through_the_package_types():
    recorded = json.loads((FIXTURES / "events_page.json").read_text())
    page = RealtimeEventPage.from_dict(recorded)
    assert page.session_id == "s-1" and page.has_more is True
    assert [e.to_dict()["event_id"] for e in page.events] == ["e000001", "e000002"]
    # An event item gives back exactly the recorded dict (nested objects and nulls included).
    assert [e.to_dict() for e in page.events] == recorded["events"]


def test_a_recorded_store_item_loads_and_keeps_nested_nulls():
    item = StoreItem.from_dict(json.loads((FIXTURES / "store_item.json").read_text()))
    assert item.value == {"verdict": "clear", "none": None}
    assert not isinstance(item.metadata, (type(None), Unset))
    assert item.metadata.session_id == "s-1"
    assert item.timestamp.year == 2026
