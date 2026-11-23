#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The test stores follow the real OXP rule: an item is identified by (namespace, key) alone.

The OXP table has ``UNIQUE (namespace, key)`` and writes with ``ON CONFLICT (namespace, key) DO
UPDATE``. A fake that appended instead hid the defect of specs/010, so these tests guard the
doubles themselves.
"""

import httpx

from tests.detection_fakes import CE_ID, FakeStore
from tests.fake_oxp import FakeOxp

OTHER_CE = "11111111-1111-4111-8111-111111111111"


def body(namespace: str, key: str, value, *, ce_id: str = CE_ID, session: str | None = "s1"):
    return {
        "ce_id": ce_id,
        "namespace": namespace,
        "key": key,
        "value": value,
        "metadata": {"session_id": session} if session else None,
    }


def post(handler, payload) -> httpx.Response:
    return handler(
        httpx.Request("POST", "http://oxp.test/api/v1/cognition-store/store", json=payload)
    )


def test_fake_store_replaces_on_a_repeated_namespace_and_key():
    store = FakeStore()
    first = post(store, body("ns.output", "s1", {"n": 1})).json()
    post(store, body("ns.output", "s2", {"n": 2}))
    post(store, body("ns.output", "s1", {"n": 3}, ce_id=OTHER_CE, session=None))
    assert [(i["key"], i["value"]) for i in store.items] == [("s1", {"n": 3}), ("s2", {"n": 2})]
    replaced = store.items[0]
    assert replaced["ce_id"] == OTHER_CE and replaced["metadata"] is None  # replaced, not merged
    assert replaced["timestamp"] > first["timestamp"]  # a new timestamp, the original position
    assert len(store.writes) == 3  # the write log keeps every write


def test_fake_store_keeps_items_of_other_namespaces_and_keys():
    store = FakeStore()
    post(store, body("ns.output", "s1", 1))
    post(store, body("ns.state", "s1", 2))  # same key, other namespace
    post(store, body("ns.output", "s2", 3))  # same namespace, other key
    assert len(store.items) == 3


def test_fake_store_reads_with_exact_match_filters_that_are_anded():
    store = FakeStore()
    post(store, body("ns.state", "s1", 1))
    post(store, body("ns.state", "s2", 2, session="s2"))
    url = "http://oxp.test/api/v1/cognition-store/store"

    def read(**params):
        return store(httpx.Request("GET", url, params=params)).json()

    assert len(read(namespace="ns.state")) == 2  # an absent filter does not restrict
    assert [i["key"] for i in read(namespace="ns.state", key="s2")] == ["s2"]
    assert [i["key"] for i in read(**{"metadata.session_id": "s1"})] == ["s1"]
    assert read(namespace="ns.state", key="s1", ce_id=OTHER_CE) == []
    assert read(namespace="ns.stat") == []  # exact, not prefix


def test_fake_oxp_store_follows_the_same_rule():
    oxp = FakeOxp()
    handler = oxp
    for value in (1, 2):
        post(handler, body("ioc.ce.security-detections.output", "s1", value))
    post(handler, body("ioc.ce.security-detections.output", "s2", 3))
    assert [(i["key"], i["value"]) for i in oxp.stored] == [("s1", 2), ("s2", 3)]
    assert len(oxp.writes) == 3
    assert [i["value"] for i in oxp.stored_by_kind("output")] == [2, 3]
    assert [w["value"] for w in oxp.writes_of("output")] == [1, 2, 3]
