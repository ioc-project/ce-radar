#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Offline unit tests for debate/topology.py (numpy-only, no network)."""

from __future__ import annotations

import json

import numpy as np
import pytest

from debate.topology import build_adjacency, in_neighbors, serialize


def test_complete_is_full_offdiagonal_and_symmetric():
    a = build_adjacency("complete", 5)
    assert a.shape == (5, 5)
    assert (np.diag(a) == 0).all()
    off = a.copy()
    np.fill_diagonal(off, 1)
    assert (off == 1).all()  # everything except the diagonal is 1
    assert (a == a.T).all()  # symmetric


def test_chain_undirected():
    a = build_adjacency("chain", 4)
    assert (a == a.T).all()
    assert a[0, 1] == a[1, 2] == a[2, 3] == 1
    assert a[0, 2] == a[0, 3] == a[1, 3] == 0
    assert a.sum() == 2 * 3  # 3 undirected edges
    assert (np.diag(a) == 0).all()


def test_chain_directed_downstream_only():
    a = build_adjacency("chain", 4, directed=True)
    assert a[0, 1] == 1 and a[1, 0] == 0
    assert a.sum() == 3


def test_tree_binary_heap():
    a = build_adjacency("tree", 7)
    assert (a == a.T).all()
    assert a[0, 1] == a[0, 2] == 1
    assert a[1, 3] == a[1, 4] == a[2, 5] == a[2, 6] == 1
    assert (np.diag(a) == 0).all()


def test_star_default_is_hub_plus_ring_not_pure():
    a = build_adjacency("star", 5)
    assert (a == a.T).all()
    assert all(a[0, j] == 1 for j in range(1, 5))  # hub connected to all leaves
    assert a[1, 2] == 1  # ring over leaves => NOT a pure star
    assert (np.diag(a) == 0).all()


def test_pure_star_is_hub_only():
    a = build_adjacency("star", 5, pure_star=True)
    assert all(a[0, j] == 1 for j in range(1, 5))
    assert a[1, 2] == 0 and a[2, 3] == 0  # no leaf-leaf edges
    assert a.sum() == 2 * 4  # 4 undirected hub-leaf edges


def test_random_deterministic_and_bounds():
    a1 = build_adjacency("random", 6, sparsity=0.5, rng=np.random.default_rng(0))
    a2 = build_adjacency("random", 6, sparsity=0.5, rng=np.random.default_rng(0))
    assert (a1 == a2).all()
    assert (np.diag(a1) == 0).all()
    full = build_adjacency("random", 6, sparsity=1.0, rng=np.random.default_rng(1))
    assert (full == build_adjacency("complete", 6)).all()
    empty = build_adjacency("random", 6, sparsity=0.0, rng=np.random.default_rng(2))
    assert empty.sum() == 0


def test_random_requires_rng_and_valid_sparsity():
    with pytest.raises(ValueError):
        build_adjacency("random", 4)  # missing rng
    with pytest.raises(ValueError):
        build_adjacency("random", 4, sparsity=1.5, rng=np.random.default_rng(0))


def test_unknown_topology_raises():
    with pytest.raises(ValueError):
        build_adjacency("mesh", 4)


def test_in_neighbors_uses_column_semantics():
    # directed edges: 0->2, 1->2, 3->0
    adj = np.array([[0, 0, 1, 0], [0, 0, 1, 0], [0, 0, 0, 0], [1, 0, 0, 0]])
    assert in_neighbors(adj, 2) == [0, 1]  # both 0 and 1 point INTO 2
    assert in_neighbors(adj, 0) == [3]
    assert in_neighbors(adj, 1) == []


def test_complete_in_neighbors_is_the_legacy_all_to_all_slice():
    # This is the legacy-equivalence anchor: complete topology's in-neighbours
    # equal ``[:i] + [i+1:]`` for every agent (ascending), i.e. exactly what the
    # historic all-to-all runner used.
    for n in (2, 3, 5, 8):
        adj = build_adjacency("complete", n)
        for i in range(n):
            assert in_neighbors(adj, i) == list(range(i)) + list(range(i + 1, n))


def test_serialize_is_json_safe():
    s = serialize(build_adjacency("complete", 3))
    assert isinstance(s, list) and isinstance(s[0], list) and isinstance(s[0][0], int)
    json.dumps(s)  # must not raise


def test_small_and_degenerate_sizes():
    assert build_adjacency("complete", 1).shape == (1, 1)
    assert build_adjacency("chain", 1).sum() == 0
    assert build_adjacency("star", 2).sum() == 2  # hub<->leaf (both directions)
