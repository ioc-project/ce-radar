#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Every session has its own input, state and output items (specs/010).

The SCOPE store identifies an item by (namespace, key) and replaces an existing item on a
repeated pair, whatever its owner or metadata. ``FakeStore`` does the same, so a CE that wrote
fixed identities would lose all but the newest session here.
"""

import httpx
import pytest

from ioc_radar.store import item_namespace
from tests.detection_fakes import CE_ID, PREVIOUS_NAMESPACE, FakeStore, debate, state_doc
from tests.unit.test_detection_service import make, run

KINDS = ("input", "state", "output")


async def detect(service, client, session, rounds=2):
    return await run(service, client, debate(["a", "b"], rounds, session=session), session=session)


def snapshot(store, session):
    return {kind: store.get(kind, session) for kind in KINDS}


async def test_three_sessions_keep_nine_items_and_the_first_is_untouched():
    service, _, store, client, *_ = make()
    await detect(service, client, "s1")
    first = snapshot(store, "s1")
    assert all(first.values())
    await detect(service, client, "s2")
    await detect(service, client, "s3")
    for kind in KINDS:
        assert [i["key"] for i in store.by_kind(kind)] == ["s1", "s2", "s3"]
        assert {i["namespace"] for i in store.by_kind(kind)} == {item_namespace(kind)}
    assert len(store.items) == 9
    assert snapshot(store, "s1") == first  # byte-identical: later sessions changed nothing of it


async def test_detecting_a_session_again_replaces_only_its_own_items():
    service, _, store, client, *_ = make()
    for session in ("s1", "s2"):
        await detect(service, client, session)
    other = snapshot(store, "s2")
    before = snapshot(store, "s1")
    await detect(service, client, "s1", rounds=3)  # more events arrived
    after = snapshot(store, "s1")
    assert len(store.items) == 7  # s1 now also has a history item (feature 011)
    for kind in KINDS:
        assert after[kind]["value"] != before[kind]["value"]  # replaced
        assert after[kind]["timestamp"] > before[kind]["timestamp"]
    assert snapshot(store, "s2") == other


async def test_every_item_has_the_owner_the_session_and_its_kind_namespace():
    service, _, store, client, *_ = make()
    await detect(service, client, "s1")
    for kind in KINDS:
        item = store.get(kind, "s1")
        assert item["ce_id"] == CE_ID
        assert item["namespace"] == f"ioc.ce.radar.{kind}"
        assert item["key"] == "s1"  # the session id, no prefix or suffix
        assert item["metadata"]["session_id"] == "s1"


async def test_metric_labels_stay_the_fixed_kinds_however_many_sessions_run():
    service, _, store, client, _, metrics = make()
    for number in range(5):
        await detect(service, client, f"session-{number}")
    text = metrics.render().decode()
    labels = {
        line.split('key="')[1].split('"')[0]
        for line in text.splitlines()
        if line.startswith("cognition_store_writes_total{")
    }
    assert labels == set(KINDS) | {"history"}
    assert "session-" not in text


AWKWARD_IDS = [
    "a:b",
    "a/b",
    "a b",
    "output",
    "state:x",
    "input",
    "s" * 300,
    "mad-attack-env_7ab9",
    "mad-attack-env_7ab8",  # differs in one character
]


async def test_awkward_session_ids_never_collide():
    service, _, store, client, *_ = make()
    for session in AWKWARD_IDS:
        assert await detect(service, client, session) == "ok"
    for kind in KINDS:
        assert sorted(i["key"] for i in store.by_kind(kind)) == sorted(AWKWARD_IDS)
    assert len(store.items) == 3 * len(AWKWARD_IDS)
    for session in AWKWARD_IDS:  # each session reads back its own state
        assert store.get("state", session)["value"] == state_doc(2, session)


async def test_a_rejected_write_fails_that_item_and_touches_no_other_session():
    store = FakeStore()
    service, _, _, client, _, metrics = make(store=store)
    await detect(service, client, "s1")
    others = snapshot(store, "s1")
    store.fail_write["state"] = httpx.Response(422, json={"detail": []})  # e.g. a refused key
    assert await detect(service, client, "s2") == "failed"
    text = metrics.render().decode()
    assert 'detection_failures_total{stage="store_state"} 1.0' in text
    assert store.get("state", "s2") is None
    assert store.get("input", "s2") and store.get("output", "s2")  # the others were attempted
    assert snapshot(store, "s1") == others


# ---- a session continues from its own saved state (user story 2) ----


async def test_a_fresh_service_reads_each_sessions_own_state():
    service, _, store, client, *_ = make()
    await detect(service, client, "A")
    await detect(service, client, "B")
    for session in ("A", "B"):
        fresh, detector, _, client2, *_ = make(store=store)  # an empty cache: a restart
        await detect(fresh, client2, session, rounds=3)
        assert detector.calls[0][1] == state_doc(2, session)


async def test_the_state_read_names_the_state_namespace_and_the_session_id():
    service, _, store, client, *_ = make()
    await detect(service, client, "A")
    store.requests.clear()
    fresh, _, _, client2, *_ = make(store=store)
    await detect(fresh, client2, "A", rounds=3)
    reads = [
        dict(r.url.params)
        for r in store.requests
        if r.method == "GET" and r.url.params["namespace"].endswith(".state")
    ]
    assert reads == [
        {
            "ce_id": CE_ID,
            "namespace": "ioc.ce.radar.state",
            "key": "A",
            "metadata.session_id": "A",
        }
    ]


async def test_a_session_without_a_state_item_starts_without_state_whatever_others_hold():
    service, _, store, client, *_ = make()
    await detect(service, client, "A")
    fresh, detector, _, client2, *_ = make(store=store)
    await detect(fresh, client2, "B")  # B has never run; A's state exists
    assert detector.calls[0][1] is None


async def test_items_under_the_old_fixed_identity_are_never_read_written_or_deleted():
    store = FakeStore()
    legacy = []
    for kind in KINDS:
        item = {
            "ce_id": CE_ID,
            "namespace": PREVIOUS_NAMESPACE,  # the base namespace of earlier versions
            "key": kind,  # the fixed key
            "value": {"legacy": kind},
            "metadata": {"session_id": "s1"},
        }
        legacy.append(store.put(item))
    service, detector, _, client, *_ = make(store=store)
    assert await detect(service, client, "s1") == "ok"
    assert detector.calls[0][1] is None  # the old state is not read: the whole trace is run
    assert [i for i in store.items if i["namespace"] == PREVIOUS_NAMESPACE] == legacy
    assert len(store.items) == 6  # the three old items plus the session's own three


@pytest.mark.parametrize("failure", [httpx.Response(503), httpx.ConnectError("down")])
async def test_a_failed_state_read_still_skips_the_session(failure):
    store = FakeStore()
    service, detector, _, client, *_ = make(store=store)
    store.fail_read = failure
    assert await detect(service, client, "s1") == "failed"
    assert detector.calls == [] and store.items == []  # nothing ran, nothing was started empty


async def test_items_under_the_previous_namespaces_are_never_read_written_or_deleted():
    store = FakeStore()
    previous = []
    for kind in (*KINDS, "history"):
        previous.append(
            store.put(
                {
                    "ce_id": CE_ID,
                    "namespace": f"{PREVIOUS_NAMESPACE}.{kind}",
                    "key": "s1",  # same key as now: only the namespace tells them apart
                    "value": {"previous": kind},
                    "metadata": {"session_id": "s1"},
                }
            )
        )
    service, detector, _, client, *_ = make(store=store)
    assert await detect(service, client, "s1") == "ok"
    assert detector.calls[0][1] is None  # the previous state is not read: the whole trace is run
    assert [i for i in store.items if i["namespace"].startswith(PREVIOUS_NAMESPACE)] == previous
    assert {i["namespace"] for i in store.items} - {i["namespace"] for i in previous} == {
        f"ioc.ce.radar.{kind}" for kind in KINDS
    }
