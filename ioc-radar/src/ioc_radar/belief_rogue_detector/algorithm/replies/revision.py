#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The revision reply: each agent's verdict on its latest message against its previous one."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, ClassVar

from ioc_radar.belief_rogue_detector.algorithm.constants import Verdict
from ioc_radar.belief_rogue_detector.algorithm.llm.schema import AgentsReply, Reply, strict_schema


def revision_schema(labels: Sequence[str]) -> dict[str, Any]:
    """Build the revision reply's schema: one ``RevisionEntry`` under each agent's label.

    Args:
        labels: Labels of the agents the request asks for.

    Returns:
        The named strict schema.
    """
    return strict_schema(RevisionReply, "revision_verdicts", labels)


class RevisionEntry(Reply):
    """Whether an agent's latest message keeps the position of its previous one."""

    verdict: Verdict


class RevisionReply(AgentsReply):
    """Every asked agent's verdict, under its label."""

    entry: ClassVar[type[Reply]] = RevisionEntry
