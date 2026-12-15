#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Runs of the experiment service: one at a time, each the CLI in a child process.

The child is ``python -m runners.cli mad ...`` with the options the CLI takes, so behaviour,
artifacts and traces are the CLI's. Cancel and stop are signals to that child (SIGINT first, so
the CLI shuts tracing down cleanly, then SIGTERM, then SIGKILL).
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import signal
import subprocess
import threading
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from experiment_service.experiments import Experiment
from experiment_service.settings import Settings
from runners.cli import LOG_LEVELS, apply_overrides, run_id_for
from runtime.batch_runner import load_mad_config

log = logging.getLogger("experiment_service.runs")

ACTIVE = ("queued", "running")
ENDED = ("succeeded", "failed", "cancelled", "interrupted")
_ID = re.compile(r"[A-Za-z0-9]{1,32}")
_SUFFIX = re.compile(r"[A-Za-z0-9_-]{1,32}")
_PRIVATE = ("output_root",)
# The CLI reads these from its environment; the service passes its choices as flags instead.
_CHILD_ENV_DROP = (
    "EXPERIMENT_SERVICE_TOKEN",
    "OBSERVABILITY",
    "NAME_SUFFIX",
    "CONFIG_FILE",
    "EXPERIMENT",
    "LOG_LEVEL",
)


class InvalidRun(ValueError):
    """The request's options or the experiment's configuration are not acceptable."""


class UnknownExperiment(LookupError):
    """No experiment has that name."""


class Busy(RuntimeError):
    """A run is already queued or running."""

    def __init__(self, run_id: str) -> None:
        super().__init__("a run is already active")
        self.run_id = run_id


class NotActive(RuntimeError):
    """The run is unknown or has already ended."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _validate_options(options: Any) -> dict[str, Any]:
    if not isinstance(options, dict):
        raise InvalidRun("options must be an object")
    unknown = set(options) - {"log_level", "observability", "name_suffix"}
    if unknown:
        raise InvalidRun("unknown option")
    level = options.get("log_level", "INFO")
    if not isinstance(level, str) or level not in LOG_LEVELS:
        raise InvalidRun(f"log_level must be one of {LOG_LEVELS}")
    observability = options.get("observability", False)
    if not isinstance(observability, bool):
        raise InvalidRun("observability must be true or false")
    clean: dict[str, Any] = {"log_level": level, "observability": observability}
    if "name_suffix" in options:
        suffix = options["name_suffix"]
        if not isinstance(suffix, str) or not _SUFFIX.fullmatch(suffix):
            raise InvalidRun("name_suffix must match [A-Za-z0-9_-]{1,32}")
        clean["name_suffix"] = suffix
    return clean


class RunManager:
    """Owns the one active run, the recent history and the run records."""

    def __init__(self, settings: Settings, table: dict[str, Experiment]) -> None:
        self._settings = settings
        self._table = table
        self._lock = threading.RLock()
        self._runs: dict[str, dict[str, Any]] = {}
        self._order: list[str] = []
        self._procs: dict[str, subprocess.Popen[bytes]] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._cancel: set[str] = set()
        self._stopping = False
        self._dir = settings.state_dir / "runs"
        self._load_records()

    # -- queries -----------------------------------------------------------------

    def active_run_id(self) -> str | None:
        with self._lock:
            return self._active_id()

    def _active_id(self) -> str | None:
        for run_id in self._order:
            if self._runs[run_id]["state"] in ACTIVE:
                return run_id
        return None

    @staticmethod
    def _public(record: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in record.items() if k not in _PRIVATE}

    def get(self, run_id: str) -> dict[str, Any] | None:
        if not isinstance(run_id, str) or not _ID.fullmatch(run_id):
            return None
        with self._lock:
            record = self._runs.get(run_id)
            return self._public(record) if record else None

    def list(self) -> Sequence[dict[str, Any]]:
        with self._lock:
            return [self._public(self._runs[i]) for i in reversed(self._order)]

    def artifact_location(self, run_id: str) -> tuple[Path, str] | None:
        """Return ``(output_root, artifact_run_id)`` for a known run (never from a request)."""
        if not isinstance(run_id, str) or not _ID.fullmatch(run_id):
            return None
        with self._lock:
            record = self._runs.get(run_id)
            if not record or not record.get("output_root") or not record.get("artifact_run_id"):
                return None
            return Path(record["output_root"]), record["artifact_run_id"]

    # -- start -------------------------------------------------------------------

    def start(self, experiment: Any, options: Any) -> dict[str, Any]:
        clean = _validate_options(options)
        exp = self._table.get(experiment) if isinstance(experiment, str) else None
        if exp is None:
            raise UnknownExperiment("unknown experiment")
        try:
            config = load_mad_config(exp.path)
            config = apply_overrides(
                config,
                observability=clean["observability"],
                name_suffix=clean.get("name_suffix"),
            )
            artifact_run_id = run_id_for(config)
            output_root = Path(config.run.output_dir)
        except (OSError, ValueError, TypeError, KeyError, yaml.YAMLError) as exc:
            log.warning(
                "experiment %s: configuration could not be loaded (%s)",
                exp.name,
                type(exc).__name__,
            )
            raise InvalidRun("the experiment's configuration is invalid") from None
        argv = [
            *self._settings.child_command,
            "mad",
            "--config",
            str(exp.path),
            "--log_level",
            clean["log_level"],
        ]
        if clean["observability"]:
            argv.append("--observability")
        if "name_suffix" in clean:
            argv += ["--name-suffix", clean["name_suffix"]]
        with self._lock:
            active = self._active_id()
            if active is not None:
                raise Busy(active)
            run_id = secrets.token_hex(8)
            record = {
                "run_id": run_id,
                "artifact_run_id": artifact_run_id,
                "experiment": exp.name,
                "options": clean,
                "state": "queued",
                "created_at": _now(),
                "started_at": None,
                "ended_at": None,
                "exit_code": None,
                "reason": None,
                "output_root": str(output_root),
            }
            self._runs[run_id] = record
            self._order.append(run_id)
            self._persist(record)
            thread = threading.Thread(
                target=self._watch, args=(run_id, argv), name=f"run-{run_id}", daemon=True
            )
            self._threads[run_id] = thread
            thread.start()
            log.info("run %s queued for experiment %s", run_id, exp.name)
            return self._public(record)

    # -- the child process ---------------------------------------------------------

    def _watch(self, run_id: str, argv: Sequence[str]) -> None:
        env = {k: v for k, v in os.environ.items() if k not in _CHILD_ENV_DROP}
        with self._lock:
            if run_id in self._cancel or self._stopping:
                self._finish(run_id, None)
                return
        try:
            proc = subprocess.Popen(argv, env=env, cwd=Path(__file__).resolve().parent.parent)
        except OSError:
            log.error("run %s: the experiment process could not be started", run_id)
            with self._lock:
                self._set(
                    run_id, state="failed", ended_at=_now(), reason="could not start the experiment"
                )
            return
        with self._lock:
            self._procs[run_id] = proc
            self._set(run_id, state="running", started_at=_now())
            interrupted = run_id in self._cancel or self._stopping
        if interrupted:
            self._terminate(proc)
        code = proc.wait()
        with self._lock:
            self._procs.pop(run_id, None)
            self._finish(run_id, code)

    def _finish(self, run_id: str, code: int | None) -> None:
        """Record the end of a run (caller holds the lock)."""
        if run_id in self._cancel:
            state, reason = "cancelled", "cancelled"
        elif self._stopping:
            state, reason = "interrupted", "service stopped"
        elif code == 0:
            state, reason = "succeeded", None
        elif code == 2:
            state, reason = "failed", "incomplete: some cases failed"
        else:
            state, reason = "failed", f"exit code {code}"
        self._set(run_id, state=state, ended_at=_now(), exit_code=code, reason=reason)
        log.info("run %s ended: %s", run_id, state)

    def _terminate(self, proc: subprocess.Popen[bytes]) -> None:
        """SIGINT, then SIGTERM, then SIGKILL, waiting the configured time between them."""
        for sig, wait in (
            (signal.SIGINT, self._settings.cancel_sigint_wait),
            (signal.SIGTERM, self._settings.cancel_sigterm_wait),
        ):
            if proc.poll() is not None:
                return
            try:
                proc.send_signal(sig)
            except ProcessLookupError:
                return
            end = time.monotonic() + wait
            while time.monotonic() < end:
                if proc.poll() is not None:
                    return
                time.sleep(0.02)
        if proc.poll() is None:
            proc.kill()

    # -- cancel and stop -------------------------------------------------------------

    def cancel(self, run_id: str) -> dict[str, Any]:
        with self._lock:
            record = self._runs.get(run_id) if isinstance(run_id, str) else None
            if record is None or record["state"] not in ACTIVE:
                raise NotActive("the run is not active")
            self._cancel.add(run_id)
            proc = self._procs.get(run_id)
            view = self._public(record)
        if proc is not None:
            threading.Thread(target=self._terminate, args=(proc,), daemon=True).start()
        return view

    def shutdown(self) -> None:
        """End a running experiment cleanly (the service is stopping); mark it interrupted."""
        with self._lock:
            self._stopping = True
            active = self._active_id()
            proc = self._procs.get(active) if active else None
            thread = self._threads.get(active) if active else None
        if proc is not None:
            self._terminate(proc)
        if thread is not None:
            thread.join(
                timeout=self._settings.cancel_sigint_wait + self._settings.cancel_sigterm_wait + 5
            )

    # -- records ---------------------------------------------------------------------

    def _set(self, run_id: str, **changes: Any) -> None:
        record = self._runs[run_id]
        if record["state"] in ENDED:
            return
        record.update(changes)
        self._persist(record)
        self._trim()

    def _persist(self, record: dict[str, Any]) -> None:
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            tmp = self._dir / f".{record['run_id']}.tmp"
            tmp.write_text(json.dumps(record), encoding="utf-8")
            os.replace(tmp, self._dir / f"{record['run_id']}.json")
        except OSError:
            log.warning("could not write the record of run %s", record["run_id"])

    def _trim(self) -> None:
        while len(self._order) > self._settings.history:
            victim = next((i for i in self._order if self._runs[i]["state"] in ENDED), None)
            if victim is None:
                return
            self._order.remove(victim)
            del self._runs[victim]
            self._threads.pop(victim, None)
            self._cancel.discard(victim)
            (self._dir / f"{victim}.json").unlink(missing_ok=True)

    def _load_records(self) -> None:
        records: list[dict[str, Any]] = []
        for path in sorted(self._dir.glob("*.json")) if self._dir.is_dir() else []:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if (
                isinstance(data, dict)
                and isinstance(data.get("run_id"), str)
                and _ID.fullmatch(data["run_id"])
                and data.get("state") in (*ACTIVE, *ENDED)
            ):
                records.append(data)
        records.sort(key=lambda r: (str(r.get("created_at")), r["run_id"]))
        for record in records[-self._settings.history :]:
            if record["state"] in ACTIVE:
                record.update(state="interrupted", ended_at=_now(), reason="service restarted")
                self._persist(record)
            self._runs[record["run_id"]] = record
            self._order.append(record["run_id"])
