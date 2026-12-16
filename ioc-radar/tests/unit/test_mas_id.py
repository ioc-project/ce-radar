#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The MAS id of a session: read from its session.start span, remembered in a fixed-size LRU
cache, and written as ``metadata.mas_id`` of every store item (the events carry no MAS id)."""

import httpx
import pytest

from ioc_radar.config import Settings
from ioc_radar.mas_id import MasIdCache, StartSpan, plain_session_id
from ioc_radar.scope_api import ScopeApi
from tests.detection_fakes import FakeStore, debate
from tests.unit.test_detection_service import make, run

MAS = "f595381b-0605-450d-a83f-b3ece137a6c6"
PLAIN = "3ee622b1-5f56-42a2-9f1a-d8c8c342efc2"
PREFIXED = f"mad-attack-env_{PLAIN}"
EVENTS = [{"source": {"service_name": "mad-attack-env"}}]


def cache_and_client(store, max_entries=8):
    client = ScopeApi("http://scope.test:8000", 10.0, transport=httpx.MockTransport(store))
    return MasIdCache(max_entries, 10.0), client


def test_the_event_prefix_is_removed_from_the_session_id():
    assert plain_session_id(PREFIXED, EVENTS) == PLAIN
    assert plain_session_id(PLAIN, EVENTS) == PLAIN
    assert plain_session_id(PREFIXED, []) == PREFIXED
    assert plain_session_id("other_x", EVENTS) == "other_x"


async def test_the_id_comes_from_the_start_span_of_the_bare_session_id():
    store = FakeStore()
    store.application_ids[PLAIN] = MAS
    cache, client = cache_and_client(store)
    assert (await cache.resolve(client, PREFIXED, EVENTS)).mas_id == MAS
    (request,) = store.span_requests
    assert request.url.path == f"/api/v1/sessions/{PLAIN}/spans"
    assert dict(request.url.params) == {"spanTypes": "start", "limit": "1"}


async def test_the_span_id_is_the_start_spans_own_id():
    store = FakeStore()
    store.application_ids["s1"] = MAS
    cache, client = cache_and_client(store)
    assert await cache.resolve(client, "s1", []) == StartSpan(MAS, "span-s1")


async def test_a_session_checked_recently_is_not_looked_up_again():
    store = FakeStore()
    store.application_ids["s1"] = MAS
    cache, client = cache_and_client(store)
    for _ in range(3):
        assert (await cache.resolve(client, "s1", [])).mas_id == MAS
    assert len(store.span_requests) == 1


async def test_a_session_without_an_id_is_remembered_too():
    store = FakeStore()
    cache, client = cache_and_client(store)
    first = await cache.resolve(client, "s1", [])
    assert first.mas_id is None and first.span_id == "span-s1"  # the span exists, without an id
    assert await cache.resolve(client, "s1", []) == first
    assert len(store.span_requests) == 1


async def test_the_least_recently_used_session_is_evicted_at_the_fixed_size():
    store = FakeStore()
    cache, client = cache_and_client(store, max_entries=2)
    for session in ("a", "b"):
        await cache.resolve(client, session, [])
    await cache.resolve(client, "a", [])  # a is now newer than b
    await cache.resolve(client, "c", [])  # evicts b
    assert cache.entries == 2
    store.span_requests.clear()
    await cache.resolve(client, "a", [])
    await cache.resolve(client, "c", [])
    assert store.span_requests == []
    await cache.resolve(client, "b", [])
    assert len(store.span_requests) == 1


@pytest.mark.parametrize(
    "failure",
    [
        httpx.Response(500),
        httpx.Response(200, json={"nope": 1}),
        httpx.ConnectError("down"),
        httpx.ReadTimeout("slow"),
    ],
)
async def test_a_failed_lookup_gives_no_id_is_not_remembered_and_never_raises(failure):
    store = FakeStore()
    store.fail_spans = failure
    cache, client = cache_and_client(store)
    assert await cache.resolve(client, "s1", []) == StartSpan()
    assert cache.entries == 0
    store.fail_spans = None
    store.application_ids["s1"] = MAS
    assert (await cache.resolve(client, "s1", [])).mas_id == MAS  # tried again


def test_the_cache_size_is_a_setting():
    assert Settings(_env_file=None, scope_api_base_url="http://x").mas_id_cache_size == 1024
    with pytest.raises(ValueError):
        Settings(_env_file=None, scope_api_base_url="http://x", mas_id_cache_size=0)


async def test_every_store_item_carries_the_mas_id_and_the_start_span_id():
    service, _, store, client, *_ = make()
    store.application_ids["s1"] = MAS
    await run(service, client, debate(["a", "b"], 2, session="s1"), session="s1")
    await run(service, client, debate(["a", "b"], 3, session="s1"), session="s1")  # adds history
    kinds = ("input", "state", "output", "history")
    assert all(store.get(kind, "s1") for kind in kinds)
    for kind in kinds:
        metadata = store.get(kind, "s1")["metadata"]
        assert metadata["mas_id"] == MAS
        assert metadata["span_id"] == "span-s1"
    assert len(store.span_requests) == 1  # one lookup for both runs


async def test_without_an_id_the_items_have_no_mas_id_and_the_run_still_succeeds():
    service, _, store, client, *_ = make()
    assert await run(service, client, debate(["a", "b"], 2)) == "ok"
    for item in store.items:
        assert "mas_id" not in item["metadata"]
        assert item["metadata"]["span_id"] == "span-debate-1"  # the span exists, without an id


async def test_a_failing_lookup_does_not_fail_the_run():
    service, _, store, client, *_ = make()
    store.fail_spans = httpx.Response(503)
    assert await run(service, client, debate(["a", "b"], 2)) == "ok"
    assert all(
        "mas_id" not in i["metadata"] and "span_id" not in i["metadata"] for i in store.items
    )


async def test_known_is_false_before_a_lookup_and_after_a_failed_one_and_true_after_an_answer():
    store = FakeStore()
    cache, client = cache_and_client(store)
    assert cache.known("s1") is False
    store.fail_spans = httpx.Response(500)
    await cache.resolve(client, "s1", [])
    assert cache.known("s1") is False
    store.fail_spans = None
    await cache.resolve(client, "s1", [])  # the span exists, without an application id
    assert cache.known("s1") is True
    store.application_ids["s2"] = MAS
    await cache.resolve(client, "s2", [])
    assert cache.known("s2") is True
