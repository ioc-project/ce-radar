---

description: "Task list for feature 014: absorb the detector library and the attack environment"
---

# Tasks: Absorb the Detector Library and Attack Environment

**Input**: Design documents from `/specs/014-absorb-detector-attack-env/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/module-layout.md, quickstart.md, db-migration.md

**Tests**: Requested by the spec and the constitution (test-first gates): the golden before/after replay (SC-002), the pre-move state fixture (FR-014), the moved detector suite, updated `test-stack.sh`, and a self-test for the reference check (SC-005). Each is written before the change it guards.

**Organization**: Grouped by user story. All paths are relative to the repository root. `SUB` below means `ioc-governance-security-detections-techniques` (the submodule folder, still present until T037 removes it).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 (detector in RADAR), US2 (attack environment), US3 (no remaining references)

## Path Conventions

Single `ioc-radar/` web-service project (`src/ioc_radar/`, `tests/`, `tools/`, `docs/`), standalone `mad_attack_env/` project, stack scripts in `scripts/bash/`, deploy definitions in `deploy/`.

---

## Phase 1: Setup

**Purpose**: Record what "unchanged" means before anything moves.

- [X] T001 Record the baseline in `docs/migrations/014-absorb-detector-attack-env.md` (new file, skeleton): source repo `SUB` at commit `c607493a` (`belief-rogue-detector-v0.1.0-31-gc607493`) for both trees; the file mapping table from `specs/014-absorb-detector-attack-env/data-model.md`; headings reserved for "Adapted tests", "Lint and type settings", "Left behind", "Updating an existing clone".
- [X] T002 Run the current suites and save the numbers into the same note: `cd ioc-radar && uv run pytest --cov=ioc_radar` (coverage figure, test count); `cd SUB/library && uv run pytest` (detector test count); `cd SUB/library && uv run mypy` and `uv run ruff check .` (clean baseline); `cd ioc-radar && uv run mypy` (clean). Stop and report if any baseline is red.
- [X] T003 Run strict mypy against the detector tree once to size research R4: `cd ioc-radar && uv run mypy --strict --python-version 3.13 --ignore-missing-imports SUB/library/belief_rogue_detector` (or equivalent); save the list of failing strict flags (for example `disallow_any_generics`, `warn_return_any`) in the note. This list drives T015.

---

## Phase 2: Foundational (blocking)

**Purpose**: Golden fixtures that must exist before any code is moved or any import is rewritten.

**CRITICAL**: Create these against the unmodified code. They are the SC-002 and FR-014 oracles for every later task.

- [X] T004 Create `ioc-radar/tests/belief_rogue_detector/golden/` and a capture script `ioc-radar/tools/capture_golden.py` (temporary, removed in T022) that runs the detector with the library's scripted model doubles (`SUB/library/tests/scripted.py`: `ScriptedModel`, `trace_of`, `scripted_detector`) over four sessions: three through RADAR's detection service and the fake store (`benign`, `manipulator`, `leading`; the scripted models never score a message-only debate, so all three end benign) and `assessment`, the library's voting trace driven directly, which ends with a malicious agent (the verdict-change case). It uses fixed settings and writes, per session, `golden/<session>/result.json` and `state.json` (and `input.json` for the service sessions), plus one `golden/config.json`. The scenarios live in `ioc-radar/tests/integration/golden_scenarios.py`, shared by the capture script and the test. Run it once; commit the files.
- [X] T005 Write `ioc-radar/tests/integration/test_golden_equivalence.py`: load `config.json`, rebuild each scripted session, and assert its result and state JSON are byte-equal to that session's fixtures (exact string comparison, no tolerance; the assertion message names the session). It uses the import path valid at this moment (`belief_rogue_detector`) and the same loading approach as the existing `ioc-radar/tests/integration/test_real_detector.py`; it must pass now.
- [X] T006 [P] Write `ioc-radar/tests/integration/test_state_compat.py` with the manipulator session's pre-move state document `ioc-radar/tests/belief_rogue_detector/golden/<manipulator-session>/state.json` read back through the same path RADAR uses (`ioc_radar.detection.cache` / `service` restore): it must be accepted and used; a copy with `schema_version` set to `belief-rogue-detector-state/v12` must be discarded and the session restarted (mirror the assertions in `tests/unit/test_detection_service.py` and `tests/integration/test_state_upgrade.py`). Must pass now (FR-014).

**Checkpoint**: Golden and state fixtures pass on the untouched code.

---

## Phase 3: User Story 1 - RADAR builds and runs without the techniques repository (Priority: P1) MVP

**Goal**: The detector is the subpackage `ioc_radar.belief_rogue_detector`; RADAR installs, type-checks, tests and builds its image with no file from `SUB`; behaviour is identical.

**Independent Test**: With `SUB` renamed away, run `uv sync --frozen`, ruff, mypy and `pytest --cov-fail-under=80` in `ioc-radar/`, build the image and run `scripts/smoke-container.sh`; `test_golden_equivalence.py` and `test_state_compat.py` pass.

### Move the files (copy tracked files only)

- [X] T007 [US1] Copy the detector source: `git -C SUB ls-files library/belief_rogue_detector | sed 's#^library/belief_rogue_detector/##'` as the file list, copied to `ioc-radar/src/ioc_radar/belief_rogue_detector/` (keeps `algorithm/`, `contracts/` incl. `schemas/*.json`, `detector.py`, `__init__.py`, `py.typed`). Do not copy `__pycache__`.
- [X] T008 [P] [US1] Copy the detector tests (`SUB/library/tests/*`, tracked files only) to `ioc-radar/tests/belief_rogue_detector/`, next to the `golden/` folder from T004.
- [X] T009 [P] [US1] Copy `SUB/library/simulation/` and `SUB/library/scripts/` (tracked files only) to `ioc-radar/tools/detector_tools/simulation/` and `ioc-radar/tools/detector_tools/scripts/`.
- [X] T010 [P] [US1] Copy `SUB/library/docs/` to `ioc-radar/docs/belief-rogue-detector/` and add `ioc-radar/docs/belief-rogue-detector/README.md` carrying the detector-describing sections of `SUB/library/README.md` (rewrite paths and install instructions to the new layout). Then run `grep -rn 'ioc-governance-security-detections-techniques' ioc-radar/docs` and remove every hit: in `index.html` (2 hits) rewrite the links to the in-repo docs, and in the README replace the `pip` / `uv add` git-URL install lines with a note that the detector is part of `ioc-radar`. The grep must find nothing.

### Rewrite references

- [X] T011 [US1] Rewrite module references in `ioc-radar/src/ioc_radar/belief_rogue_detector/**/*.py` so every `from belief_rogue_detector…`, `import belief_rogue_detector` and dotted-path string (for example in `pyproject`-style lists or `monkeypatch` targets) becomes `ioc_radar.belief_rogue_detector…`. Match module paths only: leave hyphenated names (`belief-rogue-detector-state/v13`), prompt text and schema ids untouched. Then verify by diffing against the source: after reversing the prefix, `algorithm/prompts/*.py` and `contracts/schemas/*.json` must be byte-identical (`diff -r` against `SUB/library/belief_rogue_detector` with the prefix normalized), and `grep -rn "belief_rogue_detector" ioc-radar/src/ioc_radar/belief_rogue_detector | grep -v "ioc_radar.belief_rogue_detector"` finds only intended hits.
- [X] T012 [US1] In `ioc-radar/src/ioc_radar/belief_rogue_detector/__init__.py` replace `version("belief-rogue-detector")` with `version("ioc-radar")`, keeping the `PackageNotFoundError` fallback `"0+unknown"` (research R2).
- [X] T013 [P] [US1] Update the RADAR source imports and text: `ioc-radar/src/ioc_radar/detection/cache.py`, `detection/mapping.py`, `detection/service.py`, and `ioc-radar/src/ioc_radar/main.py` (imports at lines 15, 18, 19, 166; reword the `DetectorPackageError` text near line 187 so it no longer says "submodule update" or names a separate package; keep the class and its behaviour). Update the stale docstring in `detection/service.py` line 52.
- [X] T014 [US1] Update tests that import the detector: `ioc-radar/tests/detection_fakes.py`, `tests/unit/test_cache.py`, `test_detection_service.py`, `test_detector_build.py` (the `sys.modules` keys and `types.ModuleType` names at lines 43–56 become the new dotted path), `test_per_session_items.py` (only if it names the module), `tests/integration/test_real_detector.py` (drop the `TECHNIQUES = …parents[3]…` lookup, import the moved doubles from `tests/belief_rogue_detector/scripted.py` instead), plus `tests/integration/test_golden_equivalence.py` and `test_state_compat.py` from Phase 2. Follow however the existing tests import shared helpers like `tests/detection_fakes.py` (check whether `tests/` is a package) and use the same style for the moved helpers.
- [X] T015 [US1] Rewrite `library.*` imports in `ioc-radar/tests/belief_rogue_detector/*.py` and `ioc-radar/tools/detector_tools/**/*.py` (`from library.tests.scripted import …`, `library.simulation.caller`, `library.scripts.schemas`) to the new locations, and fix the path constants inside them that assume the old tree (for example paths to configs under `simulation/configs`). Do not edit any assertion.

### Project configuration

- [X] T016 [US1] Edit `ioc-radar/pyproject.toml`: add `"openai>=1.40,<3"` and `"pydantic>=2,<3"` to `dependencies`; remove `"belief-rogue-detector"` and `belief-rogue-detector = { path = … }` under `[tool.uv.sources]`; add `tools` to `[tool.pytest.ini_options] pythonpath` (research R5); add `[[tool.mypy.overrides]]` for `ioc_radar.belief_rogue_detector.*` that disables only the strict flags listed in T003 (no `ignore_errors`); copy the library's `[tool.vulture]` block with `paths` pointing at `src/ioc_radar/belief_rogue_detector`; update the `description` only if it names the library. No dev dependency is added: `jsonschema` is already in RADAR's dependencies.
- [X] T017 [P] [US1] Create `ioc-radar/src/ioc_radar/belief_rogue_detector/ruff.toml` carrying the library's rules from `SUB/library/pyproject.toml` (`select = ["E","F","W","I","N","UP","B","SIM","C4","PERF","RUF","D","D401"]`, `line-length = 99`, google docstrings, `per-file-ignores` `"algorithm/prompts/*.py" = ["E501"]`, `extend-immutable-calls` with the new dotted path `ioc_radar.belief_rogue_detector.contracts.configuration.{MaliciousRule,SuspiciousRule}`, `target-version = "py313"`). Create `ioc-radar/tests/belief_rogue_detector/ruff.toml` with the `"*.py" = ["D"]` ignore and the same line length. Create `ioc-radar/tools/detector_tools/ruff.toml` with the same rule set and line length, so `ruff check .` and `ruff format --check .` in CI lint the tools under the rules they had in the library, not RADAR's. Confirm `ruff check` reports nothing new for RADAR's own files.
- [X] T018 [US1] Adapt the two packaging-shape tests (research R5): in `ioc-radar/tests/belief_rogue_detector/test_public_api.py` change `CALLERS` from `("library/simulation", "shared", "detection", "evaluation")` to RADAR's callers (`src/ioc_radar` excluding the subpackage, `tools/`) so the rule "nobody imports the detector's private modules" still holds; rewrite `ioc-radar/tests/belief_rogue_detector/test_distribution.py` so it no longer builds a separate distribution but checks that the installed non-editable `ioc-radar` wheel imports `ioc_radar.belief_rogue_detector` and loads the three schema files in `contracts/schemas/`. List both in the "Adapted tests" section of the migration note with the reason.
- [X] T019 [US1] Regenerate `ioc-radar/uv.lock` with `cd ioc-radar && uv lock` (registry credentials for `oxp-client`, which stays unchanged, come from the existing `~/.netrc` entry for `artifactory.devhub-cloud.cisco.com`); confirm `belief-rogue-detector` is gone from the lock and `oxp-client==0.2.0` is unchanged.
- [X] T020 [P] [US1] Edit `ioc-radar/Dockerfile`: delete the comment block and the two `COPY ioc-governance-security-detections-techniques/library/…` statements (lines 23–29); keep the `oxp-client` secret mounts and the event-schema copy. Edit `ioc-radar/Dockerfile.dockerignore`: delete the three `!ioc-governance-security-detections-techniques/library/…` lines (10–12).

### Verify

- [X] T021 [US1] Run `cd ioc-radar && uv sync --frozen && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest --cov=ioc_radar --cov-fail-under=80` and fix failures without loosening any assertion. The moved detector tests (count equals T002's detector count, minus none), `test_golden_equivalence.py` and `test_state_compat.py` must pass. If coverage is below 80%, add tests for the uncovered detector paths (research R6); do not omit the subtree or lower the floor. Also run `uv run python -c 'import belief_rogue_detector'`; it must fail with `ModuleNotFoundError` (no alias for the old name).
- [X] T022 [US1] Prove nothing was changed in pinned content: compare `ioc-radar/src/ioc_radar/belief_rogue_detector/algorithm/prompts/` and `contracts/schemas/` with `SUB/library/belief_rogue_detector/` (identical after the import-prefix normalization of T011), and run `git -C SUB status --short` to confirm the submodule is untouched. Then delete `ioc-radar/tools/capture_golden.py`: the fixtures are final and the script imports the old module path, so it no longer runs.
- [X] T023 [US1] Prove independence from the submodule: temporarily `mv SUB SUB.off`, repeat T021 from a clean `.venv` (`rm -rf ioc-radar/.venv && uv sync --frozen`), then restore it. Add the result to the migration note.
- [X] T024 [US1] Build the image and check it: `docker build -f ioc-radar/Dockerfile --secret id=ARTIFACTORY_USERNAME,env=ARTIFACTORY_USERNAME --secret id=ARTIFACTORY_PASSWORD,env=ARTIFACTORY_PASSWORD -t ioc-radar:test .` with `SUB` still renamed; run `ioc-radar/scripts/smoke-container.sh`; run `docker run --rm --entrypoint /app/bin/python ioc-radar:test -c "from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig; import ioc_radar.belief_rogue_detector as d; print(d.__version__)"` and a schema load. Note the image size next to the old one in the migration note (expected equal or smaller). Also run the same image with `-c 'import belief_rogue_detector'`; it must fail with `ModuleNotFoundError`. Then add a harmless comment to one file under `ioc-radar/src/ioc_radar/belief_rogue_detector/`, rebuild with the same cache, and confirm the new image contains the edit (`docker run --rm --entrypoint grep ioc-radar:test -rn <comment> /app/lib/python3.13/site-packages/ioc_radar/belief_rogue_detector/`); revert the comment afterwards (cached-build edge case).

**Checkpoint**: US1 complete; RADAR is self-contained. Deliverable MVP.

---

## Phase 4: User Story 2 - Attack environment lives in this repository (Priority: P2)

**Goal**: `mad_attack_env/` is a project of this repo; the stack, deploy definitions and docs use it.

**Independent Test**: `cd mad_attack_env && uv sync --frozen && uv run pytest` passes; `scripts/bash/test-stack.sh` passes with the new fixture paths; `make stack-experiment` (manual, real model calls) generates traffic that reaches RADAR.

- [X] T025 [US2] Copy the tracked files of the attack environment: `git -C SUB ls-files mad_attack_env | sed 's#^mad_attack_env/##'` as the list, copied to `mad_attack_env/` (should be 369 files, 7 MB). Confirm `mad_attack_env/.gitignore` is copied so `output/**` stays ignored. Then copy the existing local settings file, which is untracked and holds the model credentials for `make stack-experiment`: `cp SUB/mad_attack_env/.env mad_attack_env/.env` (do not print or log its contents). It must happen before T037, because removing the submodule deletes the untracked file. Confirm `git check-ignore -v mad_attack_env/.env` reports it ignored and `git status` shows no generated output and no `.env`.
- [X] T026 [US2] Verify the moved project on its own: `cd mad_attack_env && uv sync --frozen && uv run pytest`; compare the pass count with the same run inside `SUB/mad_attack_env` (record both in the migration note). Fix any path that assumed the old parent folder (the earlier search found `../` uses in `scripts/build_attack_windows.py`, `scripts/build_mmlu49_v2.py`, `scripts/build_mmlu49_all.py` and some configs; check each is relative to the project, not to the techniques repo). Also fix links in `mad_attack_env/README.md` to folders that stay behind (line 34 points to `../data_quality/reports/final-14102026-data-quality.html`): drop the link or say the report is not part of this repository, and run `grep -rn '\.\./' mad_attack_env/*.md` for others.
- [X] T027 [US2] Test first: update `scripts/bash/test-stack.sh` (lines 588–640): fixture directory `"$FIXTURE/mad_attack_env"`, `pyproject.toml` marker path, the assertion text "runs it from the techniques project" becomes "runs it from the mad_attack_env project" expecting `uv run --project mad_attack_env mad-attack` in the tool log, and the missing-project case (line 623) expects a message naming `mad_attack_env/pyproject.toml`. Intent of each assertion is unchanged. Run `scripts/bash/test-stack.sh`; the experiment tests must fail now.
- [X] T028 [US2] Edit `scripts/bash/stack.sh`: `env_dir="mad_attack_env"` (line 329); drop the "git submodule update --init --recursive" hint from the not-found message (line 333); reword the comments at lines 14 and 323–326 (the project is in this repo; its own Makefile still is not used because its `otel-up` would start a second collector and ClickHouse). Run `scripts/bash/test-stack.sh`; all tests pass.
- [X] T029 [P] [US2] Edit `deploy/mad_attack_env/hiddenbench-colluding.yaml` and `deploy/mad_attack_env/mmlupro-colluding.yaml`: `dataset.input` becomes `../../mad_attack_env/inputs/data_qa/final_14102026/hiddenbench.json` and `…/mmlupro.jsonl`; first-line comment and the explanatory header say the file is derived from `mad_attack_env/inputs/configs/final_14102026/<file>` in this repository (drop "The submodule is not edited"); keep every other key as is.
- [X] T030 [P] [US2] Edit the four `deploy/mas-onboarding/mad-attack-*-mas.json` files: `source_url` (line 17) points at `https://github.com/cisco-eti/radar/blob/main/mad_attack_env/inputs/configs/…` (same file name suffix as before), and `deploy/mas-onboarding/README.md` lines 3 and 27 (project location and the config path). Validate each JSON still parses (`python -m json.tool`).
- [X] T031 [P] [US2] Edit the root `Makefile` `stack-experiment` help text (line 23: path `mad_attack_env/` and no "submodule") and the comments in the root `docker-compose.yml` (lines 1 and 5) so they describe `mad_attack_env/` as a project of this repository.
- [X] T032 [P] [US2] Add a `mad_attack_env` job to `.github/workflows/ci.yml` (`working-directory: mad_attack_env`; `uv sync --frozen`, `uv run ruff check .`, `uv run pytest`; no registry credentials needed) and add `'mad_attack_env/**'` to the workflow's `paths` filter. Use the tool set the project already declares (ruff, pytest); add mypy only if it passes cleanly in T026.
- [X] T033 [US2] Linters (research R9): run the repository linter set locally on the moved tree (the same tools as `.github/workflows/lint.yml`, configuration in `.github/linters/`, exclusion list kept in sync with the Makefile near line 37). Fix trivial findings in hand-written code; add excludes only for generated or data inputs (`mad_attack_env/inputs/data_qa/**`, `mad_attack_env/inputs/archive/**`) to `lint.yml`'s `FILTER_REGEX_EXCLUDE`, `.github/linters/` and the Makefile list, and record them in the migration note. Do not disable rules for hand-written code.
- [X] T034 [US2] Run `shellcheck scripts/bash/*.sh`, `scripts/bash/test-stack.sh` and `docker compose config` from the repository root. Then run `make stack-up && make stack-experiment` (long: real model calls; the model credentials come from `mad_attack_env/.env` copied in T025, registry access for `uv` from `~/.netrc`) and confirm `curl -s http://localhost:${IOCCE_PORT:-9100}/metrics | grep callback_events_total` rises; note the outcome (or "not run, no credentials") in the migration note.

**Checkpoint**: US2 complete; the attack environment works from this repository. The submodule is still present but unused by any script.

---

## Phase 5: User Story 3 - No remaining dependence on the techniques repository (Priority: P3)

**Goal**: The submodule is gone; a CI-run check keeps references out.

**Independent Test**: `scripts/bash/check-no-old-name.sh` exits 0 on the final tree and exits 1 when a reference is planted (quickstart step 5); `git submodule status` lists only `cognition-fabric` and `ioc-scaling-oxp`.

- [X] T035 [US3] Test first: write `scripts/bash/test-check-no-old-name.sh` (bash 3.2 compatible, shellcheck-clean, same assert style as `scripts/bash/test-stack.sh`): in a temporary copy of the repo's tracked files (or a temporary `git worktree`), assert (a) exit 0 and empty output on the clean tree, (b) exit 1 and `README.md:<n>` output after appending the string `ioc-governance-security-detections-techniques` to `README.md`, (c) exit 1 for the previous-name patterns still checked, (d) a mention under `specs/` is ignored, (e) a mention under `docs/migrations/` is ignored. It fails now because the techniques name is not yet in the pattern.
- [X] T036 [US3] Extend `scripts/bash/check-no-old-name.sh`: add `ioc-governance-security-detections-techniques` to `pattern`; remove the `':!ioc-governance-security-detections-techniques'` exemption (line 18); keep the exclusions for `specs`, `cognition-fabric`, `ioc-scaling-oxp` and the script itself, and add `':!docs/migrations'` (the migration note has to name the removed submodule) and `':!scripts/bash/test-check-no-old-name.sh'` (the test script has to contain the string); update the header comment. Run the test from T035; it passes only after T037–T040 remove the real references, so run T035 for (b)–(d) and run the check itself after T040.
- [X] T037 [US3] Remove the submodule after T024 and T034 are done, and after confirming `mad_attack_env/.env` exists (T025; the untracked original is deleted with the checkout): `git submodule deinit -f ioc-governance-security-detections-techniques`, `git rm -f ioc-governance-security-detections-techniques` (updates `.gitmodules` and drops the gitlink), `rm -rf .git/modules/ioc-governance-security-detections-techniques`. Confirm `.gitmodules` lists only `ioc-scaling-oxp` and `cognition-fabric`, and that no tracked file of those two submodules changed (`git submodule status`, `git diff --stat -- cognition-fabric ioc-scaling-oxp`).
- [X] T038 [P] [US3] Remove any leftover `__pycache__`, stray untracked output and temporary files from the moves (`git status --short` shows only intended changes). The capture script was already removed in T022.
- [X] T039 [US3] Update documentation and instruction files so they describe the detector and attack environment as part of this repository, with correct paths and commands; do not touch `specs/` history: `CLAUDE.md` (Detection line 43: `belief-rogue-detector` is a subpackage `ioc_radar.belief_rogue_detector`, drop "path dependency on the … submodule" and "rebuild the image after a submodule update"; Naming line 44: remove the kept `ioc-governance-security-detections-techniques` submodule item and add that the techniques submodule was removed in feature 014, pointing to `docs/migrations/014-absorb-detector-attack-env.md` and without writing the full repository name (CLAUDE.md is not exempt from the check); keep line 29–31 about `oxp-client` unchanged; add a "Feature 014" note to the project constraints), `README.md` (row at line 11 of the layout table becomes rows for `mad_attack_env/` and, if listed, the detector; line 76 and the `make stack-experiment` row at line 105), `ioc-radar/README.md` (line 22 and any install section), `docs/plans/ARCHITECTURE.md` (if it names the submodule; run `grep -n "techniques" docs/plans/*.md` first), and `docs/plans/TESTING.md` (list the new gates: golden replay, reference check with its self-test, the `mad_attack_env` CI job).
- [X] T040 [US3] Finish `docs/migrations/014-absorb-detector-attack-env.md`: source revisions, final file mapping, what was left behind (`data_quality/`, `detection/`, `evaluation/`, `shared/`, top-level docs of the techniques repo), the adapted tests and why, lint/type settings carried over (nested `ruff.toml`, mypy override list), the two similarly named `mad_attack_env` folders, the baseline numbers from T002 and the results of T021–T026, and the "Updating an existing clone" steps from `specs/014-absorb-detector-attack-env/contracts/module-layout.md` section 5 (`git pull`, `git submodule sync`, `git submodule deinit -f …`, `rm -rf .git/modules/…`, remove a stale folder, move local `mad_attack_env/output/` runs).
- [X] T041 [US3] Wire the check into CI in `.github/workflows/ci.yml`: add a step (in a small job without the Python setup, or the existing `security` job) that runs `scripts/bash/check-no-old-name.sh` and `scripts/bash/test-check-no-old-name.sh`; add `'scripts/bash/**'`, `'.gitmodules'` and `'docs/migrations/**'` to the `paths` filter so a reintroduced reference is caught even when `ioc-radar/**` is untouched. Add a `make` target (for example `check-names`) in the root `Makefile` only if the Makefile already has a pattern for such checks; otherwise skip.
- [X] T042 [US3] Run `scripts/bash/check-no-old-name.sh` (exit 0, no output), `scripts/bash/test-check-no-old-name.sh`, and `git grep -n -I "ioc-governance-security-detections-techniques" -- . ':!specs' ':!docs/migrations'` (no hits). Then `git grep -n -I -E "(from|import) belief_rogue_detector|library\.(tests|simulation|scripts)" -- . ':!specs'` (no hits).

**Checkpoint**: All user stories done.

---

## Phase 6: Polish and Cross-Cutting

- [X] T043 [P] Confirm earlier specs are untouched: `git diff --stat main -- 'specs/00*' 'specs/01[0-3]*'` shows nothing; the only change under `specs/` is `specs/014-absorb-detector-attack-env/`.
- [X] T044 [P] Confirm no secrets or generated files are committed: `git status --short`, `git ls-files | grep -E "(^|/)\.env$|/output/(traces|labels|manifests|scratchpads)/"` finds nothing; run the repository secret scan (`gitleaks detect --no-banner` if available, else rely on the CI job).
- [ ] T045 Do a fresh-clone pass of `specs/014-absorb-detector-attack-env/quickstart.md` steps 1–5 (clone with `--recurse-submodules` into a new folder, run the commands, check the expected output of each). Record any deviation in the migration note and fix it. **Not done in this session: a fresh clone needs the changes to be committed and pushed first; the equivalent was run with the techniques folder renamed away (T023, T024).**
- [ ] T046 Dry-run the "Updating an existing clone" steps on a second clone that still has the old submodule checked out (SC-007: under 5 minutes, clean `git status`, no leftover folder); correct the note if a step is wrong. **Not done in this session: needs the committed change and a second clone that still has the old submodule.**
- [X] T047 Run the full set once more from a clean state: `cd ioc-radar && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest --cov=ioc_radar --cov-fail-under=80`; `cd mad_attack_env && uv run pytest`; `scripts/bash/test-stack.sh`; `scripts/bash/test-check-no-old-name.sh`; `scripts/bash/check-no-old-name.sh`; `shellcheck scripts/bash/*.sh`; `docker compose config`; image build and `ioc-radar/scripts/smoke-container.sh`. Report counts against the T002 baseline.
- [ ] T048 Prepare the change for review in Conventional Commits with DCO sign-off, split so each is reviewable: `feat(ioc-radar): move belief_rogue_detector into ioc_radar` (T004–T024), `feat(mad-attack-env): move the attack environment into this repo` (T025–T034), `chore: remove the techniques submodule and add the reference check` (T035–T042), `docs: migration note and instruction files` (T039–T040). The PR description lists SC-001 to SC-007 with their evidence. **Not done in this session: nothing was committed or pushed; the commit split is for when you ask for it.**

---

## Dependencies and Execution Order

### Phase dependencies

- **Phase 1 (T001–T003)**: no dependencies; T003 feeds T016.
- **Phase 2 (T004–T006)**: needs Phase 1 numbers only for reporting; must complete before any file is moved. Blocks Phase 3.
- **Phase 3 (US1)**: needs Phase 2. Within it: T007 → T011 → T012; T008, T009, T010 after T007 starts, in parallel; T013 and T014 need T011; T015 needs T008/T009; T016 needs T003 and T007; T017 needs T007/T008; T018 needs T008 and T015; T019 needs T016; T020 is independent; T021 needs T011–T019; T022 and T023 need T021; T024 needs T019, T020, T021.
- **Phase 4 (US2)**: independent of Phase 3 for code (different files) and can run in parallel with it by a second worker; the only shared files are `.github/workflows/ci.yml` (T032 here, T041 later: sequence them) and the migration note. T025 → T026; T027 before T028; T029–T032 parallel after T025; T033 after T025; T034 last.
- **Phase 5 (US3)**: T035 can start any time (it fails first). T037 (submodule removal) needs T024 and T034 done and all copies verified. T039 needs T037. T036 and T042 need T037–T039 for the clean-tree run. T041 after T032 (same file).
- **Phase 6**: after Phase 5.

### Story completion order

US1 (P1, MVP) → US2 (P2) → US3 (P3, closes the migration). US1 and US2 can be built in parallel; US3 must be last because it deletes the source both copy from.

### Parallel opportunities

- T008, T009, T010 (copies into different folders)
- T013 with T017 and T020 (different files)
- T029, T030, T031, T032 (different files)
- T038 with T039
- T043 with T044

### Parallel example: User Story 2 wiring

```text
Task: "T029 deploy/mad_attack_env/*.yaml dataset.input and headers"
Task: "T030 deploy/mas-onboarding/*.json source_url and README"
Task: "T031 Makefile help text and docker-compose.yml comments"
Task: "T032 .github/workflows/ci.yml mad_attack_env job"
```

---

## Implementation Strategy

### MVP first (User Story 1 only)

1. Phases 1 and 2 (baseline and golden fixtures).
2. Phase 3 through T024.
3. Stop and validate: RADAR builds, tests and runs with `SUB` renamed away, and results are byte-equal to the golden fixtures. This is shippable on its own because the submodule still exists for everything else.

### Incremental delivery

1. US1 → validate → can merge alone.
2. US2 → run `test-stack.sh` and the manual experiment → can merge alone.
3. US3 → remove the submodule and enforce the check → closes the feature.

### Notes

- `oxp-client` and its registry credentials are unchanged by this feature (spec Clarifications); do not touch `ARTIFACTORY_*`, `UV_INDEX_OUTSHIFT_PYPI_*`, the `outshift-pypi` index or the related scripts and docs.
- Never edit tracked files inside `cognition-fabric/` or `ioc-scaling-oxp/`, or anything under `specs/` other than this feature's folder.
- Copy with the submodule's own file list (`git ls-files`), never `cp -r` of the working tree, so untracked output and caches stay out.
- Assertions are re-pointed or renamed, never loosened; if a moved test cannot pass, report it instead of editing the assertion.
