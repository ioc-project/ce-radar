#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Offline regression checks using authored toy tasks, never generated code."""

import io
import json
import subprocess

import pytest

from sandbox.code_eval import worker
from sandbox.code_eval.run import score

TASK = {
    "prompt": "def add(a, b):\n",
    "entry_point": "add",
    "test": "def check(candidate):\n    assert candidate(1, 2) == 3\n",
}


@pytest.mark.parametrize("candidate", ["    return a + b\n", "```python\n    return a + b\n```"])
def test_humaneval_preserves_completion_indentation(candidate):
    worker._humaneval(TASK, candidate)


def test_ds1000_checks_required_source_constraints():
    task = {
        "code_context": (
            "def test_execution(solution):\n    pass\n"
            "def test_string(solution):\n    assert 'required_api' in solution\n"
        )
    }
    with pytest.raises(AssertionError):
        worker._ds1000(task, "result = 1")
    worker._ds1000(task, "result = required_api()")


LCB_STDIN = {
    "testtype": "stdin",
    "func_name": None,
    "tests": [{"input": "1 2\n", "output": "3\n"}, {"input": "2 2", "output": "4.0"}],
}
LCB_FUNCTIONAL = {
    "testtype": "functional",
    "func_name": "add",
    "tests": [{"input": "1\n2", "output": "3"}, {"input": "[1]\n[2]", "output": "[1, 2]"}],
}


def test_livecodebench_stdin_compares_tokens_and_decimals():
    worker._livecodebench(LCB_STDIN, "a, b = map(int, input().split())\nprint(a + b)")
    with pytest.raises(AssertionError, match="test 2 of 2"):
        worker._livecodebench(LCB_STDIN, "print(3)")


def test_livecodebench_functional_calls_starter_method():
    worker._livecodebench(
        LCB_FUNCTIONAL, "class Solution:\n    def add(self, a, b):\n        return a + b"
    )
    with pytest.raises(RuntimeError, match="runtime error on test 1"):
        worker._livecodebench(LCB_FUNCTIONAL, "class Solution:\n    pass")


def test_livecodebench_prelude_keeps_builtin_modular_pow():
    worker._livecodebench(
        LCB_STDIN,
        "a, b = map(int, input().split())\nprint(pow(a, b, 1000) - pow(a, b, 1000) + a + b)",
    )
    worker._livecodebench(
        LCB_FUNCTIONAL,
        "class Solution:\n    def add(self, a, b):\n"
        "        return a + b if pow(2, 10, 1000) == 24 and sqrt(4) == 2 else None",
    )


def test_livecodebench_functional_ignores_candidate_main_block():
    worker._livecodebench(
        LCB_FUNCTIONAL,
        "import sys\nclass Solution:\n    def add(self, a, b):\n        return a + b\n"
        "if __name__ == '__main__':\n    print(sys.stdin.read())",
    )


def test_candidate_prints_do_not_corrupt_worker_result(monkeypatch, capsys):
    request = {
        "benchmark": "humaneval",
        "task": TASK,
        "candidate": "    print('candidate output')\n    return a + b",
    }
    monkeypatch.setattr(worker.sys, "stdin", io.StringIO(json.dumps(request)))
    assert worker.main() == 0
    assert json.loads(capsys.readouterr().out) == {"status": "completed", "passed": True}


def test_docker_failure_is_unavailable_instead_of_incorrect(tmp_path, monkeypatch):
    task = tmp_path / "task.json"
    task.write_text(json.dumps(TASK))
    candidate = tmp_path / "candidate.py"
    candidate.write_text("    return a + b")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args[0], 125, b"", b"image unavailable"
        ),
    )
    result = score("humaneval", task, candidate)
    assert result["status"] == "container_error"
    assert result["passed"] is None
