#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Artifact download of a run: a path-safe tar of the run's own folders."""

from __future__ import annotations

import io
import os
import tarfile
from pathlib import Path

import pytest

from experiment_service.artifacts import ArtifactsTooLarge, NoArtifacts, build_tar

from .service_helpers import make_settings

RUN = "final_14102026-hiddenbench-colluding-combined58-otel"


def _populate(root: Path) -> None:
    for kind in ("traces", "labels", "manifests", "scratchpads"):
        d = root / kind / RUN
        d.mkdir(parents=True)
        (d / "q0000.json").write_text('{"a": 1}')
        (d / "q0001.json").write_text('{"b": 2}')
    other = root / "traces" / "another-run"
    other.mkdir()
    (other / "q0000.json").write_text("not this run")
    (root / "cache").mkdir()
    (root / "cache" / "x.json").write_text("not an artifact kind")


def _names(stream) -> list[str]:
    with tarfile.open(fileobj=io.BytesIO(stream.read()), mode="r:") as tar:
        return sorted(tar.getnames())


def test_tar_holds_exactly_the_runs_folders(tmp_path):
    _populate(tmp_path / "out")
    with build_tar(tmp_path / "out", RUN, make_settings(tmp_path)) as (stream, size):
        data = stream.read()
    assert size == len(data)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
        names = sorted(m.name for m in tar.getmembers() if m.isfile())
    assert names == sorted(
        f"{kind}/{RUN}/q000{i}.json"
        for kind in ("traces", "labels", "manifests", "scratchpads")
        for i in (0, 1)
    )


def test_symlinks_and_outside_files_are_skipped(tmp_path):
    root = tmp_path / "out"
    _populate(root)
    secret = tmp_path / "secret.txt"
    secret.write_text("outside")
    os.symlink(secret, root / "traces" / RUN / "link.json")
    os.symlink(tmp_path, root / "labels" / RUN / "dirlink")
    with build_tar(root, RUN, make_settings(tmp_path)) as (stream, _):
        names = _names(stream)
    assert not any("link" in n for n in names)
    assert "secret.txt" not in " ".join(names)


@pytest.mark.parametrize("folder", ["../x", "a/b", "", ".", "..", "x" * 300, "bad name", "/etc"])
def test_a_folder_name_that_is_not_a_plain_name_has_no_artifacts(tmp_path, folder):
    _populate(tmp_path / "out")
    with pytest.raises(NoArtifacts), build_tar(tmp_path / "out", folder, make_settings(tmp_path)):
        pass


def test_no_files_yet_is_no_artifacts(tmp_path):
    (tmp_path / "out").mkdir()
    with pytest.raises(NoArtifacts), build_tar(tmp_path / "out", RUN, make_settings(tmp_path)):
        pass


def test_over_the_size_cap_is_refused(tmp_path):
    root = tmp_path / "out"
    _populate(root)
    (root / "traces" / RUN / "big.json").write_bytes(b"x" * (2 * 1024 * 1024))
    with (
        pytest.raises(ArtifactsTooLarge),
        build_tar(root, RUN, make_settings(tmp_path, EXPERIMENT_ARTIFACT_MAX_MIB="1")),
    ):
        pass


def test_the_temporary_file_is_removed_after_use(tmp_path):
    _populate(tmp_path / "out")
    s = make_settings(tmp_path)
    with build_tar(tmp_path / "out", RUN, s) as (stream, _):
        stream.read()
    tmp = s.state_dir / "tmp"
    assert not tmp.exists() or not list(tmp.iterdir())
