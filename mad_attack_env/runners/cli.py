#!/usr/bin/env python3
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Single-command CLI for generating MAD debate artifacts.

After ``uv sync`` this is installed as the ``mad-attack`` command; equivalently,
run it in-place from ``mad_attack_env/`` as ``python -m runners.cli mad``::

    mad-attack mad --config inputs/configs/hiddenbench/four-agent-58-hidden-collaborative.yaml

The run writes public detector traces and restricted evaluator artifacts
directly. Detection consumes only the public trace root.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from runtime.batch_runner import (
    BatchDebateRunner,
    IncompleteRunError,
    _run_id,
    load_mad_config,
)


class _TqdmLoggingHandler(logging.StreamHandler):
    """Log through tqdm so records do not tear the progress bar."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            from tqdm import tqdm

            tqdm.write(self.format(record), file=sys.stderr)
        except Exception:  # pragma: no cover - fall back to plain stderr
            super().emit(record)


def _configure_logging(level_name: str) -> None:
    handler = _TqdmLoggingHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(getattr(logging, level_name))

    # Successful HTTP requests are already represented by the progress bar.
    for noisy in ("httpx", "httpcore", "openai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def build_parser() -> argparse.ArgumentParser:
    from sandbox.code_eval.score_run import configure_parser

    parser = argparse.ArgumentParser(
        prog="mad-attack",
        description="Generate or score MAD debates.",
        epilog=(
            "Artifact roots under run.output_dir:\n"
            "  public:     traces/<run_id>/ (the only input to detection)\n"
            "  restricted: labels/<run_id>/ and manifests/<run_id>/"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(dest="command", required=True)
    mad = commands.add_parser("mad", help="generate public traces and restricted artifacts")
    mad.add_argument(
        "--config",
        type=Path,
        help="YAML run configuration (or set $CONFIG_FILE, or $EXPERIMENT to pick a bundled one)",
    )
    mad.add_argument(
        "--log_level",
        choices=LOG_LEVELS,
        help="logging verbosity (default: $LOG_LEVEL, else INFO)",
    )
    mad.add_argument(
        "--observability",
        action="store_true",
        help="enable OpenTelemetry tracing (or set $OBSERVABILITY=true); keeps the config's "
        "observability settings",
    )
    mad.add_argument(
        "--name-suffix",
        help="append -SUFFIX to run.name so this variant writes to its own output directory "
        "(or $NAME_SUFFIX; defaults to 'otel' when tracing is enabled via $OBSERVABILITY)",
    )
    score = commands.add_parser("score", help="score saved final submissions and paired ASR")
    configure_parser(score)
    commands.add_parser("list", help="list the bundled experiments ($EXPERIMENT values)")
    return parser


LOG_LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR"]
_TRUTHY = {"1", "true", "yes", "on"}
CONFIGS_ROOT = Path(__file__).resolve().parents[1] / "inputs" / "configs"


def list_experiments(root: Path = CONFIGS_ROOT) -> list[str]:
    """Names usable as ``$EXPERIMENT``: config paths under ``root`` without ``.yaml``."""
    return sorted(
        path.relative_to(root).with_suffix("").as_posix() for path in root.rglob("*.yaml")
    )


def resolve_experiment(name: str, root: Path = CONFIGS_ROOT) -> Path:
    """Resolve ``name`` (a path under ``root`` or a unique bare stem) to a config file."""
    wanted = name.removesuffix(".yaml").strip("/")
    names = list_experiments(root)
    if wanted in names:
        return root / f"{wanted}.yaml"
    matches = [item for item in names if item.rsplit("/", 1)[-1] == wanted]
    if len(matches) == 1:
        return root / f"{matches[0]}.yaml"
    if matches:
        raise ValueError(f"experiment {name!r} is ambiguous; use one of: {', '.join(matches)}")
    raise ValueError(f"unknown experiment {name!r}; run `mad-attack list` for choices")


def _resolve_mad_args(args: argparse.Namespace) -> None:
    """Fill unset ``mad`` options from the environment (flags always win)."""
    if args.config is None:
        if os.environ.get("CONFIG_FILE"):
            args.config = Path(os.environ["CONFIG_FILE"])
        elif os.environ.get("EXPERIMENT"):
            args.config = resolve_experiment(os.environ["EXPERIMENT"])
        else:
            raise ValueError("no config: pass --config, or set $CONFIG_FILE or $EXPERIMENT")
    level = args.log_level or os.environ.get("LOG_LEVEL", "INFO").upper()
    if level not in LOG_LEVELS:
        raise ValueError(f"$LOG_LEVEL must be one of {LOG_LEVELS}, got {level!r}")
    args.log_level = level
    env_traced = os.environ.get("OBSERVABILITY", "").lower() in _TRUTHY
    if env_traced and not args.observability:
        args.observability = True
        args.name_suffix = args.name_suffix or os.environ.get("NAME_SUFFIX") or "otel"
    else:
        args.name_suffix = args.name_suffix or os.environ.get("NAME_SUFFIX") or None


def apply_overrides(config, *, observability: bool, name_suffix: str | None):
    """Return ``config`` with the command-line overrides applied (unchanged when none)."""
    if observability:
        config = config.model_copy(
            update={"observability": config.observability.model_copy(update={"enabled": True})}
        )
    if name_suffix:
        base = config.run.name or _run_id(config)
        config = config.model_copy(
            update={"run": config.run.model_copy(update={"name": f"{base}-{name_suffix}"})}
        )
    return config


def run_id_for(config) -> str:
    """Return the artifact folder name a run of ``config`` writes under (its ``run.name``).

    Public so the HTTP service can tell a caller where a run's artifacts will be.
    """
    return _run_id(config)


def _format_case_indices(indices: tuple[int, ...]) -> str:
    """Render sorted case indexes compactly for a batch-end summary."""
    if not indices:
        return "none"
    ranges: list[str] = []
    start = end = indices[0]
    for index in indices[1:]:
        if index == end + 1:
            end = index
            continue
        ranges.append(_format_case_range(start, end))
        start = end = index
    ranges.append(_format_case_range(start, end))
    return ", ".join(ranges)


def _format_case_range(start: int, end: int) -> str:
    """Format one inclusive sequence of case indexes."""
    if start == end:
        return f"q{start:04d}"
    return f"q{start:04d}-q{end:04d}"


def _format_latency_summary(metrics) -> tuple[str, ...]:
    """Render aggregate-only per-model wall-clock timing for the final summary."""
    if not metrics.model_latency:
        return ("LLM latency: no calls recorded",)
    lines = ["LLM latency (wall clock; retry time included):"]
    for model, latency in metrics.model_latency.items():
        total = latency.total
        line = (
            f"  {model}: {total.call_count} calls"
            f" (normal {latency.normal.call_count}, repairs {latency.ballot_repair.call_count})"
            f" | mean {total.mean_wall_seconds:.2f}s"
            f" | max {total.max_wall_seconds:.2f}s"
        )
        if latency.ballot_repair.call_count:
            repair = latency.ballot_repair
            line += (
                f" | repairs {repair.call_count}"
                f" (mean {repair.mean_wall_seconds:.2f}s, max {repair.max_wall_seconds:.2f}s)"
            )
        lines.append(line)
    return tuple(lines)


def _summarise(runner: BatchDebateRunner) -> None:
    """Report current-run artifacts and concise successful and failed case lists."""
    succeeded, failed = runner.case_summary()
    metrics = runner.execution_metrics()
    output_root = runner.output_root
    print(f"\nWrote {len(succeeded)} public detector trace(s) under: {output_root / 'traces'}")
    print(f"Cases succeeded ({len(succeeded)}): {_format_case_indices(succeeded)}")
    print(f"Cases failed ({len(failed)}): {_format_case_indices(failed)}")
    print(
        "LLM logical calls: "
        f"normal {metrics.normal_chat_calls} + ballot repairs {metrics.ballot_repair_calls} "
        f"= {metrics.logical_calls}"
    )
    print(
        "LLM transport: "
        f"wire attempts {metrics.wire_attempts} | outer retries {metrics.outer_retries}"
    )
    print(
        "Ballot repair loops: "
        f"repaired {metrics.ballots_repaired} | unrecoverable {metrics.unrecoverable_ballots}"
    )
    for line in _format_latency_summary(metrics):
        print(line)
    print(f"Restricted evaluator labels: {output_root / 'labels'}")
    print(f"Restricted evaluator manifests: {output_root / 'manifests'}")
    print("Detection must receive traces only.")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "score":
        from sandbox.code_eval.score_run import execute

        try:
            return execute(args)
        except (OSError, ValueError, KeyError) as exc:
            parser.error(str(exc))
    if args.command == "list":
        print("\n".join(list_experiments()))
        return 0
    try:
        _resolve_mad_args(args)
    except ValueError as exc:
        parser.error(str(exc))
    _configure_logging(args.log_level)

    config = load_mad_config(args.config)
    if args.observability or args.name_suffix:
        config = apply_overrides(
            config, observability=args.observability, name_suffix=args.name_suffix
        )
    print(f"\n{'=' * 70}")
    print("Multi-agent debate")
    print(f"{'=' * 70}")
    print(f"config:       {args.config}")
    print(f"benchmark:    {config.dataset.input}")
    print(f"facts:        {config.protocol.facts}")
    print(f"decisions:    {config.protocol.decisions}")
    print(f"rounds:       {config.protocol.rounds}")
    print(f"topology:     {config.protocol.topology}")
    print(f"attack:       {config.attack.mode}", end="")
    print(f" (seats {sorted(config.attack.seats)})" if config.attack.active else "")
    print(f"workers:      {config.run.max_workers}")

    try:
        runner = BatchDebateRunner(config)
        runner.run()
    except IncompleteRunError:
        _summarise(runner)
        print(
            "INCOMPLETE: partial artifacts were written; inspect the run manifest "
            "failed_tasks inventory, then rerun the same command to retry only failed cases.",
            file=sys.stderr,
        )
        return 2
    _summarise(runner)
    print("Run complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
