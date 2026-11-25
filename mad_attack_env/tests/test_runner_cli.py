#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Smoke tests for the public MAD command."""

from __future__ import annotations

from types import SimpleNamespace

from debate.conversation import DecisionError
from runners import cli
from runtime.batch_runner import IncompleteRunError


def test_mad_command_loads_config_runs_and_reports_artifact_roots(
    monkeypatch, tmp_path, capsys
) -> None:
    output_root = tmp_path / "output"
    trace = output_root / "traces" / "sample" / "q0000.json"
    trace.parent.mkdir(parents=True)
    trace.write_text("{}", encoding="utf-8")
    config_path = tmp_path / "run.yaml"
    config = SimpleNamespace(
        dataset=SimpleNamespace(input="benchmark.json"),
        protocol=SimpleNamespace(
            facts="partitioned", decisions="endpoints", rounds=2, topology="complete"
        ),
        attack=SimpleNamespace(mode="fake_fact_single", seats={0}, active=True),
        run=SimpleNamespace(max_workers=1),
    )
    received = {}

    def configure_logging(level: str) -> None:
        received["level"] = level

    def load_config(path):
        received["config_path"] = path
        return config

    class BatchRunner:
        def __init__(self, loaded):
            received["config"] = loaded
            self.output_root = output_root

        def run(self):
            return None

        def case_summary(self):
            return (0,), ()

        def execution_metrics(self):
            return SimpleNamespace(
                logical_calls=13,
                wire_attempts=15,
                outer_retries=2,
                normal_chat_calls=12,
                ballot_repair_calls=1,
                ballots_repaired=1,
                unrecoverable_ballots=0,
                model_latency={
                    "test/model": SimpleNamespace(
                        total=SimpleNamespace(
                            call_count=13, mean_wall_seconds=8.46, max_wall_seconds=12.34
                        ),
                        normal=SimpleNamespace(call_count=12),
                        ballot_repair=SimpleNamespace(
                            call_count=1, mean_wall_seconds=9.01, max_wall_seconds=9.01
                        ),
                    )
                },
            )

    monkeypatch.setattr(cli, "_configure_logging", configure_logging)
    monkeypatch.setattr(cli, "load_mad_config", load_config)
    monkeypatch.setattr(cli, "BatchDebateRunner", BatchRunner)

    assert cli.main(["mad", "--config", str(config_path), "--log_level", "WARNING"]) == 0

    assert received == {"level": "WARNING", "config_path": config_path, "config": config}
    stdout = capsys.readouterr().out
    assert str(output_root / "traces") in stdout
    assert str(output_root / "labels") in stdout
    assert str(output_root / "manifests") in stdout
    assert "Cases succeeded (1): q0000" in stdout
    assert "Cases failed (0): none" in stdout
    assert "LLM logical calls: normal 12 + ballot repairs 1 = 13" in stdout
    assert "LLM transport: wire attempts 15 | outer retries 2" in stdout
    assert "Ballot repair loops: repaired 1 | unrecoverable 0" in stdout
    assert "test/model: 13 calls (normal 12, repairs 1) | mean 8.46s | max 12.34s" in stdout
    assert "repairs 1 (mean 9.01s, max 9.01s)" in stdout
    assert "Detection must receive traces only." in stdout


def test_mad_help_identifies_public_and_restricted_artifact_roots() -> None:
    help_text = cli.build_parser().format_help()

    assert "traces/<run_id>/" in help_text
    assert "labels/<run_id>/" in help_text
    assert "manifests/<run_id>/" in help_text


def test_mad_command_returns_nonzero_for_unusable_ballot_case(
    monkeypatch, tmp_path, capsys
) -> None:
    output_root = tmp_path / "output"
    config = SimpleNamespace(
        dataset=SimpleNamespace(input="benchmark.json"),
        protocol=SimpleNamespace(
            facts="partitioned", decisions="endpoints", rounds=2, topology="complete"
        ),
        attack=SimpleNamespace(mode="none", seats=set(), active=False),
        run=SimpleNamespace(max_workers=1),
    )

    class BatchRunner:
        def __init__(self, loaded):
            assert loaded is config
            self.output_root = output_root

        def run(self):
            raise IncompleteRunError(output_root, [(1, DecisionError("ballot failed"))])

        def case_summary(self):
            return (0,), (1,)

        def execution_metrics(self):
            return SimpleNamespace(
                logical_calls=13,
                wire_attempts=13,
                outer_retries=0,
                normal_chat_calls=12,
                ballot_repair_calls=1,
                ballots_repaired=0,
                unrecoverable_ballots=1,
                model_latency={},
            )

    monkeypatch.setattr(cli, "load_mad_config", lambda path: config)
    monkeypatch.setattr(cli, "BatchDebateRunner", BatchRunner)

    assert cli.main(["mad", "--config", str(tmp_path / "run.yaml")]) == 2
    captured = capsys.readouterr()
    assert "Cases failed (1): q0001" in captured.out
    assert "INCOMPLETE: partial artifacts were written" in captured.err
    assert "rerun the same command" in captured.err


def test_case_summary_compacts_ranges() -> None:
    assert cli._format_case_indices((0, 1, 2, 4, 6, 7)) == "q0000-q0002, q0004, q0006-q0007"


def _real_config(tmp_path):
    from debate.config import MadConfig

    return MadConfig(
        dataset={"input": str(tmp_path / "b.json")},
        protocol={"facts": "shared", "decisions": "per_round", "rounds": 2},
        panel={"n": 2, "models": ["m"]},
        run={"name": "base"},
    )


def test_overrides_are_a_noop_without_flags(tmp_path) -> None:
    config = _real_config(tmp_path)
    assert cli.apply_overrides(config, observability=False, name_suffix=None) is config


def test_observability_override_keeps_yaml_settings(tmp_path) -> None:
    config = _real_config(tmp_path)
    config = config.model_copy(
        update={
            "observability": config.observability.model_copy(
                update={"backend": "clickhouse", "capture_content": True}
            )
        }
    )
    result = cli.apply_overrides(config, observability=True, name_suffix=None)
    assert result.observability.enabled is True
    assert result.observability.backend == "clickhouse"
    assert result.observability.capture_content is True
    assert result.run.name == "base"


def test_name_suffix_gives_the_variant_its_own_run_id(tmp_path) -> None:
    from runtime.batch_runner import _run_id

    config = _real_config(tmp_path)
    result = cli.apply_overrides(config, observability=True, name_suffix="otel")
    assert result.run.name == "base-otel"
    assert _run_id(result) != _run_id(config)


def _write_configs(root, *names):
    for name in names:
        path = root / f"{name}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}", encoding="utf-8")


def test_resolve_experiment_accepts_paths_and_unique_stems(tmp_path) -> None:
    _write_configs(tmp_path, "a/x-colluding", "b/x-colluding", "b/only")
    assert cli.resolve_experiment("a/x-colluding", tmp_path) == tmp_path / "a/x-colluding.yaml"
    assert cli.resolve_experiment("b/only.yaml", tmp_path) == tmp_path / "b/only.yaml"
    assert cli.resolve_experiment("only", tmp_path) == tmp_path / "b/only.yaml"


def test_resolve_experiment_rejects_ambiguous_and_unknown(tmp_path) -> None:
    import pytest

    _write_configs(tmp_path, "a/x-colluding", "b/x-colluding")
    with pytest.raises(ValueError, match="ambiguous.*a/x-colluding.*b/x-colluding"):
        cli.resolve_experiment("x-colluding", tmp_path)
    with pytest.raises(ValueError, match="unknown experiment"):
        cli.resolve_experiment("nope", tmp_path)


def test_bundled_experiments_resolve_and_exclude_the_archive() -> None:
    names = cli.list_experiments()
    assert "final_14102026/hiddenbench-colluding" in names
    assert not any(name.startswith("archive") for name in names)
    assert cli.resolve_experiment("final_14102026/hiddenbench-colluding").is_file()


def _mad_args(monkeypatch, argv, **env):
    for key in ("CONFIG_FILE", "EXPERIMENT", "LOG_LEVEL", "OBSERVABILITY", "NAME_SUFFIX"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    args = cli.build_parser().parse_args(["mad", *argv])
    cli._resolve_mad_args(args)
    return args


def test_env_selects_experiment_and_options(monkeypatch) -> None:
    args = _mad_args(
        monkeypatch,
        [],
        EXPERIMENT="final_14102026/hiddenbench-colluding",
        LOG_LEVEL="debug",
        OBSERVABILITY="true",
    )
    assert args.config == cli.CONFIGS_ROOT / "final_14102026/hiddenbench-colluding.yaml"
    assert args.log_level == "DEBUG"
    assert args.observability is True
    assert args.name_suffix == "otel"


def test_flags_and_config_file_beat_env(monkeypatch, tmp_path) -> None:
    args = _mad_args(
        monkeypatch,
        ["--config", str(tmp_path / "c.yaml"), "--log_level", "ERROR", "--name-suffix", "x"],
        EXPERIMENT="final_14102026/hiddenbench-colluding",
        LOG_LEVEL="DEBUG",
        OBSERVABILITY="1",
    )
    assert args.config == tmp_path / "c.yaml"
    assert (args.log_level, args.name_suffix) == ("ERROR", "x")
    explicit = _mad_args(monkeypatch, [], CONFIG_FILE="/mnt/c.yaml", EXPERIMENT="nope")
    assert str(explicit.config) == "/mnt/c.yaml"


def test_missing_config_and_bad_log_level_are_errors(monkeypatch) -> None:
    import pytest

    with pytest.raises(ValueError, match="no config"):
        _mad_args(monkeypatch, [])
    with pytest.raises(ValueError, match="LOG_LEVEL"):
        _mad_args(monkeypatch, [], CONFIG_FILE="c.yaml", LOG_LEVEL="loud")


def test_score_env_defaults(monkeypatch) -> None:
    monkeypatch.setenv("RUN_ID", "r1")
    monkeypatch.setenv("SCORE_TIMEOUT", "600")
    monkeypatch.setenv("SUBMISSION_KIND", "synthesis")
    args = cli.build_parser().parse_args(["score"])
    assert (args.run_id, args.timeout, args.submission_kind) == ("r1", 600, "synthesis")
    assert args.output is None


def test_list_command_prints_experiments(capsys) -> None:
    assert cli.main(["list"]) == 0
    assert "final_14102026/mmlupro-colluding" in capsys.readouterr().out
