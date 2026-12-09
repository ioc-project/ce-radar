#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Validate earlier peer exchanges named in an explanation reply."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ioc_radar.belief_rogue_detector.algorithm.llm.schema import Reply, validate_reply
from ioc_radar.belief_rogue_detector.algorithm.streaming.models import (
    AgentNumber,
    Claim,
    ExplanationPeer,
    KeyRound,
    Source,
)
from ioc_radar.belief_rogue_detector.contracts.result import Reaction


class PeerAttribution(Reply):
    """A claim and response for the current key round of one agent."""

    agent: AgentNumber
    peer_ref: Source | None
    reaction: Reaction | None


class PeerEvidence:
    """Bind the explanation's optional citations to earlier claims and current key rounds."""

    def __init__(self, targets: Mapping[int, KeyRound], claims: Mapping[str, Claim]) -> None:
        """Find the key rounds with at least one eligible earlier peer claim."""
        self._keys = {
            index: item
            for index, item in targets.items()
            if any(not source.startswith(f"agent-{index}-") for source in claims)
        }
        self._claims = claims

    def payload(self) -> dict[str, Any]:
        """Show the candidate agents and prior claims in the regular explainer request."""
        return {
            "agents": sorted(self._keys),
            "earlier_claims": (
                [claim.model_dump() for claim in self._claims.values()] if self._keys else []
            ),
        }

    def accept(self, raw: Any, problems: list[str]) -> None:
        """Retain valid citations and append invalid entries to the normal retry feedback."""
        rows: dict[int, list[Any]] = {}
        if isinstance(raw, list):
            for entry in raw:
                index = entry.get("agent") if isinstance(entry, dict) else None
                if type(index) is int and index in self._keys:
                    rows.setdefault(index, []).append(entry)

        for index, item in self._keys.items():
            if item.explanation_peer is not None:
                continue
            matches = rows.get(index, [])
            if len(matches) != 1:
                problems.append(f"Agent {index} peer attribution: give exactly one entry")
                continue
            choice, error = validate_reply(PeerAttribution, matches[0])
            if choice is None:
                problems.append(f"Agent {index} peer attribution: {error}")
                continue
            if choice.peer_ref is None and choice.reaction is None:
                continue
            claim = self._claims.get(choice.peer_ref) if choice.peer_ref is not None else None
            if (
                claim is None
                or claim.source.startswith(f"agent-{index}-")
                or choice.reaction is None
            ):
                problems.append(
                    f"Agent {index} peer attribution: cite a supplied earlier claim by another "
                    "agent with its reaction, or give null for both"
                )
                continue
            item.explanation_peer = ExplanationPeer(claim=claim, reaction=choice.reaction)
