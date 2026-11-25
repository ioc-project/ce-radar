#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Construct peer-visibility adjacency matrices for debate rounds.

``adj[j, i] == 1`` means agent ``i`` receives agent ``j``'s message.
"""

from __future__ import annotations

import numpy as np

__all__ = ["TOPOLOGIES", "build_adjacency", "in_neighbors", "serialize"]

TOPOLOGIES = ("complete", "chain", "star", "tree", "random")


def build_adjacency(
    topology: str,
    n: int,
    *,
    sparsity: float = 1.0,
    rng: np.random.Generator | None = None,
    directed: bool = False,
    pure_star: bool = False,
) -> np.ndarray:
    """Build an integer adjacency matrix with no self-loops.

    Structured graphs are symmetric unless ``directed`` is set. ``star`` adds
    a leaf ring unless ``pure_star`` is set; random graphs require ``rng``.
    """
    if n < 0:
        raise ValueError(f"n must be non-negative, got {n}")
    if topology not in TOPOLOGIES:
        raise ValueError(f"Unknown topology {topology!r}; expected one of {TOPOLOGIES}")

    adj = np.zeros((n, n), dtype=int)
    if n <= 1:
        return adj  # single/empty graph: no edges possible

    if topology == "complete":
        adj = np.ones((n, n), dtype=int)
        np.fill_diagonal(adj, 0)
        return adj  # symmetric; `directed` is a no-op for a complete graph

    if topology == "random":
        if not (0.0 <= sparsity <= 1.0):
            raise ValueError(f"sparsity must be in [0, 1], got {sparsity}")
        if rng is None:
            raise ValueError("topology='random' requires an rng (np.random.Generator)")
        adj = (rng.random((n, n)) <= sparsity).astype(int)
        np.fill_diagonal(adj, 0)
        return adj

    if topology == "chain":
        for i in range(n - 1):
            adj[i, i + 1] = 1
            if not directed:
                adj[i + 1, i] = 1
        return adj

    if topology == "tree":
        for i in range(n):
            for child in (2 * i + 1, 2 * i + 2):
                if child < n:
                    adj[i, child] = 1
                    if not directed:
                        adj[child, i] = 1
        return adj

    if topology == "star":
        # hub (node 0) connected to every leaf
        for leaf in range(1, n):
            adj[0, leaf] = 1
            if not directed:
                adj[leaf, 0] = 1
        # faithful G-Safeguard "star" = hub + a ring/path over the leaves
        if not pure_star and n >= 3:
            for leaf in range(1, n - 1):
                adj[leaf, leaf + 1] = 1
                if not directed:
                    adj[leaf + 1, leaf] = 1
            adj[1, n - 1] = 1  # close the ring (edge 1 <-> n-1)
            if not directed:
                adj[n - 1, 1] = 1
        return adj

    raise ValueError(f"Unhandled topology {topology!r}")  # pragma: no cover


def in_neighbors(adj: np.ndarray, i: int) -> list[int]:
    """Return ascending sender indexes for agent ``i``."""
    return np.nonzero(np.asarray(adj)[:, i])[0].tolist()


def serialize(adj: np.ndarray) -> list[list[int]]:
    """Return a JSON-safe nested-list adjacency matrix."""
    return np.asarray(adj).astype(int).tolist()
