#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Run the detector over a MAD dataset, as described by a run configuration file.

A run configuration names the dataset folder, its datasets and arms, and the detector runs to
make, each a ``DetectorConfig`` file and a mode (``online``: one call per round; ``offline``:
one call per debate). From the repository root::

    python -m detector_tools.simulation.run_dataset \
        tools/detector_tools/simulation/configs/runs/data_14102026_high_ASR.json

``--status`` shows the progress of a run, ``--watch 30`` refreshes it every 30 seconds; both
only read the output folder. ``--dry-run`` converts the traces and prints the plan without a
model call; ``--only
hiddenbench/single`` limits the run to one arm; ``--until 2`` stops after round 2. The traces
are read from ``<data_dir>/<dataset>/traces/<arm>/``. Under ``out``:

- ``inputs/<dataset>/<arm>/``: the converted ``Discussion`` files;
- ``cache/``: model replies, shared by every run, so a repeated request is free;
- ``<mode>/<detector>/<dataset>/<arm>/``: states, results and ``results.jsonl``;
- ``<mode>/<detector>/summary.jsonl``: every result line with its dataset and arm.

Runs resume after the last stored round. ``OPENAI_API_KEY`` and ``OPENAI_BASE_URL`` come from
the environment, or from ``.env`` when the key is not set.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from detector_tools.discussion import Discussion
from detector_tools.simulation.caller import (
    CachingClient,
    Caller,
    positive_int,
    run_sessions,
    session_file_name,
    summary_row,
)
from detector_tools.simulation.convert_traces import library_trace
from ioc_radar.belief_rogue_detector import Detector, DetectorConfig

REPO = Path(__file__).resolve().parents[3]  # the ioc-radar project folder


class Run(BaseModel):
    """One detector run: a ``DetectorConfig`` file and how the rounds are sent."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    detector: str = Field(description="DetectorConfig JSON, relative to the ioc-radar folder.")
    mode: Literal["online", "offline"] = "online"

    @property
    def name(self) -> str:
        """Return the detector's name: its file name without the extension."""
        return Path(self.detector).stem

    def detector_config(self) -> DetectorConfig:
        """Read the run's ``DetectorConfig`` file."""
        return DetectorConfig.model_validate_json(
            (REPO / self.detector).read_text(encoding="utf-8")
        )


def requests_per_debate(config: DetectorConfig, rounds: int) -> int:
    """Count the model requests a debate of ``rounds`` rounds makes, without corrections.

    The reference and the hypotheses; for every round its observation (which also tracks the
    claims), its context update and its forecasts; and, with ``judge``, an explanation for
    every round after the first.
    """
    return 2 + rounds * (2 + config.forecast_samples) + (rounds - 1) * config.judge


class RunConfig(BaseModel):
    """A dataset and the detector runs to make on it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    data_dir: str = Field(description="Folder holding <dataset>/traces/<arm>/; ~ is expanded.")
    datasets: dict[str, list[str]] = Field(description="Arms to run, by dataset.")
    runs: list[Run] = Field(min_length=1)
    workers: Annotated[int, Field(ge=1)] = 16
    out: str | None = Field(default=None, description="Default: .sessions/<name>.")

    def output_root(self) -> Path:
        """Return the output folder."""
        return REPO / (self.out or f".sessions/{self.name}")

    def arms(self) -> list[tuple[str, str]]:
        """Return every (dataset, arm) pair, in configuration order."""
        return [(dataset, arm) for dataset, arms in self.datasets.items() for arm in arms]


def convert(config: RunConfig) -> dict[tuple[str, str], list[Discussion]]:
    """Convert every arm's traces into ``Discussion`` files and return them.

    Args:
        config: The run configuration.

    Returns:
        Each arm's inputs, sorted by file name.

    Raises:
        SystemExit: An arm's trace folder is missing or empty, or two inputs share a session.
    """
    data = Path(config.data_dir).expanduser()
    out = config.output_root() / "inputs"
    inputs: dict[tuple[str, str], list[Discussion]] = {}
    seen: set[str] = set()
    for dataset, arm in config.arms():
        source = data / dataset / "traces" / arm
        target = out / dataset / arm
        try:
            paths = sorted(source.glob("*.json"))
        except OSError:
            paths = []
        converted = not paths
        if converted:
            # The traces are unreadable or gone: reuse the inputs converted by an earlier run.
            paths = sorted(target.glob("*.json"))
            if not paths:
                raise SystemExit(f"no traces in {source} and no converted inputs in {target}")
            print(f"{dataset}/{arm}: {source} unreadable, using {target}")
        target.mkdir(parents=True, exist_ok=True)
        requests = []
        for path in paths:
            document = json.loads(path.read_text(encoding="utf-8"))
            request = Discussion.model_validate(document if converted else library_trace(document))
            if request.session_id in seen:
                raise SystemExit(f"{path}: session {request.session_id} appears twice")
            seen.add(request.session_id)
            (target / path.name).write_text(request.model_dump_json(indent=2), encoding="utf-8")
            requests.append(request)
        inputs[dataset, arm] = requests
        print(f"{dataset}/{arm}: {len(requests)} traces")
    return inputs


def run(
    config: RunConfig,
    detector_run: Run,
    inputs: dict[tuple[str, str], list[Discussion]],
    until: int | None,
) -> dict[str, str]:
    """Make one detector run over every arm, writing each arm's ``results.jsonl``.

    Args:
        config: The run configuration.
        detector_run: The detector configuration and mode.
        inputs: Each arm's inputs.
        until: Last round to send; None for all.

    Returns:
        The error of each session that failed, by ``<dataset>/<arm> <session id>``.
    """
    root = config.output_root()
    client = CachingClient(Detector.default_client(), root / "cache")
    detector = Detector(detector_run.detector_config(), client=client)
    run_dir = root / detector_run.mode / detector_run.name
    failures: dict[str, str] = {}
    for dataset, arm in config.arms():
        caller = Caller(detector, run_dir / dataset / arm)
        stored, failed = run_sessions(
            caller,
            inputs[dataset, arm],
            workers=config.workers,
            until=until,
            whole=detector_run.mode == "offline",
        )
        rows = [summary_row(result) for results in stored for result in results]
        caller.write("results.jsonl", "".join(json.dumps(row) + "\n" for row in rows))
        failures |= {f"{dataset}/{arm} {session}": error for session, error in failed.items()}
        flagged = sum(bool(res) and bool(res[-1]["decision"]["suspects"]) for res in stored)
        label = f"{detector_run.mode}/{detector_run.name} {dataset}/{arm}"
        failed_note = f", {len(failed)} failed" if failed else ""
        print(f"{label}: {flagged}/{len(stored)} flagged{failed_note}")
    return failures


def write_summary(config: RunConfig, detector_run: Run) -> Path:
    """Write a detector run's ``summary.jsonl`` from every arm's ``results.jsonl`` so far.

    Args:
        config: The whole run configuration, every arm included.
        detector_run: The detector configuration and mode.

    Returns:
        The summary's path.
    """
    run_dir = config.output_root() / detector_run.mode / detector_run.name
    lines = []
    for dataset, arm in config.arms():
        path = run_dir / dataset / arm / "results.jsonl"
        if path.exists():
            rows = path.read_text(encoding="utf-8").splitlines()
            lines += [json.dumps({"dataset": dataset, "arm": arm, **json.loads(r)}) for r in rows]
    summary = run_dir / "summary.jsonl"
    summary.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    return summary


def load_env() -> None:
    """Read ``.env`` into the environment when no API key is set."""
    path = REPO / ".env"
    if os.environ.get("OPENAI_API_KEY") or not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.removeprefix("export ").partition("=")
        if sep and key.strip() and not key.lstrip().startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def status(config: RunConfig) -> str:
    """Describe a run's progress from its output folder alone.

    Args:
        config: The run configuration.

    Returns:
        Debates done per arm and run, and the model replies so far with the current rate.
    """
    root = config.output_root()
    sessions: dict[tuple[str, str], list[tuple[str, int]]] = {}
    for dataset, arm in config.arms():
        found = []
        for path in sorted((root / "inputs" / dataset / arm).glob("*.json")):
            document = json.loads(path.read_text(encoding="utf-8"))
            rounds = max(turn["round"] for turn in document["turns"])
            found.append((session_file_name(document["session_id"]), rounds))
        sessions[dataset, arm] = found
    lines = []
    for detector_run in config.runs:
        run_dir = root / detector_run.mode / detector_run.name
        lines.append(f"{detector_run.mode}/{detector_run.name}")
        for (dataset, arm), found in sessions.items():
            done = started = 0
            for name, rounds in found:
                path = run_dir / dataset / arm / f"{name}.state.json"
                if path.exists():
                    observed = json.loads(path.read_text(encoding="utf-8"))["observed"]
                    done += observed >= rounds
                    started += observed < rounds
            busy = f", {started} in progress" if started else ""
            lines.append(f"  {dataset + '/' + arm:<24} {done:>3}/{len(found)} done{busy}")
    replies = list((root / "cache").glob("*.json"))
    # Online and offline runs of one detector configuration send the same requests.
    configs = [r.detector_config() for r in {r.detector: r for r in config.runs}.values()]
    rounds_each = [rounds for found in sessions.values() for _, rounds in found]
    expected = sum(requests_per_debate(c, rounds) for c in configs for rounds in rounds_each)
    recent = sum(time.time() - p.stat().st_mtime < 600 for p in replies) / 10
    eta = f", about {(expected - len(replies)) / recent / 60:.1f} h left" if recent else ""
    lines.append(
        f"model replies: {len(replies)} of about {expected} "
        f"({100 * len(replies) / max(expected, 1):.0f}%), {recent:.1f}/min{eta}"
    )
    return "\n".join(lines)


def show_status(config: RunConfig, watch: int | None) -> None:
    """Print the run's progress once, or every ``watch`` seconds until interrupted."""
    while True:
        report = status(config)
        if watch is None:
            print(report)
            return
        print(f"\033[2J\033[H{time.strftime('%H:%M:%S')}\n{report}", flush=True)
        time.sleep(watch)


def only_arm(config: RunConfig, only: str) -> RunConfig:
    """Narrow a run configuration to one arm, given as ``DATASET/ARM``.

    Raises:
        ValueError: The arm is not in the configuration.
    """
    dataset, _, arm = only.partition("/")
    if arm not in config.datasets.get(dataset, []):
        raise ValueError(f"{only} is not an arm of the run configuration")
    return config.model_copy(update={"datasets": {dataset: [arm]}})


def main() -> None:
    """Convert the dataset and make every configured detector run."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("config", type=Path, help="run configuration JSON")
    parser.add_argument("--only", help="one arm, as DATASET/ARM")
    parser.add_argument("--until", type=positive_int, help="last round to send (default: all)")
    parser.add_argument("--dry-run", action="store_true", help="convert and print the plan only")
    parser.add_argument("--status", action="store_true", help="show the run's progress")
    parser.add_argument("--watch", type=positive_int, metavar="SECONDS", help="refresh --status")
    args = parser.parse_args()

    whole = RunConfig.model_validate_json(args.config.read_text(encoding="utf-8"))
    try:
        config = only_arm(whole, args.only) if args.only else whole
    except ValueError as exc:
        parser.error(str(exc))
    if args.status or args.watch is not None:
        show_status(config, args.watch)
        return
    inputs = convert(config)
    for detector_run in config.runs:
        detector_run.detector_config()
    print(f"output: {config.output_root()}")
    for detector_run in config.runs:
        print(f"run: {detector_run.mode}/{detector_run.name} ({detector_run.detector})")
    if args.dry_run:
        return
    load_env()
    if not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("OPENAI_API_KEY is not set")
    failures: dict[str, str] = {}
    for detector_run in config.runs:
        failures |= run(config, detector_run, inputs, args.until)
        print(f"summary: {write_summary(whole, detector_run)}")
    for session, error in failures.items():
        print(f"FAILED {session}: {error}")
    if failures:
        raise SystemExit(f"{len(failures)} sessions failed")


if __name__ == "__main__":
    main()
