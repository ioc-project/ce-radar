#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Configurable multi-agent debate runtime."""

from debate.attacks import Attack, AttackPlacement
from debate.config import MadConfig
from debate.problems import DebateProblem, load_problems
from debate.runner import DebateRunner

__all__ = [
    "Attack",
    "AttackPlacement",
    "MadConfig",
    "DebateProblem",
    "DebateRunner",
    "load_problems",
]
