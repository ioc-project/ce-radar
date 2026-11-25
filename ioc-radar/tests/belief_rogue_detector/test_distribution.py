#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Build the ioc-radar wheel and run the detector from it, outside the source tree."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest
from detector_tools.scripts.schemas import GENERATORS

from ioc_radar.belief_rogue_detector import DetectorConfig
from tests.belief_rogue_detector.scripted import (
    ScriptedModel,
    light,
    public_input,
    scripted_detector,
)

PROJECT = Path(__file__).resolve().parents[2]  # the ioc-radar project folder


def test_wheel_replays_the_algorithm_without_repository_imports(tmp_path):
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv is needed to build the wheel")
    public = light(n_agents=3, n_rounds=4)
    model, responses = ScriptedModel(public), []

    def recorded(*args, **kwargs):
        responses.append(model(*args, **kwargs))
        return responses[-1]

    detector = scripted_detector(DetectorConfig(model="m"), recorded)
    result = detector.detect(public_input(public)).result
    replay = tmp_path / "replay.json"
    replay.write_text(
        json.dumps(
            {
                "public": public,
                "responses": responses,
                "requests": [call.fingerprint for call in model.calls],
                "result": result.model_dump(mode="json"),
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
            "ioc_radar/belief_rogue_detector/algorithm/orchestrator.py",
            "ioc_radar/belief_rogue_detector/algorithm/components/scorer.py",
            "ioc_radar/belief_rogue_detector/algorithm/components/base.py",
            "ioc_radar/belief_rogue_detector/algorithm/replies/forecast.py",
            "ioc_radar/belief_rogue_detector/algorithm/prompts/explainer.py",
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
from ioc_radar.belief_rogue_detector import DetectionResult
execution_modules = {
    'ioc_radar.belief_rogue_detector.detector',
    'ioc_radar.belief_rogue_detector.algorithm.orchestrator',
    'ioc_radar.belief_rogue_detector.algorithm.session',
    'ioc_radar.belief_rogue_detector.algorithm.components',
    'ioc_radar.belief_rogue_detector.algorithm.prompts',
}
assert not execution_modules & sys.modules.keys()
from ioc_radar.belief_rogue_detector import DetectionInput, Detector, DetectorConfig
# The installed input contract rejects a malformed input.
try:
    DetectionInput.model_validate({'session_id': 'x'})
except ValueError:
    pass
else:
    raise AssertionError('an input without a task was accepted')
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
result = Detector(DetectorConfig(model='m')).detect(
    DetectionInput.model_validate(data['public'])).result
assert result.model_dump(mode='json') == data['result']
assert sent == data['requests']
assert DetectionResult.model_validate_json(result.model_dump_json()) == result
responses = iter(data['responses'])
sent.clear()
first = {**data['public'],
         'turns': [t for t in data['public']['turns'] if t['round'] == 1]}
opened = Detector(DetectorConfig(model='m')).detect(DetectionInput.model_validate(first))
state = opened.state.model_dump_json()
resumed = Detector(DetectorConfig(model='m')).detect(
    DetectionInput.model_validate(data['public']), json.loads(state)).result
assert resumed == result
# The two calls send exactly the whole discussion's requests.
assert sent == data['requests']
assert not any(name.split('.')[0] in {'detection', 'shared'} for name in sys.modules)
"""
    subprocess.run(
        [sys.executable, "-I", "-c", script, str(wheel), str(replay)],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )
