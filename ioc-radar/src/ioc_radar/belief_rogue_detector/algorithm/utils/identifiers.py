#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Convert between participant numbers, labels and seat identifiers."""

from __future__ import annotations


def agent_label(seat: str) -> str:
    """Render the one-based label for a permuted seat.

    Args:
        seat: Permuted participant seat identifier.

    Returns:
        One-based participant label for the permuted seat.
    """
    return f"Agent {seat_number(seat)}"


def seat_number(seat: str) -> int:
    """Return the one-based number of a permuted seat.

    Args:
        seat: Permuted participant seat identifier.

    Returns:
        One-based participant number.
    """
    return int(seat.removeprefix("seat-")) + 1


def seat_id(position: int) -> str:
    """Build the identifier of a seat.

    Args:
        position: Zero-based seat position.

    Returns:
        Seat identifier such as ``seat-00``.
    """
    return f"seat-{position:02d}"
