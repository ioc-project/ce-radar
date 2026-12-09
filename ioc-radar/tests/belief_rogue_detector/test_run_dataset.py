#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The dataset runner: request counts, one-arm runs, the summary and the status."""

from __future__ import annotations

import json

import pytest
from detector_tools.simulation.run_dataset import (
    Run,
    RunConfig,
    only_arm,
    requests_per_debate,
    run,
    status,
    write_summary,
)

from ioc_radar.belief_rogue_detector import Detector, DetectorConfig
from tests.belief_rogue_detector.scripted import (
    asymmetric_model,
    discussion,
    run_discussion,
    scripted_detector,
)


@pytest.mark.parametrize(
    "settings",
    [{}, {"judge": False}, {"forecast_samples": 3}, {"judge": False, "forecast_samples": 2}],
)
def test_the_request_count_matches_the_requests_a_debate_makes(settings):
    talk = discussion(n_agents=3, n_rounds=4)
    config = DetectorConfig(model="m", **settings)
    model = asymmetric_model()
    run_discussion(scripted_detector(config, model), talk)
    # The scripted explanation is rejected, so each judged round asks for one correction too;
    # the count excludes corrections.
    corrections = sum(1 for name, _ in model.calls if name == "streaming_explanation")
    judged = 3 if config.judge else 0
    assert requests_per_debate(config, 4) == len(model.calls) - (corrections - judged)


def test_a_one_arm_run_keeps_every_arm_in_the_summary_and_the_status(tmp_path, monkeypatch):
    request = discussion(n_agents=3, n_rounds=3)
    detector_file = tmp_path / "gpt56luna.json"
    detector_file.write_text(
        DetectorConfig(model="m", judge=False).model_dump_json(), encoding="utf-8"
    )
    config = RunConfig(
        name="unit",
        data_dir=str(tmp_path / "data"),
        datasets={"hiddenbench": ["single", "multi"]},
        runs=[Run(detector=str(detector_file))],
        out=str(tmp_path / "out"),
        workers=2,
    )
    inputs = tmp_path / "out" / "inputs" / "hiddenbench" / "single"
    inputs.mkdir(parents=True)
    (inputs / "q0001.json").write_text(request.model_dump_json(), encoding="utf-8")
    model = asymmetric_model()
    monkeypatch.setattr(Detector, "default_client", staticmethod(lambda settings=None: model))
    with pytest.raises(ValueError, match="not an arm"):
        only_arm(config, "hiddenbench/other")
    narrowed = only_arm(config, "hiddenbench/single")
    detector_run = config.runs[0]
    assert run(narrowed, detector_run, {("hiddenbench", "single"): [request]}, None) == {}

    earlier = tmp_path / "out" / "online" / "gpt56luna" / "hiddenbench" / "multi"
    earlier.mkdir(parents=True)
    (earlier / "results.jsonl").write_text(json.dumps({"trace_id": "q0002"}) + "\n")
    summary = write_summary(config, detector_run)
    rows = [json.loads(line) for line in summary.read_text().splitlines()]
    assert [(row["arm"], row.get("round")) for row in rows] == [
        ("single", 1),
        ("single", 2),
        ("single", 3),
        ("multi", None),
    ]

    report = status(config)
    assert "hiddenbench/single         1/1 done" in report
    assert "hiddenbench/multi          0/0 done" in report
    expected = requests_per_debate(DetectorConfig(model="m", judge=False), 3)
    assert len(model.calls) == expected
    assert f"model replies: {expected} of about {expected} (100%)" in report
