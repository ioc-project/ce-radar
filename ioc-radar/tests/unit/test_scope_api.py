#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Contract of ``ioc_radar.scope_api``: the three SCOPE API calls RADAR makes
(specs/018-scope-client-package/contracts/scope-api-module.md)."""

import json
from uuid import UUID

import httpx
import pytest
from scope_client.models import RealtimeEventPage, StoreItem, StoreItemRequest, StoreMetadata
from scope_client.types import UNSET, Unset

from ioc_radar.scope_api import ScopeApi, ScopeStatusError

CE_ID = "11111111-1111-1111-1111-111111111111"
PAGE = {
    "session_id": "s1",
    "events": [{"event_id": "e1", "type": "llm.started"}],
    "has_more": False,
}
ITEM = {
    "ce_id": CE_ID,
    "namespace": "ioc.ce.radar.output",
    "key": "s1",
    "value": {"a": 1},
    "timestamp": "2026-01-01T00:00:00Z",
}


class Recorder:
    """A MockTransport handler that records requests and answers with ``response``."""

    def __init__(self, response=None):
        self.requests: list[httpx.Request] = []
        self.response = response if response is not None else httpx.Response(200, json=PAGE)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


@pytest.fixture
async def make():
    apis = []

    def build(handler, base_url="http://scope.test:8000", **kwargs):
        api = ScopeApi(base_url, 5.0, transport=httpx.MockTransport(handler), **kwargs)
        apis.append(api)
        return api

    yield build
    for api in apis:
        await api.aclose()


async def test_events_request_has_path_and_only_the_given_query_keys(make):
    rec = Recorder()
    api = make(rec)
    page = await api.get_session_events("s1", limit=500)
    request = rec.requests[0]
    assert request.method == "GET"
    assert request.url.path == "/api/v1/realtime/sessions/s1/events"
    assert dict(request.url.params) == {"limit": "500"}
    assert isinstance(page, RealtimeEventPage)
    assert page.session_id == "s1" and page.has_more is False
    assert [e.to_dict() for e in page.events] == [{"event_id": "e1", "type": "llm.started"}]


async def test_events_start_event_id_is_sent_only_when_given(make):
    rec = Recorder()
    api = make(rec)
    await api.get_session_events("s1", limit=2, start_event_id="e000007")
    assert dict(rec.requests[0].url.params) == {"limit": "2", "start_event_id": "e000007"}


async def test_session_id_is_url_quoted_in_the_path(make):
    rec = Recorder()
    api = make(rec)
    await api.get_session_events("a/b c", limit=2)
    assert rec.requests[0].url.raw_path.startswith(b"/api/v1/realtime/sessions/a%2Fb%20c/events")


@pytest.mark.parametrize(
    ("base_url", "prefix"),
    [
        ("http://scope.test:8000", "http://scope.test:8000/api/v1/"),
        ("http://scope.test:8000/", "http://scope.test:8000/api/v1/"),
        ("https://gw.test/scope", "https://gw.test/scope/api/v1/"),
        ("https://gw.test/scope/", "https://gw.test/scope/api/v1/"),
    ],
)
async def test_requests_go_under_the_base_url(make, base_url, prefix):
    rec = Recorder()
    api = make(rec, base_url=base_url)
    await api.get_session_events("s1", limit=2)
    assert str(rec.requests[0].url).startswith(prefix + "realtime/sessions/s1/events")


async def test_unknown_extra_fields_are_tolerated(make):
    api = make(Recorder(httpx.Response(200, json={**PAGE, "future_field": {"x": 1}})))
    page = await api.get_session_events("s1", limit=2)
    assert page.session_id == "s1"


@pytest.mark.parametrize("body", [{"unexpected": True}, [], "text"])
async def test_an_unparseable_200_raises_with_status_200(make, body):
    api = make(Recorder(httpx.Response(200, json=body)))
    with pytest.raises(ScopeStatusError) as exc:
        await api.get_session_events("s1", limit=2)
    assert exc.value.status_code == 200


async def test_create_store_item_request(make):
    rec = Recorder(httpx.Response(200, json=ITEM))
    api = make(rec)
    value = {"state": {"missing": None, "list": [1, None, "x"]}, "n": 0, "ok": False}
    item = StoreItemRequest(
        ce_id=UUID(CE_ID),
        namespace="ioc.ce.radar.state",
        key="s1",
        value=value,
        metadata=StoreMetadata(session_id="s1"),
    )
    assert await api.create_store_item(item) is None
    request = rec.requests[0]
    assert request.method == "POST"
    assert request.url.path == "/api/v1/cognition-store/store"
    assert request.headers["content-type"].startswith("application/json")
    # No "type", no unset metadata keys, but None values inside the value are kept.
    assert json.loads(request.content) == {
        "ce_id": CE_ID,
        "namespace": "ioc.ce.radar.state",
        "key": "s1",
        "value": value,
        "metadata": {"session_id": "s1"},
    }


async def test_create_store_item_keeps_a_null_value_and_sends_set_metadata(make):
    rec = Recorder(httpx.Response(200, json=ITEM))
    api = make(rec)
    item = StoreItemRequest(
        ce_id=UUID(CE_ID),
        namespace="ioc.ce.radar.output",
        key="s1",
        value=None,
        metadata=StoreMetadata(session_id="s1", trace_id="t1"),
    )
    await api.create_store_item(item)
    body = json.loads(rec.requests[0].content)
    assert body["value"] is None and "value" in body
    assert body["metadata"] == {"session_id": "s1", "trace_id": "t1"}


async def test_create_store_item_ignores_the_response_body_on_200(make):
    api = make(Recorder(httpx.Response(200, text="not json")))
    item = StoreItemRequest(ce_id=UUID(CE_ID), namespace="n", key="k", value=1)
    assert await api.create_store_item(item) is None


async def test_list_store_items_query_and_result(make):
    rec = Recorder(httpx.Response(200, json=[ITEM]))
    api = make(rec)
    items = await api.list_store_items(
        ce_id=UUID(CE_ID), namespace="ioc.ce.radar.output", key="s1", session_id="s1"
    )
    request = rec.requests[0]
    assert request.method == "GET"
    assert request.url.path == "/api/v1/cognition-store/store"
    assert dict(request.url.params) == {
        "ce_id": CE_ID,
        "namespace": "ioc.ce.radar.output",
        "key": "s1",
        "metadata.session_id": "s1",
    }
    assert len(items) == 1 and isinstance(items[0], StoreItem)
    assert items[0].value == {"a": 1}


async def test_list_store_items_tolerates_fields_the_types_do_not_know(make):
    extra = {**ITEM, "future": 1, "metadata": {"session_id": "s1", "future_meta": True}}
    api = make(Recorder(httpx.Response(200, json=[extra])))
    items = await api.list_store_items(ce_id=UUID(CE_ID), namespace="n", key="k", session_id="s1")
    assert not isinstance(items[0].metadata, (type(None), Unset))
    assert items[0].metadata.session_id == "s1"
    assert items[0].value == {"a": 1}


async def test_list_store_items_empty_and_unparseable(make):
    api = make(Recorder(httpx.Response(200, json=[])))
    assert (
        await api.list_store_items(ce_id=UUID(CE_ID), namespace="n", key="k", session_id="s") == []
    )
    api = make(Recorder(httpx.Response(200, json={"not": "a list"})))
    with pytest.raises(ScopeStatusError) as exc:
        await api.list_store_items(ce_id=UUID(CE_ID), namespace="n", key="k", session_id="s")
    assert exc.value.status_code == 200


@pytest.mark.parametrize("status", [201, 204, 400, 404, 422, 500, 503])
async def test_any_status_but_200_raises_with_that_status(make, status):
    api = make(Recorder(httpx.Response(status, json={})))
    with pytest.raises(ScopeStatusError) as exc:
        await api.get_session_events("s1", limit=2)
    assert exc.value.status_code == status
    item = StoreItemRequest(ce_id=UUID(CE_ID), namespace="n", key="k", value=1)
    with pytest.raises(ScopeStatusError) as exc:
        await api.create_store_item(item)
    assert exc.value.status_code == status


async def test_error_text_has_no_body_url_or_credential(make):
    body = "secret body http://user:pw@host/path?token=abc"
    api = make(Recorder(httpx.Response(500, text=body)), base_url="http://scope.test:8000")
    with pytest.raises(ScopeStatusError) as exc:
        await api.get_session_events("sensitive-session", limit=2)
    text = str(exc.value) + repr(exc.value)
    assert str(exc.value) == "HTTP 500"
    for leaked in ("secret", "user:pw", "token", "scope.test", "sensitive-session"):
        assert leaked not in text


async def test_redirects_are_not_followed(make):
    rec = Recorder(httpx.Response(302, headers={"location": "http://elsewhere.test/x"}))
    api = make(rec)
    with pytest.raises(ScopeStatusError) as exc:
        await api.get_session_events("s1", limit=2)
    assert exc.value.status_code == 302
    assert len(rec.requests) == 1


async def test_transport_errors_propagate_as_httpx_errors(make):
    api = make(Recorder(httpx.ConnectTimeout("slow")))
    with pytest.raises(httpx.TimeoutException):
        await api.get_session_events("s1", limit=2)
    api = make(Recorder(httpx.ConnectError("down")))
    with pytest.raises(httpx.HTTPError):
        await api.get_session_events("s1", limit=2)


async def test_no_credentials_or_cookies_are_sent(make):
    rec = Recorder()
    api = make(rec)
    await api.get_session_events("s1", limit=2)
    headers = {k.lower() for k in rec.requests[0].headers}
    assert "authorization" not in headers and "cookie" not in headers


async def test_tls_flag_is_kept_and_close_closes_the_client(make):
    api = make(Recorder(), verify_tls=False)
    assert api.verify_tls is False
    assert api.is_closed is False
    await api.aclose()
    assert api.is_closed is True


MARKER = "LEAK-MARKER"


@pytest.mark.parametrize(
    ("response", "status"),
    [
        (httpx.Response(500, text=f"boom {MARKER}"), 500),
        (httpx.Response(422, json={"detail": [{"msg": MARKER, "loc": ["x"], "type": "t"}]}), 422),
        (httpx.Response(404, json={"detail": MARKER}), 404),
        (httpx.Response(200, text=f"{{not json {MARKER}"), 200),
        (httpx.Response(200, json={"session_id": MARKER}), 200),
        (httpx.Response(200, json={**PAGE, "has_more": MARKER}), 200),
        (httpx.Response(200, json={**PAGE, "events": MARKER}), 200),
    ],
)
async def test_errors_carry_the_status_only_and_never_the_body(make, caplog, response, status):
    api = make(Recorder(response))
    with pytest.raises(ScopeStatusError) as exc:
        await api.get_session_events("s1", limit=2)
    assert exc.value.status_code == status
    assert str(exc.value) == f"HTTP {status}"
    assert exc.value.__cause__ is None
    assert exc.value.__context__ is None or exc.value.__suppress_context__
    assert MARKER not in repr(exc.value) and MARKER not in caplog.text


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, text=f"boom {MARKER}"),
        httpx.Response(200, json=[{"ce_id": MARKER}]),
        httpx.Response(200, json=[{**ITEM, "timestamp": MARKER}]),
        httpx.Response(200, text=f"{{not json {MARKER}"),
    ],
)
async def test_list_errors_never_carry_the_body(make, caplog, response):
    api = make(Recorder(response))
    with pytest.raises(ScopeStatusError) as exc:
        await api.list_store_items(ce_id=UUID(CE_ID), namespace="n", key="k", session_id="s")
    assert str(exc.value) in {"HTTP 500", "HTTP 200"}
    assert exc.value.__cause__ is None
    assert exc.value.__context__ is None or exc.value.__suppress_context__
    assert MARKER not in repr(exc.value) and MARKER not in caplog.text


async def test_a_failed_write_carries_the_status_only(make, caplog):
    api = make(Recorder(httpx.Response(503, text=f"down {MARKER}")))
    item = StoreItemRequest(ce_id=UUID(CE_ID), namespace="n", key="k", value=MARKER)
    with pytest.raises(ScopeStatusError) as exc:
        await api.create_store_item(item)
    assert str(exc.value) == "HTTP 503"
    assert MARKER not in repr(exc.value) and MARKER not in caplog.text


@pytest.mark.parametrize("status", [301, 302, 307])
async def test_every_redirect_status_is_not_followed(make, status):
    rec = Recorder(httpx.Response(status, headers={"location": "http://elsewhere.test/x"}))
    api = make(rec)
    with pytest.raises(ScopeStatusError) as exc:
        await api.get_session_events("s1", limit=2)
    assert exc.value.status_code == status and len(rec.requests) == 1


@pytest.mark.parametrize("error", [httpx.ConnectError("no route"), httpx.ReadTimeout("slow")])
async def test_transport_failures_propagate_for_every_call(make, error):
    api = make(Recorder(error))
    with pytest.raises(type(error)):
        await api.get_session_events("s1", limit=2)
    with pytest.raises(type(error)):
        await api.list_store_items(ce_id=UUID(CE_ID), namespace="n", key="k", session_id="s")
    item = StoreItemRequest(ce_id=UUID(CE_ID), namespace="n", key="k", value=1)
    with pytest.raises(type(error)):
        await api.create_store_item(item)


def test_unset_is_the_marker_for_absent_optional_fields():
    item = StoreItemRequest(ce_id=UUID(CE_ID), namespace="n", key="k", value=1)
    assert item.type_ is UNSET and item.metadata is UNSET


# ---- span events (specs/2026-12-18-evaluate-agent-verdict, T002) ----


async def test_span_events_request_has_path_and_limit(make):
    rec = Recorder()
    api = make(rec)
    page = await api.get_span_events("b7ad6b7169203331")
    request = rec.requests[0]
    assert request.method == "GET"
    assert request.url.path == "/api/v1/realtime/spans/b7ad6b7169203331/events"
    assert dict(request.url.params) == {"limit": "1"}
    assert isinstance(page, RealtimeEventPage)
    assert page.session_id == "s1"


async def test_span_id_is_url_quoted_in_the_path(make):
    rec = Recorder()
    api = make(rec)
    await api.get_span_events("a/b c")
    assert rec.requests[0].url.raw_path.startswith(b"/api/v1/realtime/spans/a%2Fb%20c/events")


@pytest.mark.parametrize("status", [404, 500, 503])
async def test_span_events_non_200_raises_before_the_body_is_read(make, status):
    api = make(Recorder(httpx.Response(status, text="not json at all")))
    with pytest.raises(ScopeStatusError) as exc:
        await api.get_span_events("sp")
    assert exc.value.status_code == status


@pytest.mark.parametrize(
    "body",
    [{"unexpected": True}, [], "text", {"session_id": 7, "events": [], "has_more": False}],
)
async def test_span_events_unusable_200_raises_with_status_200(make, body):
    api = make(Recorder(httpx.Response(200, json=body)))
    with pytest.raises(ScopeStatusError) as exc:
        await api.get_span_events("sp")
    assert exc.value.status_code == 200
