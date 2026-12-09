#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import pytest
from detector_tools.discussion import Discussion

from tests.belief_rogue_detector.scripted import discussion


@pytest.fixture
def talk() -> Discussion:
    """A four-round discussion of three agents."""
    return discussion(n_agents=3, n_rounds=4)
