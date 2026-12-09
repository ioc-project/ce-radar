#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Build the ioc-radar wheel and run the detector from it, outside the source tree."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest
from detector_tools.scripts.schemas import GENERATORS

from ioc_radar.belief_rogue_detector import Detector, DetectorConfig, LLMSettings
from ioc_radar.belief_rogue_detector.algorithm.llm.client import LLMClient
from ioc_radar.belief_rogue_detector.algorithm.utils.hashing import content_sha256
from ioc_radar.belief_rogue_detector.contracts.client import REASONING_EFFORT
from tests.belief_rogue_detector.scripted import ScriptedModel, discussion

PROJECT = Path(__file__).resolve().parents[2]  # the ioc-radar project folder


class Recorder(LLMClient):
    """The detector's client with its network step answered by a scripted model, recorded."""

    def __init__(self, model: ScriptedModel) -> None:
        super().__init__(LLMSettings(max_attempts=1))
        self.model = model
        self.responses: list[str] = []
        self.sent: list[str] = []

    def _complete(self, body: dict[str, Any]) -> str:
        schema = body["response_format"]["json_schema"] if "response_format" in body else None
        payload = {
            "model": body["model"],
            "max_tokens": body["max_completion_tokens"],
            "reasoning_effort": REASONING_EFFORT,
            "messages": body["messages"],
        }
        if schema is not None:
            payload["response_schema"] = schema
        self.sent.append(content_sha256(payload))
        reply = self.model.send(
            body["messages"],
            body["model"],
            max_tokens=payload["max_tokens"],
            response_schema=schema,
        )
        self.responses.append(reply)
        return reply


def test_wheel_replays_the_algorithm_without_repository_imports(tmp_path):
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv is needed to build the wheel")
    talk = discussion(n_agents=3, n_rounds=4)
    recorder = Recorder(ScriptedModel())
    detector = Detector(DetectorConfig(model="m"), client=recorder)
    state, results = None, []
    for number in range(1, 5):
        response = detector.detect(talk.round(number), state)
        state = response.state
        results.append(response.result.model_dump(mode="json"))
    replay = tmp_path / "replay.json"
    replay.write_text(
        json.dumps(
            {
                "rounds": [json.loads(talk.round(n).model_dump_json()) for n in range(1, 5)],
                "responses": recorder.responses,
                "requests": recorder.sent,
                "results": results,
                "state": state.model_dump(mode="json"),
            }
        )
    )
    subprocess.run(
        [uv, "build", "--wheel", "--out-dir", str(tmp_path), str(PROJECT)],
        check=True,
        capture_output=True,
        text=True,
    )
    (wheel,) = tmp_path.glob("*.whl")
    with ZipFile(wheel) as package:
        modules = [name for name in package.namelist() if name.endswith(".py")]
        assert modules, "the wheel contains no modules"
        assert not any(name.startswith("belief_rogue_detector/") for name in modules), (
            "the old top-level package must not ship"
        )
        for required in (
            "ioc_radar/belief_rogue_detector/detector.py",
            "ioc_radar/belief_rogue_detector/contracts/client.py",
            "ioc_radar/belief_rogue_detector/algorithm/llm/client.py",
            "ioc_radar/belief_rogue_detector/algorithm/streaming/runner.py",
            "ioc_radar/belief_rogue_detector/algorithm/streaming/stages.py",
            "ioc_radar/belief_rogue_detector/algorithm/components/base.py",
            "ioc_radar/belief_rogue_detector/algorithm/replies/forecast.py",
            "ioc_radar/belief_rogue_detector/algorithm/utils/scoring.py",
        ):
            assert required in modules
        for schema in GENERATORS:
            assert (
                f"ioc_radar/belief_rogue_detector/contracts/schemas/{schema.name}"
                in package.namelist()
            )
    script = """
import importlib.abc
import json
import site
import sys

# Retain installed dependencies while excluding the current working directory.
sys.path.append(site.getusersitepackages())

class NoRepository(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'detection', 'shared'}:
            raise AssertionError(f'repository dependency: {fullname}')

# An editable install's finder would resolve the package to the repository, not the wheel.
sys.meta_path[:] = [f for f in sys.meta_path if 'editable' not in type(f).__module__]
sys.meta_path.insert(0, NoRepository())
sys.path.insert(0, sys.argv[1])
import ioc_radar.belief_rogue_detector as package
assert package.__file__.startswith(sys.argv[1]), package.__file__
execution_modules = {
    'ioc_radar.belief_rogue_detector.detector',
    'ioc_radar.belief_rogue_detector.algorithm.streaming.runner',
    'ioc_radar.belief_rogue_detector.algorithm.components',
    'ioc_radar.belief_rogue_detector.algorithm.prompts',
}
assert not execution_modules & sys.modules.keys()
from ioc_radar.belief_rogue_detector import DetectionResult, Detector, DetectorConfig, RoundInput
# The installed input contract rejects a malformed round.
try:
    RoundInput.model_validate({'session_id': 'x'})
except ValueError:
    pass
else:
    raise AssertionError('a round without turns was accepted')
with open(sys.argv[2]) as handle:
    data = json.load(handle)
responses = iter(data['responses'])
# The installed client, with only its network step answered from the recorded replies.
import ioc_radar.belief_rogue_detector.detector as detector_module
from ioc_radar.belief_rogue_detector import LLMSettings
from ioc_radar.belief_rogue_detector.algorithm.llm.client import LLMClient
from ioc_radar.belief_rogue_detector.algorithm.utils.hashing import content_sha256
from ioc_radar.belief_rogue_detector.contracts.client import REASONING_EFFORT
sent = []
class Replies(LLMClient):
    def _complete(self, body):
        payload = {'model': body['model'], 'max_tokens': body['max_completion_tokens'],
                   'reasoning_effort': REASONING_EFFORT, 'messages': body['messages']}
        if 'response_format' in body:
            payload['response_schema'] = body['response_format']['json_schema']
        sent.append(content_sha256(payload))
        return next(responses, '')
detector_module.LLMClient = lambda settings: Replies(LLMSettings(max_attempts=1))
detector = Detector(DetectorConfig(model='m'))
state, results = None, []
for number, round_input in enumerate(data['rounds'], start=1):
    response = detector.detect(RoundInput.model_validate(round_input), state)
    state = response.state
    results.append(response.result.model_dump(mode='json'))
    checked = DetectionResult.model_validate_json(response.result.model_dump_json())
    assert checked == response.result
assert results == data['results']
assert state.model_dump(mode='json') == data['state']
assert sent == data['requests']
# A restart from the stored JSON state continues with the same results.
assert sent[-1] == data['requests'][-1]
sent.clear()
responses = iter([])
again = Detector(DetectorConfig(model='m')).detect(
    RoundInput.model_validate(data['rounds'][-1]), json.loads(state.model_dump_json()))
assert again.result.model_dump(mode='json') == data['results'][-1]
assert sent == []  # the last round again needs no model call
assert not any(name.split('.')[0] in {'detection', 'shared'} for name in sys.modules)
"""
    subprocess.run(
        [sys.executable, "-I", "-c", script, str(wheel), str(replay)],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )
