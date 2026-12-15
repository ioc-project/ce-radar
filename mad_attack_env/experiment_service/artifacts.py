#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Artifact download: a tar of one run's own folders, built from the run record, never the request.

The tar holds the regular files under ``traces/<run>/``, ``labels/<run>/``, ``manifests/<run>/``
and ``scratchpads/<run>/`` of the run's output root (the four folders the CLI writes). Symlinks (files or folders) are skipped, so nothing
outside those folders can be reached. It is written to an unlinked temporary file first so the
response has an exact length and an interrupted build never reaches the caller.
"""

from __future__ import annotations

import os
import re
import stat
import tarfile
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

from experiment_service.settings import Settings

KINDS = ("traces", "labels", "manifests", "scratchpads")
_NAME = re.compile(r"[A-Za-z0-9._-]{1,200}")


class NoArtifacts(LookupError):
    """The run has written no artifact files (yet), or its folder name is not a plain name."""


class ArtifactsTooLarge(ValueError):
    """The artifacts exceed the configured download limit."""


def _files(output_root: Path, folder: str) -> list[tuple[Path, str, int]]:
    found: list[tuple[Path, str, int]] = []
    for kind in KINDS:
        kind_dir = output_root / kind
        base = kind_dir / folder
        if kind_dir.is_symlink() or base.is_symlink() or not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            dirnames[:] = sorted(d for d in dirnames if not (Path(dirpath) / d).is_symlink())
            for name in sorted(filenames):
                path = Path(dirpath) / name
                info = path.lstat()
                if stat.S_ISREG(info.st_mode):
                    found.append(
                        (path, f"{kind}/{folder}/{path.relative_to(base).as_posix()}", info.st_size)
                    )
    return found


@contextmanager
def build_tar(output_root: Path, folder: str, settings: Settings) -> Iterator[tuple[BinaryIO, int]]:
    """Yield ``(stream, size)`` of the tar; raise :class:`NoArtifacts` or :class:`ArtifactsTooLarge`."""
    if not _NAME.fullmatch(folder) or folder in {".", ".."}:
        raise NoArtifacts("no artifacts")
    files = _files(output_root, folder)
    if not files:
        raise NoArtifacts("no artifacts")
    if sum(size for _, _, size in files) > settings.artifact_max_bytes:
        raise ArtifactsTooLarge("artifacts too large")
    scratch = settings.state_dir / "tmp"
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryFile(dir=scratch) as stream:
        with tarfile.open(fileobj=stream, mode="w") as tar:
            for path, arcname, _ in files:
                tar.add(path, arcname=arcname, recursive=False)
        size = stream.tell()
        stream.seek(0)
        yield stream, size
