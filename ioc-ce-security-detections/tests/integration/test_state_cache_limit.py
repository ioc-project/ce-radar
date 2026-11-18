#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The state cache is bounded by memory and evicted sessions reload from the store."""

from tests.detection_fakes import FakeModel, debate
from tests.unit.test_collector import Rig

ONE_STATE = len(FakeModel({"observed": 2, "session_id": "s1"}).model_dump_json().encode())


async def test_three_sessions_evict_the_least_recently_used_which_reloads_from_the_store():
    r = Rig(cache_bytes=2 * ONE_STATE + 5)
    try:
        for sid in ("s1", "s2", "s3"):
            r.start(sid)
            r.oxp.events[sid] = debate(["a", "b"], 2, session=sid)
        await r.checker.run_round()
        assert r.cache.entries == 2 and r.cache.evictions == 1
        assert r.cache.get("s1") is None  # the oldest was evicted
        reads = r.oxp.store_reads  # one empty read per first run
        r.oxp.events["s1"] = debate(["a", "b"], 3, session="s1")
        await r.checker.run_round()
        assert r.oxp.store_reads - reads == 1  # exactly one reload, for s1
        s1_call = [c for c in r.detector.calls if c[0].session_id == "s1"][-1]
        assert s1_call[1] == {"observed": 2, "session_id": "s1"}
        assert r.cache.bytes <= 2 * ONE_STATE + 5
    finally:
        await r.checker.aclose()


async def test_a_state_larger_than_the_limit_is_stored_but_never_cached_and_evicts_nothing():
    r = Rig(cache_bytes=ONE_STATE - 1)
    try:
        r.start("s1")
        r.oxp.events["s1"] = debate(["a", "b"], 2, session="s1")
        await r.checker.run_round()
        assert r.cache.entries == 0 and r.cache.evictions == 0
        assert len(r.oxp.stored_by_key("state")) == 1
        reads = r.oxp.store_reads
        r.oxp.events["s1"] = debate(["a", "b"], 3, session="s1")
        await r.checker.run_round()
        assert r.oxp.store_reads - reads == 1  # read back from the store
        assert r.detector.calls[-1][1] == {"observed": 2, "session_id": "s1"}
        assert r.cache.evictions == 0
    finally:
        await r.checker.aclose()
