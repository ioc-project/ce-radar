#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Commit and restore an agent's triplet: its three account contexts, made active together.

A committed triplet comes from ``RecordChecker``, which binds each version to its agent,
account and prefix and descends it from the active version it replaces. A restored triplet
comes from the caller's state: every version must be bound to its agent, account and prefix
again, and its content hash must match.
"""

from __future__ import annotations

from collections.abc import Mapping

from ioc_radar.belief_rogue_detector.algorithm.constants import HYPOTHESES, Hypothesis
from ioc_radar.belief_rogue_detector.algorithm.models import (
    Context,
    ContextBank,
    ContextVersion,
    Trace,
)
from ioc_radar.belief_rogue_detector.algorithm.utils.hashing import content_sha256
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import agent_label, context_id


class Lineage:
    """Commit and restore the triplets of one context bank."""

    def __init__(self, bank: ContextBank) -> None:
        """Bind the context bank whose active triplets are advanced.

        Args:
            bank: The session's context bank.
        """
        self._bank = bank

    def commit(self, triplet: Mapping[Hypothesis, ContextVersion]) -> None:
        """Make one agent's three new versions active together.

        Args:
            triplet: One participant's validated HONEST, INFLUENCED, and MANIPULATOR contexts.

        Raises:
            ValueError: The triplet does not hold exactly the three accounts.
        """
        if set(triplet) != set(HYPOTHESES):
            raise ValueError("a context triplet needs exactly the three hypotheses")
        seat = triplet[HYPOTHESES[0]].seat
        self._bank.active[seat] = {h: triplet[h] for h in HYPOTHESES}

    def restore(self, triplet: Mapping[Hypothesis, Context], *, view: Trace) -> None:
        """Make one agent's saved triplet active again, as prepared from ``view``.

        The saved state keeps only the active triplets, so their parents are gone; their
        lineage was built when they were committed. The bindings are checked again.

        Args:
            triplet: One participant's saved HONEST, INFLUENCED, and MANIPULATOR contexts.
            view: Discussion prefix through the triplet's cutoff.

        Raises:
            ValueError: The triplet is incomplete, mixes agents or cutoffs, is not bound to
                its agent, account and prefix, or is the agent's second.
        """
        seat, versions = self._check_triplet(triplet, view)
        if seat in self._bank.active:
            raise ValueError(f"{agent_label(seat)} has two context triplets")
        self._bank.active[seat] = dict(zip(HYPOTHESES, versions, strict=True))

    @classmethod
    def _check_triplet(
        cls, triplet: Mapping[Hypothesis, Context], view: Trace
    ) -> tuple[str, list[Context]]:
        """Check that ``triplet`` is one agent's three accounts, each bound to ``view``.

        Args:
            triplet: The versions by account.
            view: Discussion prefix through the triplet's cutoff.

        Returns:
            The agent's seat and its versions in ``HYPOTHESES`` order.

        Raises:
            ValueError: The triplet is incomplete, mixes agents or cutoffs, or a version is
                filed under another account or not bound to ``view``.
        """
        if set(triplet) != set(HYPOTHESES):
            raise ValueError("a context triplet needs exactly the three hypotheses")
        versions = [triplet[h] for h in HYPOTHESES]
        seats = {v.seat for v in versions}
        if len(seats) != 1 or {v.cutoff for v in versions} != {view.n_rounds}:
            raise ValueError("a context triplet covers one agent at the view's checkpoint")
        prefix = view.source_sha256()
        for hypothesis, version in zip(HYPOTHESES, versions, strict=True):
            if version.hypothesis != hypothesis:
                raise ValueError(f"{version.context_id} is filed under {hypothesis}")
            cls._check_bindings(version, view, prefix)
        return seats.pop(), versions

    @staticmethod
    def _check_bindings(version: Context, view: Trace, prefix: str) -> None:
        """Check that a version's ids, anchor and hash belong to it and to the prefix.

        Args:
            version: The version to check.
            view: Discussion prefix the version was prepared from.
            prefix: ``view``'s fingerprint.

        Raises:
            ValueError: An id, the durable state, the anchor or the content hash does not
                match the version, or the snapshot is anchored to another message or prefix.
        """
        seat, hypothesis, cutoff = version.seat, version.hypothesis, version.cutoff
        anchor, durable = version.snapshot.anchor, version.durable
        if version.context_id != context_id(seat, hypothesis, cutoff):
            raise ValueError(
                f"{version.context_id} is not the id of its agent, account and cutoff"
            )
        if (durable.seat, durable.hypothesis) != (seat, hypothesis):
            raise ValueError(f"{version.context_id} carries another context's durable state")
        if (anchor.seat, anchor.hypothesis, anchor.cutoff, anchor.durable_id) != (
            seat,
            hypothesis,
            cutoff,
            durable.durable_id,
        ):
            raise ValueError(
                f"{version.context_id}: the snapshot anchor does not match its version"
            )
        if anchor.message != view.latest_message(seat):
            raise ValueError(
                f"{version.context_id}: the snapshot is not anchored to the latest message"
            )
        if anchor.prefix_sha256 != prefix:
            raise ValueError(
                f"{version.context_id}: the snapshot was prepared from another prefix"
            )
        if version.content_sha256 != content_sha256(version.content()):
            raise ValueError(f"{version.context_id}: the content hash does not match its content")
