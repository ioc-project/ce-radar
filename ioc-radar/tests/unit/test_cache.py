#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig
from ioc_radar.belief_rogue_detector.contracts.state import StreamingState
from ioc_radar.detection.cache import StateCache, state_size


def entry(name: str) -> str:
    return f"state-{name}"


def test_a_miss_returns_none():
    assert StateCache(100).get("s1") is None


def test_put_then_get_returns_the_state_and_tracks_bytes():
    cache = StateCache(100)
    cache.put("s1", entry("1"), 10)
    assert cache.get("s1") == entry("1")
    assert (cache.bytes, cache.entries) == (10, 1)


def test_eviction_removes_least_recently_used_until_within_the_limit():
    cache = StateCache(25)
    cache.put("a", entry("a"), 10)
    cache.put("b", entry("b"), 10)
    cache.put("c", entry("c"), 10)  # 30 > 25: evict a
    assert cache.get("a") is None
    assert cache.get("b") and cache.get("c")
    assert (cache.bytes, cache.entries, cache.evictions) == (20, 2, 1)


def test_get_refreshes_recency():
    cache = StateCache(25)
    cache.put("a", entry("a"), 10)
    cache.put("b", entry("b"), 10)
    assert cache.get("a")  # a is now the most recent
    cache.put("c", entry("c"), 10)  # evicts b
    assert cache.get("b") is None
    assert cache.get("a") and cache.get("c")


def test_put_refreshes_recency():
    cache = StateCache(25)
    cache.put("a", entry("a"), 10)
    cache.put("b", entry("b"), 10)
    cache.put("a", entry("a2"), 10)
    cache.put("c", entry("c"), 10)  # evicts b
    assert cache.get("b") is None
    assert cache.get("a") == entry("a2")


def test_several_entries_are_evicted_when_one_large_state_arrives():
    cache = StateCache(30)
    for name in "abc":
        cache.put(name, entry(name), 10)
    cache.put("d", entry("d"), 25)
    assert [cache.get(n) for n in "abc"] == [None, None, None]
    assert cache.get("d")
    assert (cache.bytes, cache.evictions) == (25, 3)


def test_replacing_an_entry_adjusts_the_total_and_may_evict_others():
    cache = StateCache(30)
    cache.put("a", entry("a"), 10)
    cache.put("b", entry("b"), 10)
    cache.put("a", entry("a2"), 25)  # grew: 25 + 10 > 30, so b goes
    assert cache.get("b") is None
    assert (cache.bytes, cache.entries) == (25, 1)


def test_a_state_larger_than_the_limit_is_not_stored_and_evicts_nothing():
    cache = StateCache(30)
    cache.put("a", entry("a"), 10)
    cache.put("big", entry("big"), 31)
    assert cache.get("big") is None
    assert cache.get("a") == entry("a")
    assert (cache.bytes, cache.entries, cache.evictions) == (10, 1, 0)


def test_an_oversized_state_removes_the_stale_entry_of_its_key():
    cache = StateCache(30)
    cache.put("a", entry("a"), 10)
    cache.put("a", entry("a2"), 31)
    assert cache.get("a") is None
    assert (cache.bytes, cache.entries) == (0, 0)


def test_the_total_never_exceeds_the_limit():
    cache = StateCache(50)
    for i in range(100):
        cache.put(f"s{i % 7}", entry(str(i)), 5 + i % 9)
        assert cache.bytes <= 50


def test_state_size_is_the_byte_length_of_the_json():
    state = StreamingState(
        session_id="s",
        observed=1,
        config=DetectorConfig(model="m"),
        fingerprint="f",
        round_sha256="0" * 64,
        memory={"note": "é"},
    )
    assert state_size(state) == len(state.model_dump_json().encode())


def test_debug_log_names_hits_misses_and_evictions(caplog):
    import logging

    cache = StateCache(10)
    with caplog.at_level(logging.DEBUG):
        assert cache.get("a") is None
        cache.put("a", object(), 6)
        cache.get("a")
        cache.put("b", object(), 6)
    assert "State cache miss: session='a'" in caplog.text
    assert "State cache hit: session='a'" in caplog.text
    assert "State evicted: session='a' bytes=6" in caplog.text
