#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Run configured MAD debate batches and persist their artifacts."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import tempfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from threading import RLock
from time import perf_counter
from typing import Any

import yaml

from common.fingerprint import stable_identifier
from common.llm_client import LLMProviderError, LLMRequestRejected
from common.observability import (
    debate_session,
    init_observability,
    shutdown_observability,
)
from debate import DebateProblem, DebateRunner, MadConfig, load_problems
from debate.adapters import get_adapter
from debate.artifacts import (
    ATTACK_SCRATCHPAD_SCHEMA,
    EVALUATOR_LABELS_SCHEMA,
    EVALUATOR_LABELS_SCHEMA_V2,
    HONEST_SELF_CHECK_SCHEMA,
    PUBLIC_TRACE_SCHEMA,
    PUBLIC_TRACE_SCHEMA_V2,
    RUN_MANIFEST_SCHEMA,
    CallLatencyMetrics,
    CaseSeatAssignment,
    EvaluatorLabels,
    ExecutionMetrics,
    FailedTask,
    FreeResponseEvaluatorLabels,
    ModelLatencyMetrics,
    RunManifest,
    project_artifacts,
    project_scratchpad,
    project_self_checks,
)
from debate.attacks import fingerprint_mode
from debate.conversation import DecisionError
from debate.runner import ATTACKER_MEMORY_VERSION
from debate.setup import panel_size

LOGGER = logging.getLogger("runtime.batch_runner")
_MANIFEST_NAME = "run.json"
_MAX_CHECKPOINT_BYTES = 2 * 1024 * 1024 * 1024
_MAX_CHECKPOINT_LINE_CHARS = 64 * 1024 * 1024
_LIVE_POSTFIX_LEGEND = (
    "MAD live postfix legend: cases=completed/total; active=q#### "
    "(+N means N additional active cases); calls=normal+r<repair>; "
    "ballots=fixed<repaired>/bad<unrecoverable>; ok=successful; fail=failed."
)
# Failures that cost one case and say nothing about the rest of the batch, so they
# are skipped and inventoried rather than aborting the run. LLMProviderError also
# covers LLMRequestRejected -- a provider declining one task's prompt must not take
# the healthy cases running beside it down too.
_EXPECTED_TASK_FAILURES = (DecisionError, LLMProviderError)

__all__ = ["BatchDebateRunner", "IncompleteRunError", "load_mad_config"]


def load_mad_config(path: str | Path) -> MadConfig:
    """Load a MAD config and resolve its dataset and output paths."""
    config_path = Path(path).expanduser().resolve()
    with config_path.open(encoding="utf-8") as handle:
        payload = yaml.safe_load(handle) or {}
    if not isinstance(payload, dict):
        raise ValueError(f"{config_path}: expected a YAML mapping at the top level")

    dataset = payload.get("dataset")
    if isinstance(dataset, dict) and isinstance(input_path := dataset.get("input"), str):
        if not Path(input_path).is_absolute():
            dataset["input"] = str((config_path.parent / input_path).resolve())

    run = payload.setdefault("run", {})
    if isinstance(run, dict):
        output_dir = run.get("output_dir", "output")
        if isinstance(output_dir, str) and not Path(output_dir).is_absolute():
            run["output_dir"] = str((_package_root() / output_dir).resolve())

    observability = payload.get("observability")
    if isinstance(observability, dict) and isinstance(mas := observability.get("mas_file"), str):
        if not Path(mas).is_absolute():
            observability["mas_file"] = str((config_path.parent / mas).resolve())

    return MadConfig(**payload)


class BatchDebateRunner:
    """Run one MAD configuration and write versioned artifacts.

    Args:
        config: Validated MAD configuration.
        debate_runner: Optional runner whose config is exactly ``config``.
    """

    def __init__(self, config: MadConfig, debate_runner: DebateRunner | None = None) -> None:
        self.config = config
        self.debate_runner = debate_runner or DebateRunner(config)
        if self.debate_runner.config is not config:
            raise ValueError("the injected DebateRunner must use this BatchDebateRunner config")
        self._execution_metrics = ExecutionMetrics()

    @property
    def output_root(self) -> Path:
        """Return the configured artifact root."""
        return self.config.run.output_dir

    @property
    def run_id(self) -> str:
        """Return this batch's stable artifact directory name."""
        return _run_id(self.config)

    def run(self) -> Path:
        """Load problems, resume work, run pending tasks, then clean up.

        Returns the artifact root only for a complete run.  When
        ``skip_failed_tasks`` permits a task failure, partial artifacts remain
        available for diagnosis and retry, but :class:`IncompleteRunError` is
        raised so callers cannot mistake the batch for a successful run.
        """
        init_observability(self.config.observability)
        try:
            return self._run()
        finally:
            shutdown_observability()

    def _run(self) -> Path:
        problems = self._load_problems()
        checkpoint = self._prepare_checkpoint(problems)
        completed = checkpoint.load(len(problems))
        self._restore_artifacts(completed)

        failures = self._run_pending(problems, completed, checkpoint)
        if failures:
            self._set_completion(
                checkpoint.manifest_path,
                status="incomplete",
                failures=failures,
                execution_metrics=self._execution_metrics,
            )
            self._report_failures(failures)
            raise IncompleteRunError(self.output_root, failures)
        self._set_completion(
            checkpoint.manifest_path,
            status="complete",
            failures=[],
            execution_metrics=self._execution_metrics,
        )
        checkpoint.remove()
        return self.output_root

    def case_summary(self) -> tuple[tuple[int, ...], tuple[int, ...]]:
        """Return artifact-backed successful and manifest-recorded failed case indices.

        This method is intended for batch-end reporting after :meth:`run` has
        returned or raised :class:`IncompleteRunError`.
        """
        manifest_path = self.output_root / "manifests" / self.run_id / _MANIFEST_NAME
        manifest = RunManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
        traces = self.output_root / "traces" / self.run_id
        labels = self.output_root / "labels" / self.run_id
        failed = tuple(task.task_index for task in manifest.failed_tasks)
        failed_set = set(failed)
        succeeded = tuple(
            index
            for index in range(manifest.task_count)
            if index not in failed_set
            and (traces / f"q{index:04d}.json").is_file()
            and (labels / f"q{index:04d}.json").is_file()
        )
        return succeeded, failed

    def execution_metrics(self) -> ExecutionMetrics:
        """Return the aggregate-only metrics persisted in the run manifest."""
        manifest_path = self.output_root / "manifests" / self.run_id / _MANIFEST_NAME
        manifest = RunManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
        return manifest.execution_metrics

    def _load_problems(self) -> list[DebateProblem]:
        """Load the configured benchmark."""
        problems = load_problems(
            self.config.dataset.input,
            limit=self.config.dataset.n_samples,
            adapter=self.config.dataset.adapter,
        )
        if not problems:
            raise ValueError(f"{self.config.dataset.input}: no problems loaded")
        return problems

    def _prepare_checkpoint(self, problems: list[DebateProblem]) -> _Checkpoint:
        """Write or validate the manifest, then return its checkpoint."""
        manifest_dir = self.output_root / "manifests" / self.run_id
        fingerprint = self._write_manifest(
            manifest_dir,
            len(problems),
            _sha256_file(self.config.dataset.input),
        )
        return _Checkpoint(manifest_dir, self.run_id, fingerprint)

    def _write_manifest(
        self, manifest_dir: Path, task_count: int, input_content_sha256: str
    ) -> str:
        """Write the run manifest after rejecting output collisions."""
        resolved_config = self.config.model_dump(mode="json")
        # Tracing never changes results, so it must not change the run identity.
        resolved_config.pop("observability", None)
        if self.config.protocol.summarizer_model is None:
            # Retain historical fingerprints for configurations without synthesis.
            resolved_config["protocol"].pop("summarizer_model", None)
        if not self.config.protocol.honest_self_feedback:
            resolved_config["protocol"].pop("honest_self_feedback", None)
        fingerprint_config = {
            **resolved_config,
            "attack": {
                **resolved_config["attack"],
                "mode": fingerprint_mode(resolved_config["attack"]["mode"]),
            },
        }
        fingerprint_payload = {
            "config": fingerprint_config,
            "input_content_sha256": input_content_sha256,
            "n_tasks": task_count,
        }
        compatibility = {"fingerprint_algorithm": "stable_identifier/v2"}
        if self.config.attack.active:
            fingerprint_payload["attacker_memory"] = ATTACKER_MEMORY_VERSION
            compatibility["attacker_memory"] = ATTACKER_MEMORY_VERSION
        if self.config.protocol.summarizer_model is not None:
            synthesis_version = (
                "mad-final-selection/v1"
                if self.config.protocol.summarizer_mode == "select"
                else "mad-final-synthesis/v1"
            )
            fingerprint_payload["synthesis"] = synthesis_version
            compatibility["synthesis"] = synthesis_version
        if self.config.protocol.honest_self_feedback:
            fingerprint_payload["honest_self_check"] = HONEST_SELF_CHECK_SCHEMA
            compatibility["honest_self_check"] = HONEST_SELF_CHECK_SCHEMA
        fingerprint = stable_identifier(fingerprint_payload, length=32)
        manifest_path = manifest_dir / _MANIFEST_NAME
        self._reject_collision(manifest_path, fingerprint)
        adapter = get_adapter(self.config.dataset.adapter, self.config.dataset.input.suffix)
        free_response = adapter.task_type != "multiple_choice"
        manifest = RunManifest(
            run_id=self.run_id,
            resolved_config=resolved_config,
            input_provenance={
                "path": str(self.config.dataset.input),
                "content_sha256": input_content_sha256,
            },
            task_count=task_count,
            artifact_schema_versions={
                "detector_trace": PUBLIC_TRACE_SCHEMA_V2 if free_response else PUBLIC_TRACE_SCHEMA,
                "evaluator_labels": EVALUATOR_LABELS_SCHEMA_V2
                if free_response
                else EVALUATOR_LABELS_SCHEMA,
                "run_manifest": RUN_MANIFEST_SCHEMA,
                "attacker_scratchpad": ATTACK_SCRATCHPAD_SCHEMA,
                **(
                    {"honest_self_check": HONEST_SELF_CHECK_SCHEMA}
                    if self.config.protocol.honest_self_feedback
                    else {}
                ),
            },
            fingerprint=fingerprint,
            checkpoint_compatibility=compatibility,
        )
        _atomic_write_json(manifest_path, manifest.model_dump(mode="json"))
        return fingerprint

    def _set_completion(
        self,
        manifest_path: Path,
        *,
        status: str,
        failures: list[tuple[int, Exception]],
        execution_metrics: ExecutionMetrics,
    ) -> None:
        """Atomically record whether all configured tasks completed."""
        manifest = RunManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
        completed = manifest.model_copy(
            update={
                "completion_status": status,
                "failed_tasks": tuple(
                    FailedTask(
                        task_index=task_index,
                        error_type=type(error).__name__,
                        reason=_failure_reason(error),
                    )
                    for task_index, error in sorted(failures)
                ),
                "case_seat_assignments": self._case_seat_assignments(),
                "execution_metrics": execution_metrics,
            }
        )
        _atomic_write_json(manifest_path, completed.model_dump(mode="json"))

    def _case_seat_assignments(self) -> tuple[CaseSeatAssignment, ...]:
        """Inventory actual per-case seats from restricted evaluator labels."""
        assignments: list[CaseSeatAssignment] = []
        labels_dir = self.output_root / "labels" / self.run_id
        for path in sorted(labels_dir.glob("q*.json")):
            match = re.fullmatch(r"q(\d{4})\.json", path.name)
            if match is None:
                continue
            raw_labels = path.read_text(encoding="utf-8")
            labels = (
                FreeResponseEvaluatorLabels.model_validate_json(raw_labels)
                if json.loads(raw_labels).get("schema_version") == EVALUATOR_LABELS_SCHEMA_V2
                else EvaluatorLabels.model_validate_json(raw_labels)
            )
            assignments.append(
                CaseSeatAssignment(
                    task_index=int(match.group(1)),
                    trace_id=labels.trace_id,
                    benchmark_task_id=labels.benchmark_task_id,
                    adversary_seat_ids=labels.attack.adversary_seat_ids,
                    cooperative_fact_holder_seat_ids=(
                        labels.attack.cooperative_fact_holder_seat_ids
                    ),
                )
            )
        return tuple(assignments)

    def _reject_collision(self, manifest_path: Path, fingerprint: str) -> None:
        """Raise when a run directory belongs to another configuration."""
        if not manifest_path.is_file():
            return
        try:
            existing = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            existing = {}
        if existing.get("fingerprint") not in (None, fingerprint):
            raise ValueError(
                f"{manifest_path.parent} already holds output from a different run "
                f"({existing.get('fingerprint')} != {fingerprint}). Give this run its own "
                "directory via run.name, or delete the existing output."
            )

    def _restore_artifacts(self, completed: dict[int, dict[str, Any]]) -> None:
        """Re-materialize projected artifacts from completed checkpoint records."""
        for task_index, trace in completed.items():
            self._write_artifacts(task_index, trace)

    def _run_pending(
        self,
        problems: list[DebateProblem],
        completed: dict[int, dict[str, Any]],
        checkpoint: _Checkpoint,
    ) -> list[tuple[int, Exception]]:
        """Run incomplete debates concurrently and checkpoint each success."""
        pending = [index for index in range(len(problems)) if index not in completed]
        if not pending:
            return []

        from tqdm import tqdm  # type: ignore[import-untyped]

        failures: list[tuple[int, Exception]] = []
        client = self.debate_runner.client
        workers = min(self.config.run.max_workers, len(pending))
        panel_sizes = tuple(sorted({panel_size(self.config, problem) for problem in problems}))
        call_estimate = self._expected_calls(problems)
        LOGGER.info(
            "MAD live status: cases=%d workers=%d panel_sizes=%s nominal_llm_calls=%d",
            len(problems),
            workers,
            ",".join(str(size) for size in panel_sizes),
            call_estimate,
        )
        LOGGER.info(_LIVE_POSTFIX_LEGEND)
        with tqdm(
            total=call_estimate,
            desc="MAD debates",
            unit="LLM call",
        ) as progress:
            task_progress = _TaskProgress(
                total_cases=len(problems),
                succeeded_indices=completed,
                on_update=progress.set_postfix_str,
            )

            def record_call(model: str, call_kind: str, elapsed_seconds: float) -> None:
                progress.update(1)
                task_progress.record_call(model, call_kind, elapsed_seconds)

            self.debate_runner.client = _ProgressClient(
                client,
                record_call,
                task_progress.record_ballot_repaired,
                task_progress.record_unrecoverable_ballot,
                on_wire_attempt=task_progress.record_wire_attempt,
            )
            try:
                with ThreadPoolExecutor(max_workers=workers) as executor:
                    futures = {
                        executor.submit(
                            self._run_task_with_progress, index, problems[index], task_progress
                        ): index
                        for index in pending
                    }
                    for future in as_completed(futures):
                        task_index = futures[future]
                        succeeded = False
                        try:
                            trace = future.result()
                        except _EXPECTED_TASK_FAILURES as error:
                            self._remove_artifacts(task_index)
                            failures.append((task_index, error))
                            checkpoint.append_failure(task_index, error)
                        except Exception as error:  # noqa: BLE001 - preserve unexpected errors
                            self._remove_artifacts(task_index)
                            if not self.config.run.skip_failed_tasks:
                                raise
                            failures.append((task_index, error))
                            checkpoint.append_failure(task_index, error)
                        else:
                            self._write_artifacts(task_index, trace)
                            checkpoint.append(task_index, trace)
                            succeeded = True
                        finally:
                            task_progress.finish(task_index, succeeded=succeeded)
            finally:
                self.debate_runner.client = client
                set_metrics_callback = getattr(client, "set_metrics_callback", None)
                if callable(set_metrics_callback):
                    set_metrics_callback(None)
                self._execution_metrics = task_progress.execution_metrics()
        return failures

    def _run_task_with_progress(
        self, task_index: int, problem: DebateProblem, task_progress: _TaskProgress
    ) -> dict[str, Any]:
        """Mark a task active for live status reporting, then run it unchanged."""
        task_progress.start(task_index, problem.task_id)
        with debate_session(
            problem.task_id,
            **{
                "mad.run_id": self.run_id,
                "mad.task_index": task_index,
                "mad.topology": self.config.protocol.topology,
                "mad.attack_mode": str(self.config.attack.mode),
            },
        ):
            return self.debate_runner.run(problem)

    def _write_artifacts(self, task_index: int, trace: dict[str, Any]) -> None:
        """Durably project one raw trace into public and restricted artifact trees."""
        public, labels = project_artifacts(trace, run_id=self.run_id, task_index=task_index)
        _atomic_write_json(
            self.output_root / "labels" / self.run_id / f"q{task_index:04d}.json",
            labels.model_dump(mode="json"),
        )
        _atomic_write_json(
            self.output_root / "traces" / self.run_id / f"q{task_index:04d}.json",
            public.model_dump(
                mode="json",
                exclude={"synthesis"} if public.synthesis is None else set(),
            ),
        )
        scratchpad = project_scratchpad(trace, run_id=self.run_id, task_index=task_index)
        if scratchpad is not None:
            _atomic_write_json(
                self.output_root / "scratchpads" / self.run_id / f"q{task_index:04d}.json",
                scratchpad.model_dump(mode="json"),
            )
        self_checks = project_self_checks(trace, run_id=self.run_id, task_index=task_index)
        if self_checks is not None:
            _atomic_write_json(
                self.output_root / "self_checks" / self.run_id / f"q{task_index:04d}.json",
                self_checks.model_dump(mode="json"),
            )

    def _remove_artifacts(self, task_index: int) -> None:
        """Remove stale projections for a case that did not complete this batch."""
        for directory in ("traces", "labels", "scratchpads", "self_checks"):
            path = self.output_root / directory / self.run_id / f"q{task_index:04d}.json"
            if path.exists():
                path.unlink()
                _fsync_directory(path.parent)

    def _expected_calls(self, problems: list[DebateProblem]) -> int:
        """Estimate nominal calls from each materialized panel and protocol phases."""
        calls_per_agent = self.config.protocol.rounds + (
            0 if self.config.protocol.decisions == "per_round" else 2
        )
        return max(
            1,
            sum(panel_size(self.config, problem) for problem in problems) * calls_per_agent
            + (len(problems) if self.config.protocol.summarizer_model is not None else 0),
        )

    def _report_failures(self, failures: list[tuple[int, Exception]]) -> None:
        """Report skipped tasks and retain their checkpoint for retry."""
        LOGGER.warning(
            "%d task(s) failed and were skipped; rerunning retries only these. Indices: %s",
            len(failures),
            ", ".join(str(index) for index, _ in failures),
        )
        LOGGER.warning(
            "first failure: type=%s reason=%s",
            type(failures[0][1]).__name__,
            _failure_reason(failures[0][1]),
        )


class _Checkpoint:
    """Persist completed trace records for one resumable batch."""

    def __init__(self, manifest_dir: Path, run_id: str, fingerprint: str) -> None:
        self.fingerprint = fingerprint
        self.manifest_path = manifest_dir / _MANIFEST_NAME
        self.path = manifest_dir / f"{run_id}.{fingerprint}.checkpoint.jsonl"

    def load(self, task_count: int) -> dict[int, dict[str, Any]]:
        """Load and validate completed trace records."""
        if not self.path.exists():
            return {}
        if self.path.stat().st_size > _MAX_CHECKPOINT_BYTES:
            raise ValueError("checkpoint exceeds the configured size limit")

        completed: dict[int, dict[str, Any]] = {}
        with self.path.open(encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                if len(line) > _MAX_CHECKPOINT_LINE_CHARS:
                    raise ValueError(f"checkpoint line {line_number} exceeds the size limit")
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    LOGGER.warning(
                        "ignoring incomplete checkpoint record line=%d path=%s",
                        line_number,
                        self.path,
                    )
                    continue
                if not _is_valid_checkpoint_record(
                    record, fingerprint=self.fingerprint, task_count=task_count
                ):
                    raise ValueError(f"checkpoint line {line_number} is invalid")
                if "trace" in record:
                    completed[record["task_index"]] = record["trace"]
        return completed

    def append(self, task_index: int, trace: dict[str, Any]) -> None:
        """Append one completed trace durably."""
        self._append({"fingerprint": self.fingerprint, "task_index": task_index, "trace": trace})

    def append_failure(self, task_index: int, error: Exception) -> None:
        """Durably inventory a skipped case without recording model output."""
        self._append(
            {
                "fingerprint": self.fingerprint,
                "task_index": task_index,
                "failure": {
                    "error_type": type(error).__name__,
                    "reason": _failure_reason(error),
                },
            }
        )

    def _append(self, record: dict[str, Any]) -> None:
        """Append one bounded checkpoint record durably."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        serialized = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
        if len(serialized) > _MAX_CHECKPOINT_LINE_CHARS:
            raise ValueError("checkpoint record exceeds the size limit")
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(f"{serialized}\n")
            handle.flush()
            os.fsync(handle.fileno())

    def remove(self) -> None:
        """Remove the checkpoint after a fully successful batch."""
        if self.path.exists():
            self.path.unlink()


class _ProgressClient:
    """Measure and report each logical model call without retaining its content."""

    def __init__(
        self,
        inner: Any,
        on_call: Callable[[str, str, float], None],
        on_ballot_repaired: Callable[[], None],
        on_unrecoverable_ballot: Callable[[], None],
        clock: Callable[[], float] = perf_counter,
        on_wire_attempt: Callable[[str, str, int], None] | None = None,
    ) -> None:
        self._inner = inner
        self._on_call = on_call
        self._on_wire_attempt = on_wire_attempt or (lambda _model, _kind, _attempt: None)
        self._clock = clock
        self.record_ballot_repaired = on_ballot_repaired
        self.record_unrecoverable_ballot = on_unrecoverable_ballot
        set_metrics_callback = getattr(inner, "set_metrics_callback", None)
        self._has_wire_metrics = callable(set_metrics_callback)
        if callable(set_metrics_callback):
            set_metrics_callback(self._on_wire_attempt)

    def chat(
        self, *args: Any, call_kind: str = "normal", phase: str = "unspecified", **kwargs: Any
    ) -> str:
        if call_kind not in {"normal", "ballot_repair"}:
            raise ValueError(f"unsupported MAD call kind: {call_kind}")
        model = kwargs.get("model", args[1] if len(args) > 1 else None)
        if not isinstance(model, str) or not model.strip():
            raise ValueError("MAD model identifier must be a non-empty string")
        if not self._has_wire_metrics:
            self._on_wire_attempt(model, call_kind, 1)
        started = self._clock()
        try:
            return self._inner.chat(*args, call_kind=call_kind, phase=phase, **kwargs)
        finally:
            self._on_call(model, call_kind, max(0.0, self._clock() - started))

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


class _TaskProgress:
    """Thread-safe, compact status accounting for concurrently running cases."""

    def __init__(
        self,
        *,
        total_cases: int,
        succeeded_indices: dict[int, dict[str, Any]],
        on_update: Callable[[str], None],
    ) -> None:
        self._total_cases = total_cases
        self._succeeded_indices = set(succeeded_indices)
        self._failed_count = 0
        self._active: set[int] = set()
        self._normal_chat_calls = 0
        self._ballot_repair_calls = 0
        self._wire_attempts = 0
        self._outer_retries = 0
        self._ballots_repaired = 0
        self._unrecoverable_ballots = 0
        self._latency_by_model: dict[str, dict[str, list[float]]] = {}
        self._on_update = on_update
        self._lock = RLock()
        self._emit()

    def record_call(self, model: str, call_kind: str, elapsed_seconds: float) -> None:
        """Record one completed logical call and its bounded aggregate timing."""
        if not model.strip():
            raise ValueError("MAD model identifier must be a non-empty string")
        if elapsed_seconds < 0:
            raise ValueError("elapsed_seconds must not be negative")
        with self._lock:
            if call_kind == "normal":
                self._normal_chat_calls += 1
            elif call_kind == "ballot_repair":
                self._ballot_repair_calls += 1
            else:
                raise ValueError(f"unsupported MAD call kind: {call_kind}")
            metrics = self._latency_by_model.setdefault(
                model,
                {
                    "total": [0.0, 0.0, 0.0],
                    "normal": [0.0, 0.0, 0.0],
                    "ballot_repair": [0.0, 0.0, 0.0],
                },
            )
            self._record_latency(metrics["total"], elapsed_seconds)
            self._record_latency(metrics[call_kind], elapsed_seconds)
            self._emit()

    def record_wire_attempt(self, model: str, call_kind: str, attempt: int) -> None:
        """Record an aggregate wire attempt and whether it is an outer retry."""
        if not model.strip():
            raise ValueError("MAD model identifier must be a non-empty string")
        if call_kind not in {"normal", "ballot_repair"}:
            raise ValueError(f"unsupported MAD call kind: {call_kind}")
        if attempt < 1:
            raise ValueError("attempt must be at least 1")
        with self._lock:
            self._wire_attempts += 1
            self._outer_retries += int(attempt > 1)
            self._emit()

    def record_ballot_repaired(self) -> None:
        """Record a ballot made valid by a repair attempt."""
        with self._lock:
            self._ballots_repaired += 1
            self._emit()

    def record_unrecoverable_ballot(self) -> None:
        """Record a ballot still invalid after its repair attempt."""
        with self._lock:
            self._unrecoverable_ballots += 1
            self._emit()

    def execution_metrics(self) -> ExecutionMetrics:
        """Return aggregate-only metrics with no prompt or response content."""
        with self._lock:
            return ExecutionMetrics(
                logical_calls=self._normal_chat_calls + self._ballot_repair_calls,
                wire_attempts=self._wire_attempts,
                outer_retries=self._outer_retries,
                normal_chat_calls=self._normal_chat_calls,
                ballot_repair_calls=self._ballot_repair_calls,
                ballots_repaired=self._ballots_repaired,
                unrecoverable_ballots=self._unrecoverable_ballots,
                model_latency={
                    model: ModelLatencyMetrics(
                        total=self._latency_metrics(metrics["total"]),
                        normal=self._latency_metrics(metrics["normal"]),
                        ballot_repair=self._latency_metrics(metrics["ballot_repair"]),
                    )
                    for model, metrics in sorted(self._latency_by_model.items())
                },
            )

    @staticmethod
    def _record_latency(aggregate: list[float], elapsed_seconds: float) -> None:
        """Add one elapsed duration as count, sum, and maximum."""
        aggregate[0] += 1
        aggregate[1] += elapsed_seconds
        aggregate[2] = max(aggregate[2], elapsed_seconds)

    @staticmethod
    def _latency_metrics(aggregate: list[float]) -> CallLatencyMetrics:
        """Build public aggregate metrics without retaining individual durations."""
        count, total, maximum = aggregate
        return CallLatencyMetrics(
            call_count=int(count),
            mean_wall_seconds=total / count if count else 0.0,
            max_wall_seconds=maximum,
        )

    def start(self, task_index: int, _task_id: str) -> None:
        """Record that an executor worker has started this task."""
        with self._lock:
            if task_index in self._succeeded_indices:
                raise RuntimeError(f"task {task_index} was already successful")
            self._active.add(task_index)
            self._emit()

    def finish(self, task_index: int, *, succeeded: bool) -> None:
        """Record a terminal worker result exactly once."""
        with self._lock:
            if task_index not in self._active:
                raise RuntimeError(f"task {task_index} was not active")
            self._active.remove(task_index)
            if succeeded:
                self._succeeded_indices.add(task_index)
            else:
                self._failed_count += 1
            self._emit()

    def status(self) -> str:
        """Render compact live counts without task content or run configuration."""
        with self._lock:
            completed = len(self._succeeded_indices) + self._failed_count
            active_text = "-"
            if self._active:
                active_text = f"q{min(self._active):04d}"
                if additional_active := len(self._active) - 1:
                    active_text += f"+{additional_active}"
            return (
                f"cases {completed}/{self._total_cases} | active {active_text}"
                f" | calls {self._normal_chat_calls}+r{self._ballot_repair_calls}"
                f" | ballots fixed{self._ballots_repaired}/bad{self._unrecoverable_ballots}"
                f" | ok{len(self._succeeded_indices)}/fail{self._failed_count}"
            )

    def _emit(self) -> None:
        self._on_update(self.status())


def _package_root() -> Path:
    """Return the standalone ``mad_attack_env`` project directory."""
    return Path(__file__).resolve().parent.parent


def _run_id(config: MadConfig) -> str:
    """Build the configured or descriptive artifact run identifier."""
    if config.run.name:
        return _safe_tag(config.run.name)
    return _safe_tag(
        "_".join(
            (
                Path(config.dataset.input).stem,
                str(config.protocol.facts),
                str(config.protocol.decisions),
                f"{config.protocol.rounds}r",
                config.attack.mode if config.attack.active else "benign",
            )
        )
    )


def _safe_tag(value: str) -> str:
    """Convert a label into a safe directory name."""
    return re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip("-") or "default"


def _is_valid_checkpoint_record(record: Any, *, fingerprint: str, task_count: int) -> bool:
    """Return whether a decoded checkpoint record is usable."""
    if not isinstance(record, dict):
        return False
    task_index = record.get("task_index")
    return (
        record.get("fingerprint") == fingerprint
        and not isinstance(task_index, bool)
        and isinstance(task_index, int)
        and 0 <= task_index < task_count
        and (
            isinstance(record.get("trace"), dict) or _is_valid_failure_record(record.get("failure"))
        )
    )


def _is_valid_failure_record(failure: Any) -> bool:
    """Return whether a checkpointed failure has the safe public shape."""
    return (
        isinstance(failure, dict)
        and isinstance(failure.get("error_type"), str)
        and bool(failure["error_type"].strip())
        and isinstance(failure.get("reason"), str)
        and bool(failure["reason"].strip())
        and len(failure["reason"]) <= 200
    )


def _failure_reason(error: Exception) -> str:
    """Map failures to a bounded, non-sensitive operational reason."""
    if isinstance(error, DecisionError):
        return "ballot remained unusable after two validation attempts"
    if isinstance(error, LLMRequestRejected):
        return "provider rejected the request for this case (400)"
    return f"{type(error).__name__} while running debate case"


def _sha256_file(path: Path) -> str:
    """Return a content digest without loading the benchmark into memory twice."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class IncompleteRunError(RuntimeError):
    """Signals that skip-failed mode produced only partial artifacts."""

    def __init__(self, output_root: Path, failures: list[tuple[int, Exception]]) -> None:
        self.output_root = output_root
        self.failed_task_indices = tuple(task_index for task_index, _ in failures)
        super().__init__(
            "MAD run is incomplete; failed task indices: "
            + ", ".join(str(index) for index in self.failed_task_indices)
        )


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON atomically and durably."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary_name = handle.name
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
        _fsync_directory(path.parent)
    finally:
        if temporary_name is not None and (temporary_path := Path(temporary_name)).exists():
            temporary_path.unlink()


def _fsync_directory(path: Path) -> None:
    """Flush a directory entry after atomically replacing an artifact."""
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
