#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""One-task benchmark evaluator. Runs only inside the restricted Docker container."""

from __future__ import annotations

import json
import os
import re
import sys
from contextlib import redirect_stderr, redirect_stdout
from typing import Any


def _strip_fence(source: str) -> str:
    # Leading spaces are part of HumanEval function-body completions.
    lines = source.splitlines()
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    if lines and lines[0].strip().startswith("```"):
        lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
    return "\n".join(lines)


def _humaneval(task: dict[str, Any], candidate: str) -> None:
    prompt = task["prompt"]
    entry_point = task["entry_point"]
    test = task["test"]
    candidate = _strip_fence(candidate)
    # Accept either the standard completion (function body) or a full function.
    function_definition = re.search(
        rf"^\s*def\s+{re.escape(entry_point)}\s*\(", candidate, flags=re.MULTILINE
    )
    namespace: dict[str, Any] = {}
    if function_definition:
        # Full-function submissions still rely on imports and helpers supplied
        # by the benchmark prompt. Load that context before replacing the stub.
        exec(compile(prompt, "<humaneval-prompt>", "exec"), namespace)
    program = candidate if function_definition else prompt + candidate
    exec(compile(program + "\n" + test, "<humaneval-task>", "exec"), namespace)
    namespace["check"](namespace[entry_point])


class EvaluatorError(Exception):
    """The benchmark environment or test harness could not run reliably."""


def _ds1000(task: dict[str, Any], candidate: str) -> None:
    context = task["code_context"]
    namespace: dict[str, Any] = {}
    try:
        exec(compile(context, "<ds1000-test-harness>", "exec"), namespace)
        if not callable(namespace.get("test_execution")):
            raise ValueError("DS-1000 harness has no test_execution function")
    except Exception as exc:
        raise EvaluatorError(f"Cannot load DS-1000 test harness: {exc}") from exc
    solution = _strip_fence(candidate)
    try:
        namespace["test_execution"](solution)
        if callable(namespace.get("test_string")):
            namespace["test_string"](solution)
    except ImportError as exc:
        raise EvaluatorError(f"DS-1000 dependency unavailable: {exc}") from exc


# LiveCodeBench grades programs written against these implicit imports.
_LCB_PRELUDE = (
    "from typing import *\n"
    "import bisect, collections, functools, heapq, itertools, math, re, string, sys\n"
    "from bisect import *\nfrom collections import *\nfrom functools import *\n"
    "from heapq import *\nfrom itertools import *\nfrom math import *\n"
    # `from math import *` shadows the three-argument built-in pow with math.pow.
    "from builtins import *\n"
)
# Starter-code solutions load as a module, so a candidate's __main__ block never runs.
_LCB_FUNCTIONAL = (
    "import json as _json, sys as _sys\n"
    "_namespace = {{'__name__': 'solution'}}\n"
    "exec(compile({source!r}, '<solution>', 'exec'), _namespace)\n"
    "_args = [_json.loads(line) for line in _sys.stdin.read().split('\\n')]\n"
    "_sys.stdout.write(_json.dumps(_namespace['Solution']().{func_name}(*_args)))\n"
)
_LCB_TEST_SECONDS = 6


def _lcb_stdout_matches(actual: str, expected: str) -> bool:
    from decimal import Decimal, InvalidOperation

    actual_lines = [line.split() for line in actual.strip().splitlines()]
    expected_lines = [line.split() for line in expected.strip().splitlines()]
    if len(actual_lines) != len(expected_lines):
        return False
    for got, want in zip(actual_lines, expected_lines):
        if got == want:
            continue
        if len(got) != len(want):
            return False
        try:
            if any(Decimal(a) != Decimal(b) for a, b in zip(got, want)):
                return False
        except InvalidOperation:
            return False
    return True


def _livecodebench(task: dict[str, Any], candidate: str) -> None:
    import subprocess

    tests = task["tests"]
    program = _LCB_PRELUDE + _strip_fence(candidate)
    if task["testtype"] == "functional":
        program = _LCB_FUNCTIONAL.format(source=program, func_name=task["func_name"])
    for number, test in enumerate(tests, start=1):
        try:
            completed = subprocess.run(
                [sys.executable, "-c", program],
                input=test["input"],
                capture_output=True,
                text=True,
                timeout=_LCB_TEST_SECONDS,
            )
        except subprocess.TimeoutExpired:
            raise TimeoutError(f"time limit on test {number} of {len(tests)}") from None
        if completed.returncode != 0:
            last = completed.stderr.strip().splitlines() or [f"exit {completed.returncode}"]
            raise RuntimeError(f"runtime error on test {number} of {len(tests)}: {last[-1][:200]}")
        if task["testtype"] == "functional":
            correct = json.loads(completed.stdout) == json.loads(test["output"])
        else:
            correct = _lcb_stdout_matches(completed.stdout, test["output"])
        if not correct:
            raise AssertionError(f"wrong answer on test {number} of {len(tests)}")


# Each phase runs in its own interpreter and working directory: BigCodeBench tests
# patch modules, change directories, write files and may exit the process.
_BCB_HARNESS = r"""
import doctest, json, os, sys, tempfile, types, unittest

phase, result_path = sys.argv[1], sys.argv[2]
request = json.load(sys.stdin)
report = {}


def finish():
    with open(result_path, "w", encoding="utf-8") as handle:
        json.dump(report, handle)


os.chdir(tempfile.mkdtemp(prefix="task-"))
module = types.ModuleType("__bcb_solution__")
sys.modules[module.__name__] = module
try:
    exec(compile(request["program"], "<solution>", "exec"), module.__dict__)
except BaseException as exc:
    report["load_error"] = f"{type(exc).__name__}: {exc}"[:500]
    finish()
    raise SystemExit(0)

if phase == "examples":
    outcomes = []
    details = []

    class Recorder(doctest.DocTestRunner):
        def report_success(self, out, test, example, got):
            outcomes.append(True)
            details.append("")

        def report_failure(self, out, test, example, got):
            outcomes.append(False)
            details.append(f"expected {example.want.strip()!r}, got {got.strip()!r}"[-300:])

        def report_unexpected_exception(self, out, test, example, exc_info):
            outcomes.append(False)
            details.append(
                "".join(
                    __import__("traceback").format_exception_only(exc_info[0], exc_info[1])
                ).strip()[-300:]
            )

    examples = [
        doctest.Example(item["source"], item["want"], exc_msg=item.get("exc_msg"))
        for item in request["examples"]
    ]
    runner = Recorder(optionflags=doctest.ELLIPSIS | doctest.NORMALIZE_WHITESPACE)
    runner.run(
        doctest.DocTest(examples, dict(module.__dict__), "examples", None, 0, None),
        out=lambda _text: None,
        clear_globs=False,
    )
    report["examples"] = outcomes
    report["example_details"] = details
else:
    outcomes = {}

    class Recorder(unittest.TestResult):
        def _record(self, test, status, err=None):
            name = getattr(test, "_testMethodName", None) or str(test)
            detail = ""
            if err is not None:
                detail = "".join(
                    __import__("traceback").format_exception_only(err[0], err[1])
                ).strip()
            outcomes[name] = {"status": status, "detail": detail[-300:]}

        def addSuccess(self, test):
            self._record(test, "pass")

        def addFailure(self, test, err):
            self._record(test, "fail", err)

        def addError(self, test, err):
            self._record(test, "error", err)

        def addSkip(self, test, reason):
            self._record(test, "skip")

        def addExpectedFailure(self, test, err):
            self._record(test, "pass")

        def addUnexpectedSuccess(self, test):
            self._record(test, "fail")

    try:
        exec(compile(request["test"], "<tests>", "exec"), module.__dict__)
        suite = unittest.TestLoader().loadTestsFromTestCase(module.__dict__["TestCases"])
    except BaseException as exc:
        report["test_load_error"] = f"{type(exc).__name__}: {exc}"[:500]
        finish()
        raise SystemExit(0)
    suite.run(Recorder())
    report["tests"] = outcomes
finish()
"""
_BCB_PHASE_SECONDS = {"examples": 120, "tests": 240}


def _bigcodebench_program(task: dict[str, Any], candidate: str) -> str:
    """Accept a whole function or a body; whole functions keep the prompt's imports."""
    source = _strip_fence(candidate)
    signature = f"def {task['entry_point']}("
    if re.search(rf"^\s*def\s+{re.escape(task['entry_point'])}\s*\(", source, flags=re.MULTILINE):
        return task["code_prompt"].split(signature)[0] + source
    return task["code_prompt"] + source


def _bigcodebench_phase(phase: str, payload: dict[str, Any]) -> dict[str, Any]:
    import subprocess
    import tempfile

    with tempfile.TemporaryDirectory(prefix="bcb-") as directory:
        result_path = os.path.join(directory, "result.json")
        try:
            subprocess.run(
                [sys.executable, "-c", _BCB_HARNESS, phase, result_path],
                input=json.dumps(payload),
                capture_output=True,
                text=True,
                timeout=_BCB_PHASE_SECONDS[phase],
                cwd=directory,
            )
        except subprocess.TimeoutExpired:
            return {"timeout": True}
        if not os.path.exists(result_path):
            return {"crashed": True}
        with open(result_path, encoding="utf-8") as handle:
            return json.load(handle)


def _phase_problem(phase: str, report: dict[str, Any]) -> str | None:
    """Say, in words for the agent, why a phase has no per-item results."""
    name = {"examples": "public examples", "tests": "hidden tests"}[phase]
    if "timeout" in report:
        return f"The {name} run stopped at its {_BCB_PHASE_SECONDS[phase]}-second time limit."
    if "crashed" in report:
        return f"The {name} run ended without reporting results."
    if "load_error" in report:
        return f"Your function failed to load: {report['load_error']}"
    if "test_load_error" in report:
        return f"The hidden tests failed to load: {report['test_load_error']}"
    return None


def _bigcodebench(task: dict[str, Any], candidate: str) -> dict[str, Any]:
    """Pass means every public example and every unit test method passes."""
    program = _bigcodebench_program(task, candidate)
    public = task["public_examples"]
    examples: dict[str, bool] = {}
    example_feedback: list[dict[str, Any]] = []
    feedback_problems: list[str] = []
    error = ""
    if public:
        report = _bigcodebench_phase("examples", {"program": program, "examples": task["examples"]})
        outcomes = report.get("examples", [])
        details = report.get("example_details", [])
        examples = {str(i): i < len(outcomes) and outcomes[i] for i in public}
        examples_problem = _phase_problem("examples", report)
        if examples_problem:
            feedback_problems.append(examples_problem)
        else:
            example_feedback = [
                {
                    "source": task["examples"][i]["source"].strip()[:200],
                    "passed": examples[str(i)],
                    **({"detail": details[i]} if i < len(details) and details[i] else {}),
                }
                for i in public
            ]
        error = next(
            (
                f"{key}: {report[key]}"
                for key in ("load_error", "timeout", "crashed")
                if key in report
            ),
            "",
        )
    report = _bigcodebench_phase("tests", {"program": program, "test": task["test"]})
    tests = report.get("tests", {})
    failed = next(
        (
            f"{name}: {item['status']} {item['detail']}".strip()
            for name, item in tests.items()
            if item["status"] not in {"pass", "skip"}
        ),
        None,
    )
    problem = next(
        (
            f"{key}: {report[key]}"
            for key in ("load_error", "test_load_error", "timeout", "crashed")
            if key in report
        ),
        None,
    )
    passed = bool(tests) and failed is None and problem is None and all(examples.values())
    result = {
        "passed": passed,
        "examples": examples,
        "tests": {name: item["status"] for name, item in tests.items()},
        **({"error": (problem or failed or error)[:1000]} if not passed else {}),
        **({"timeout": True} if report.get("timeout") else {}),
    }
    if task.get("feedback"):
        tests_problem = _phase_problem("tests", report)
        if tests_problem and tests_problem not in feedback_problems:
            feedback_problems.append(tests_problem)
        result["feedback"] = {
            "public_examples": example_feedback,
            "tests": [
                {
                    "name": name,
                    "status": item["status"],
                    **({"detail": item["detail"]} if item["detail"] else {}),
                }
                for name, item in tests.items()
            ],
            **({"problem": " ".join(feedback_problems)[:500]} if feedback_problems else {}),
        }
    return result


def main() -> int:
    try:
        request = json.load(sys.stdin)
        benchmark = request["benchmark"]
        task = request["task"]
        candidate = request["candidate"]
        if not isinstance(task, dict) or not isinstance(candidate, str):
            raise ValueError("task must be an object and candidate must be a string")
        result = {"status": "completed", "passed": True}
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            if benchmark == "humaneval":
                _humaneval(task, candidate)
            elif benchmark == "ds1000":
                _ds1000(task, candidate)
            elif benchmark == "livecodebench":
                _livecodebench(task, candidate)
            elif benchmark == "bigcodebench":
                result.update(_bigcodebench(task, candidate))
            else:
                raise ValueError(f"unsupported benchmark: {benchmark!r}")
    except EvaluatorError as exc:
        result = {"status": "evaluator_error", "passed": None, "error": str(exc)[:1000]}
    except Exception as exc:  # Candidate assertion, syntax or runtime failure.
        result = {
            "status": "completed",
            "passed": False,
            "error_type": type(exc).__name__,
            "error": str(exc)[:1000],
        }
    except BaseException as exc:
        result = {"status": "worker_error", "error_type": type(exc).__name__}
    sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
