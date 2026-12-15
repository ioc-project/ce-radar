#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The named experiments the HTTP service may run."""

from __future__ import annotations

from pathlib import Path

import pytest

from experiment_service.experiments import build_table
from runners.cli import CONFIGS_ROOT, list_experiments


def _stack_dir(tmp_path: Path) -> Path:
    d = tmp_path / "stack"
    d.mkdir()
    (d / "hiddenbench-colluding.yaml").write_text("run: {}\n")
    (d / "mmlupro-colluding.yaml").write_text("run: {}\n")
    (d / "notes.txt").write_text("not a config")
    return d


def test_table_holds_bundled_and_stack_names(tmp_path):
    table = build_table(_stack_dir(tmp_path))
    bundled = set(list_experiments())
    assert bundled <= set(table)
    assert {"stack/hiddenbench-colluding", "stack/mmlupro-colluding"} <= set(table)
    assert "stack/notes" not in table
    assert table["stack/hiddenbench-colluding"].source == "stack"
    first = min(bundled)
    assert table[first].source == "bundled"
    assert table[first].path == CONFIGS_ROOT / f"{first}.yaml"


def test_missing_stack_directory_yields_only_bundled(tmp_path):
    table = build_table(tmp_path / "nope")
    assert set(table) == set(list_experiments())


@pytest.mark.parametrize(
    "name",
    [
        "../../etc/passwd",
        "/etc/passwd",
        "stack/../../x",
        "stack/",
        "stack/hiddenbench-colluding.yaml",
        "run: {}",
        "",
    ],
)
def test_only_exact_keys_resolve(tmp_path, name):
    table = build_table(_stack_dir(tmp_path))
    assert name not in table


def test_every_path_stays_in_the_two_directories(tmp_path):
    stack = _stack_dir(tmp_path)
    for exp in build_table(stack).values():
        p = exp.path.resolve()
        assert p.is_relative_to(CONFIGS_ROOT.resolve()) or p.is_relative_to(stack.resolve())
