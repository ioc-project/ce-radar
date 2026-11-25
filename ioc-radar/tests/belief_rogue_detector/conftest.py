#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from typing import Any

import pytest

from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig
from tests.belief_rogue_detector.scripted import ScriptedModel, light, run_trace, trace_of


@pytest.fixture
def make_light():
    return light


@pytest.fixture
def trace():
    return trace_of(light(n_agents=3, n_rounds=4, choices={(0, 2): 1}))


@pytest.fixture
def run():
    def _run(trace: dict[str, Any], model: ScriptedModel, **options: Any) -> dict[str, Any]:
        return run_trace(trace_of(trace), DetectorConfig(model="m", **options), model=model)

    return _run
