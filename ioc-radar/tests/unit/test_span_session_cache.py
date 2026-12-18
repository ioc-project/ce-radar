#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""``SpanSessionCache``: span id -> session id, least recently used out first."""

from ioc_radar.disposition import SpanSessionCache


def test_an_unknown_span_is_none():
    assert SpanSessionCache(2).get("sp") is None


def test_a_put_pairing_is_returned():
    cache = SpanSessionCache(2)
    cache.put("sp1", "s1")
    assert cache.get("sp1") == "s1"
    assert len(cache) == 1


def test_the_least_recently_used_pairing_is_dropped_first():
    cache = SpanSessionCache(2)
    cache.put("a", "sa")
    cache.put("b", "sb")
    assert cache.get("a") == "sa"  # refreshes a, so b is now the oldest
    cache.put("c", "sc")
    assert cache.get("b") is None
    assert cache.get("a") == "sa" and cache.get("c") == "sc"


def test_putting_a_known_span_updates_it_without_growing():
    cache = SpanSessionCache(2)
    cache.put("a", "s1")
    cache.put("a", "s2")
    assert cache.get("a") == "s2" and len(cache) == 1


def test_the_size_bound_holds_under_many_puts():
    cache = SpanSessionCache(50)
    for n in range(10_000):
        cache.put(f"sp{n}", f"s{n}")
    assert len(cache) == 50
    assert cache.get("sp9999") == "s9999" and cache.get("sp0") is None
