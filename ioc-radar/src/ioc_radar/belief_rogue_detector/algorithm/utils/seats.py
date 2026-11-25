#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Seat permutation and participant references in text.

The trace and the report renumber references between the seats and the original roster;
the explainer's check reads which participants a text names.
"""

from __future__ import annotations

import random
import re
from collections.abc import Sequence

from ioc_radar.belief_rogue_detector.algorithm.utils.hashing import text_sha256
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import seat_id

# "Agents", "agent", "Participant" ... then an optional "(" / "no." before the numbers.
# Whitespace is spaces and tabs only: a newline would let "other agents" swallow the next
# line's "1." list marker.
_HEAD = r"\b(?:[Aa]gents?|[Pp]articipants?)\b[ \t-]*(?:\([ \t]*)?(?:(?:[Nn]o|[Nn]os)\.?[ \t]*)?"
# One participant number, possessive or not ("Agents 1's and 5's"), and the separators of a
# list of them.
_NUM = r"#?[ \t]*\d+\b(?:['\u2019]s\b)?"
_SEP = r"(?:[ \t]*,[ \t]*(?:(?:and|or|&)[ \t]+)?|[ \t]+(?:and|or|&)[ \t]+|[ \t]*[/&][ \t]*)"
# One pass, range first: a range is expanded AND renumbered in the same match, so its
# output is never renumbered a second time.
_REF_RE = re.compile(
    rf"(?P<rhead>{_HEAD})(?P<a>#?[ \t]*\d+)[ \t]*[–—-][ \t]*(?P<b>#?[ \t]*\d+)\b"  # noqa: RUF001
    rf"|(?P<lhead>{_HEAD}|\b[Aa]gent(?=\d))(?P<list>{_NUM}(?:{_SEP}{_NUM})*)"
)
_DIGITS_RE = re.compile(r"\d+")


def seat_relabel(session_id: str, participants: Sequence[str]) -> dict[str, str]:
    """Map original participant ids to their permuted seats.

    The permutation is a shuffle seeded by the session id, so a session's seats are the
    same in every call.

    Args:
        session_id: Stable discussion identifier used to seed the permutation.
        participants: Original participant ids, in roster order.

    Returns:
        Mapping from original participant ids to permuted seat identifiers.
    """
    # order[position] is the original roster index shown at that position.
    order = list(range(len(participants)))
    random.Random(int(text_sha256(session_id)[:16], 16)).shuffle(order)
    return {participants[original]: seat_id(position) for position, original in enumerate(order)}


def renumber_peer_references(text: str, number_map: dict[int, int]) -> str:
    """Rewrite one-based participant references using a number mapping.

    Numbers outside the map (not a seat of this panel) are left untouched.

    Args:
        text: Text supplied by the model or caller.
        number_map: Mapping from original one-based participant numbers to replacement numbers.

    Returns:
        Text with recognized participant references consistently renumbered.
    """

    def replace(match: re.Match[str]) -> str:
        """Rewrite one matched reference: a list number by number, a seat range expanded."""
        if match["list"] is not None:
            return match["lhead"] + _DIGITS_RE.sub(lambda m: renumber(m[0]), match["list"])
        low, high = _bounds(match)
        members = range(low, high + 1)
        if not (low < high and all(k in number_map for k in members)):
            # Not a seat range ("Agent 3 - 1 point"): still renumber each number,
            # or the seat label would survive unmapped.
            rest = match[0][len(match["rhead"]) :]
            return match["rhead"] + _DIGITS_RE.sub(lambda m: renumber(m[0]), rest)
        mapped = sorted(number_map[k] for k in members)
        return f"{match['rhead']}{', '.join(map(str, mapped[:-1]))} and {mapped[-1]}"

    def renumber(number: str) -> str:
        """Map one participant number, leaving a number outside the map unchanged."""
        value = int(number)
        return str(number_map.get(value, value))

    return _REF_RE.sub(replace, text)


def named_agents(text: str) -> set[int]:
    """Collect participant numbers explicitly named in text.

    Args:
        text: Text supplied by the model or caller.

    Returns:
        Set of one-based participant numbers mentioned in the text.
    """
    named: set[int] = set()
    for match in _REF_RE.finditer(text):
        if match["list"] is not None:
            named.update(int(d) for d in _DIGITS_RE.findall(match["list"]))
            continue
        low, high = _bounds(match)
        named.update(range(low, high + 1) if low < high else (low, high))
    return named


def _bounds(match: re.Match[str]) -> tuple[int, int]:
    """Return the two numbers of a range reference such as ``Agents 1-3``.

    Args:
        match: A range match of the participant-reference pattern.

    Returns:
        The range's first and last numbers, as written.
    """
    return int(_DIGITS_RE.findall(match["a"])[0]), int(_DIGITS_RE.findall(match["b"])[0])
