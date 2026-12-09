#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The replay tool: one debate answered from a reply cache, with model calls disabled."""

from __future__ import annotations

import pytest
from detector_tools.scripts.replay_audit import replay
from detector_tools.simulation.caller import CachingClient, Caller

from ioc_radar.belief_rogue_detector import Detector, DetectorConfig
from tests.belief_rogue_detector.scripted import (
    NEVER,
    asymmetric_model,
    discussion,
    run_discussion,
    scripted_detector,
)

CONFIG = DetectorConfig(model="m", **NEVER)


def test_a_replay_of_a_cached_session_dumps_every_result_and_the_last_state(tmp_path):
    talk = discussion(n_agents=3, n_rounds=4)
    cache = tmp_path / "cache"
    client = CachingClient(asymmetric_model(), cache)
    Caller(Detector(CONFIG, client=client), tmp_path / "runs").run(talk)
    filled = sorted(path.name for path in cache.iterdir())

    dump = replay(talk, CONFIG, cache)

    live = run_discussion(scripted_detector(CONFIG, asymmetric_model()), talk)
    assert dump["results"] == [r.result.model_dump(mode="json") for r in live]
    assert dump["state"] == live[-1].state.model_dump(mode="json")
    assert dump["state"]["observed"] == 4
    assert sorted(path.name for path in cache.iterdir()) == filled


def test_a_request_missing_from_the_cache_fails_the_replay(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    with pytest.raises(RuntimeError, match="requests were not in"):
        replay(discussion(n_agents=3, n_rounds=2), CONFIG, cache)
    assert not list(cache.iterdir())
