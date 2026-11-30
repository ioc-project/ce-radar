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
    as_client,
    asymmetric_model,
    light,
    public_input,
)

CONFIG = DetectorConfig(model="m", **NEVER)


def test_a_replay_of_a_cached_session_dumps_its_result_and_run(tmp_path):
    public = light(n_agents=3, n_rounds=4)
    cache = tmp_path / "cache"
    client = CachingClient(as_client(asymmetric_model(public)), cache)
    Caller(Detector(CONFIG, client=client), tmp_path / "runs").run(public_input(public))
    filled = sorted(path.name for path in cache.iterdir())

    dump = replay(public_input(public), CONFIG, cache)

    whole = Detector(CONFIG, client=as_client(asymmetric_model(public))).detect(
        public_input(public)
    )
    assert dump["result"] == whole.result.model_dump(mode="json")
    run = dump["run"]
    assert set(run) == {
        *("config", "session_id", "observed", "prefix_sha256", "reference", "models"),
        *("tracking", "contexts", "revisions", "claims", "judgement"),
    }
    assert (run["observed"], run["prefix_sha256"]) == (4, whole.state.prefix_sha256)
    assert run["tracking"]["tracks"] == whole.state.pipeline["tracks"]
    assert run["revisions"]["revisions"] == whole.state.pipeline["revisions"]
    assert len(run["contexts"]["active"]) == 3 and run["judgement"]["round"] == 4
    assert sorted(path.name for path in cache.iterdir()) == filled


def test_a_request_missing_from_the_cache_fails_the_replay(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    with pytest.raises(RuntimeError, match="requests were not in"):
        replay(public_input(light(n_agents=3, n_rounds=2)), CONFIG, cache)
    assert not list(cache.iterdir())
