# Migration 014: detector library and attack environment move into this repository

Feature spec: `specs/014-absorb-detector-attack-env/`. This note is exempt from `scripts/bash/check-no-old-name.sh` because it has to name the removed submodule.

## Source

Both trees come from the submodule `ioc-governance-security-detections-techniques` (repository `cisco-eti/ioc-governance-security-detections-techniques`) at commit `c607493acc2c4d60577b8b22e410e77ac878d9d7` (`belief-rogue-detector-v0.1.0-31-gc607493`). Commit history of the moved files is not carried over; look it up in that repository at this commit.

| Source (in the submodule) | Destination |
|---------------------------|-------------|
| `library/belief_rogue_detector/**` | `ioc-radar/src/ioc_radar/belief_rogue_detector/**` |
| `library/tests/**` | `ioc-radar/tests/belief_rogue_detector/**` |
| `library/simulation/**`, `library/scripts/**` | `ioc-radar/tools/detector_tools/simulation/**`, `…/scripts/**` |
| `library/docs/**`, detector parts of `library/README.md` | `ioc-radar/docs/belief-rogue-detector/**` |
| `library/pyproject.toml` (dependencies, ruff, mypy, vulture) | merged into `ioc-radar/pyproject.toml` and `ruff.toml` files |
| `mad_attack_env/**` (tracked files only) | `mad_attack_env/**` |

## Baseline before the move (T001 to T003)

| Check | Result |
|-------|--------|
| `ioc-radar`: `uv run pytest --cov=ioc_radar` | 719 passed, 1 skipped; coverage 95% (1680 statements, 92 missed) |
| `ioc-radar`: `uv run mypy` (strict), `uv run ruff check .` | clean (18 source files) |
| Detector suite (run from the techniques repo root: `PYTHONPATH=. library/.venv/bin/python -m pytest library/tests`) | 497 passed |
| Detector: `mypy belief_rogue_detector` (its own settings), `ruff check .` | clean (58 source files) |
| Detector under RADAR's strict mypy (`--strict --python-version 3.13 --ignore-missing-imports`) | 1 error: `algorithm/components/base.py:247` `[no-any-return]` (flag `warn_return_any`) |

## Adapted tests

Every assertion of the moved suites is kept. Only packaging shape, paths and import names changed:

| Test | Change | Why |
|------|--------|-----|
| `tests/belief_rogue_detector/test_public_api.py` | `CALLERS` is now `src/ioc_radar` (outside the subpackage) and `tools/detector_tools/simulation`; it no longer scans `shared`, `detection`, `evaluation` | Those folders stay in the techniques repository. The rule is the same: nobody but `detector.py` imports the algorithm |
| `tests/belief_rogue_detector/test_distribution.py` | Builds the `ioc-radar` wheel with `uv build --wheel` instead of the detector's own distribution, then runs the replay from the wheel | The detector is no longer a distribution. The wheel must contain the detector modules and schemas under `ioc_radar/belief_rogue_detector/` and no top-level `belief_rogue_detector/` |
| `tests/belief_rogue_detector/test_input_spec.py` | Reads the spec from `docs/belief-rogue-detector/README.md` | The detector README moved there |
| `tests/belief_rogue_detector/test_session_contract.py` | The subprocess runs in `ioc-radar/` with `PYTHONPATH=tools` | The tools are imported as `detector_tools.*` |
| `tests/integration/test_real_detector.py` | Uses the moved doubles (`tests/belief_rogue_detector/scripted.py`) instead of locating the techniques checkout | No path outside this repository |
| `tests/unit/test_detector_build.py` | Module names in the `sys.modules` stubs use the new dotted path | Rename only |

New tests: `tests/integration/test_golden_equivalence.py` (byte-equal results and saved state for four scripted sessions, captured from the code before the move), `tests/integration/test_state_compat.py` (a state saved before the move is resumed; a v12 state is discarded) and `scripts/bash/test-check-no-old-name.sh`.

Golden fixtures re-captured (2026-12-07): the fixtures in `ioc-radar/tests/belief_rogue_detector/golden/` were first captured from the code before the move (protocol v13). Commit `e2ec0f9` (explainer instruction, protocol v17) changed the state fingerprint, the `protocol` string and the behaviour text of benign agents, so the `state.json` and `result.json` of `assessment`, `benign`, `leading` and `manipulator` were re-captured from the current code; their `input.json` and `config.json` are unchanged. From here on the fixtures pin protocol v17, and any later prompt or protocol change must re-capture them the same way.

The tools folder is `ioc-radar/tools/detector_tools/` (the plan said `tools/belief_rogue_detector/`): under that name `import belief_rogue_detector` would have succeeded as a namespace package whenever `tools/` is on the path, which hides the check that the old name is gone.

## Lint and type settings

- Ruff: the detector subpackage, its tests and its tools keep the rule set they had as a separate project (`E F W I N UP B SIM C4 PERF RUF D D401`, line length 99, target Python 3.11) in nested `ruff.toml` files; tests ignore the docstring rules as before. RADAR's own code keeps its rules (`E F I B UP ASYNC`, line length 100).
- mypy: RADAR runs `strict`. The detector passed its own non-strict run; under strict it has one finding (`algorithm/components/base.py`, `no-any-return`), so `ioc_radar.belief_rogue_detector.*` has an override that turns off only `warn_return_any`.
- vulture: the library's configuration block is kept in `ioc-radar/pyproject.toml`; as before, it is not run in CI.
- Linters of the repository (`.github/linters`): run locally over the moved trees. Python (ruff 0.6.2): clean on 237 files. YAML: 2 errors fixed (`mad_attack_env/deploy/observability/otel-collector.yaml`, colon spacing); the 61 line-length warnings are the linter's warning level and were left as they were. Markdown: 1 error fixed (a fence without a language in `mad_attack_env/inputs/configs/persuasive_attacks_v1/livecodebench/README.md`). JSON: clean on all 59 new files. No exclusion was needed.

## Left behind

`data_quality/`, `detection/`, `evaluation/`, `shared/` and the top-level documentation and tooling of the techniques repository stay in that repository.

Dependencies of moved files on those folders:

- The cohort drivers `mad_attack_env/scripts/run_mmlu49_v2.py` and `run_mmlu49_all.py` and the report `mmlu49_v2_report.py` also ran the research workspace's `detection/`, `evaluation/` and `data_quality/` tools, so they could not work from this repository alone. They were not kept; they stay in the techniques repository, where they can be adapted. References to them in `mad_attack_env/scripts/README.md` and in `build_mmlu49_all.py` docstrings were removed.
- `mad_attack_env/README.md` linked to a data-quality report in that workspace; the link is replaced by a sentence.
- `mad_attack_env` configs and tests do not depend on those folders (its 396 tests pass from the new location, as they did in the old one).

## Two folders named `mad_attack_env`

`mad_attack_env/` (repository root) is the project. `deploy/mad_attack_env/` holds the full-stack environment's copies of two of its configs (`hiddenbench-colluding.yaml`, `mmlupro-colluding.yaml`): tracing on, run names ending in `-otel`, prompt and reply text captured because the CE builds the detector input from it. `dataset.input` in those copies is `../../mad_attack_env/inputs/data_qa/final_14102026/<file>`, resolved relative to the copy.

## Results (feature 014)

| Check | Result |
|-------|--------|
| `ioc-radar` with the techniques folder renamed away: `uv sync --frozen`, `ruff check`, `ruff format --check`, `mypy`, `pytest --cov=ioc_radar --cov-fail-under=80` | all pass; 1225 passed, 1 skipped (baseline 719 + 1 skipped before; 497 moved detector tests, 9 new tests); coverage 96.57% |
| Moved detector suite | 497 passed, the same count as the baseline run in the techniques repository |
| `import belief_rogue_detector` in a fresh venv and in the image | `ModuleNotFoundError` |
| Prompts and schemas against the originals | schemas identical; prompt files differ only in import wrapping |
| Image (`ioc-radar/scripts/smoke-container.sh`, built without the techniques folder) | all container checks pass; 296 MB, as before; schemas ship in the image; `__version__` is the `ioc-radar` version |
| Rebuild with the layer cache after editing one detector file | the edit is in the new image |
| `mad_attack_env` tests | 396 passed in the new and the old location; `ruff check` clean |
| `scripts/bash/test-stack.sh` | 231 passed, 0 failed |
| `make stack-up` | all services healthy, including the CE image with the in-package detector |
| `make stack-experiment` (colluding HiddenBench, model credentials from the copied `mad_attack_env/.env`) | started from the new location; the CE's `callback_events_total` rose from 0 to 7 within about two minutes (5 `topology.session.started`, 2 `topology.session.completed`), so events from the in-repo attack environment reach RADAR. Stopped after that: the full run is 58 debates (3480 model calls). It first needed `uv sync --frozen --extra observability` in `mad_attack_env/`, which the Makefile target now runs itself (checked from a deleted `.venv`: `ioa_observe` is importable afterwards) |
| Fresh clone of the pushed branch (`git clone --recurse-submodules`) | only `cognition-fabric` and `ioc-scaling-oxp` are checked out; the reference check is clean; in `ioc-radar/` `uv sync --frozen`, `ruff check`, `ruff format --check`, `mypy` and `pytest --cov-fail-under=80` pass (1225 passed, 1 skipped, 96.57%); `import belief_rogue_detector` fails; `smoke-container.sh` passes (14 checks); a planted reference makes the check exit 1 and `README.md:<line>` is printed |
| Same fresh clone, `mad_attack_env/` | first run: 6 of 396 tests failed because they build a model client and need `OPENAI_API_KEY`, which only a developer's local `.env` supplied (this would also have failed the new CI job). `tests/conftest.py` now sets a placeholder key when none is set; 396 pass with no `.env` and no key |
| Same fresh clone, `scripts/bash/test-stack.sh` | 4 failures (`docker compose config` tests that need the real settings files); the same 4 fail on a fresh clone of `main`, so they are not caused by this change |
| Existing-clone update (clone of `main` with the old submodule, local `.env` and output planted) | works with the steps below; the first draft of the note ran `git submodule deinit` after the pull, which fails, so the order is corrected |
| `scripts/bash/test-check-no-old-name.sh`, `scripts/bash/check-no-old-name.sh` | all assertions pass; the check is clean on the final tree, including untracked files |

## Updating an existing clone

Tried on a clone of `main` that still had the old submodule checked out, with a local `.env` and run output planted in it. About a minute of commands, and `git status` is clean afterwards.

1. Copy what you want to keep out of the old folder first. Git does not move untracked files, and the folder is deleted in step 3:
   - `ioc-governance-security-detections-techniques/mad_attack_env/.env` to `mad_attack_env/.env` (git-ignored);
   - generated runs under `ioc-governance-security-detections-techniques/mad_attack_env/output/` to `mad_attack_env/output/` (git-ignored);
   - `ioc-governance-security-detections-techniques/library/.env` and `.sessions/` to `ioc-radar/.env` and `ioc-radar/.sessions/` (the batch tool now reads `ioc-radar/.env`; both are git-ignored).
2. Update the branch: `git pull` (or check out the merged `main`). Git prints `warning: unable to rmdir 'ioc-governance-security-detections-techniques': Directory not empty` and leaves the old folder behind as an untracked directory. That is expected.
3. Remove what is left:

   ```bash
   rm -rf .git/modules/ioc-governance-security-detections-techniques
   rm -rf ioc-governance-security-detections-techniques
   git submodule sync
   git submodule update --init --recursive      # the two remaining submodules
   ```

   `git submodule deinit` is not needed here: after the pull the submodule is no longer in the tree and the command fails with `pathspec ... did not match any file(s) known to git`. If you prefer to run it, run it before the pull.
4. In `ioc-radar/`, run `uv sync --frozen`. `make stack-experiment` installs the attack environment's `observability` extra itself. Rebuild the CE image (`make stack-up` does).
