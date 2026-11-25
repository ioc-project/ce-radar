# Research: Absorb the Detector Library and Attack Environment

All Technical Context items are resolved; there are no open `NEEDS CLARIFICATION` items. Facts below were read from the repository on 2026-11-25 (techniques submodule at `c607493a`).

## R1: Import path and rewrite of the detector

- **Decision**: The subpackage is `ioc_radar.belief_rogue_detector`. Rewrite every `belief_rogue_detector.` module reference (233 in the library, plus RADAR code and tests) to `ioc_radar.belief_rogue_detector.`, using absolute imports as the library does today. No alias module and no re-export of the old top-level name.
- **Rationale**: The library uses absolute imports only (0 relative imports), so a pure prefix rewrite is mechanical and reviewable. The rewrite must match module paths only: the hyphenated identifiers (`belief-rogue-detector-state/v13`, package name in messages) and all prompt text are protocol-pinned and stay as they are. The existing prompt-hash and schema tests (`test_prompts`, `test_reference`, `test_input_spec`) fail if any pinned byte changes, so they guard the rewrite.
- **Alternatives**: (a) Keep a top-level `belief_rogue_detector` package inside `ioc-radar/src/`: avoids the rewrite, but ships two top-level packages from one project and keeps the old name alive (violates the spirit of FR-001, FR-003). (b) Convert to relative imports: larger diff for no gain. (c) A compatibility shim: dead code on day one (Constitution VI).

## R2: Package version and distribution metadata

- **Decision**: `__init__.py` currently reads `importlib.metadata.version("belief-rogue-detector")`, which no longer exists as a distribution. Replace it with the installed `ioc-radar` version (same try/except fallback `"0+unknown"`). `main.py` uses `__version__` only in the `DetectorPackageError` text; reword that message (no "submodule update") and keep the error class and its tests.
- **Rationale**: Smallest change that keeps `__version__` in the public API. Verified by grep: the only other metadata use is in `__init__.py`.
- **Alternatives**: Drop `__version__` (breaks `test_public_api` and `main.py`); hard-code a string (drifts).

## R3: Package data (JSON schemas) and wheel contents

- **Decision**: Keep the three schema files under `contracts/schemas/` inside the subpackage. The `hatchling` wheel (`packages = ["src/ioc_radar"]`) includes non-Python files in the package, so no build change is needed; a test in the moved suite loads each schema from the installed (non-editable) image layout, and the container smoke check imports the detector.
- **Rationale**: The image builds with `--no-editable`; schemas must be present there.
- **Alternatives**: Explicit `include` globs: only if the smoke check shows files missing.

## R4: Lint and type-check rules differ between the two projects

- **Decision**:
  - **ruff**: add `ioc-radar/src/ioc_radar/belief_rogue_detector/ruff.toml` carrying the library's rule set (`E F W I N UP B SIM C4 PERF RUF D D401`, line length 99, google docstrings, the `E501` per-file ignore for `algorithm/prompts/*.py`, the `extend-immutable-calls` entries with the new module path). Ruff applies the nearest config to files below it, so RADAR's own rules (`E F I B UP ASYNC`, line length 100) are unchanged. Moved tests under `tests/belief_rogue_detector/` keep `D` ignored through that folder's own `ruff.toml`.
  - **mypy**: RADAR runs `strict = true` on `src`. The library passes a non-strict run (`ignore_missing_imports`). Add a `[[tool.mypy.overrides]]` for `ioc_radar.belief_rogue_detector.*` that sets only the strict flags the subtree does not meet, determined by running the strict check once (task) and recording the list; do not blanket `ignore_errors`. Tighten later outside this feature.
  - **vulture**: keep the library's `[tool.vulture]` block (paths updated) as configuration; it was not run in CI before and is not added now.
- **Rationale**: Lint rules are not silently loosened for the moved code, and RADAR's own code is not made stricter or looser. A nested config is smaller than extending the global rule set (which would flag RADAR code).
- **Alternatives**: One global rule set (either drops the library's rules or breaks RADAR's code); fix all strict mypy findings now (unbounded scope for a move).

## R5: Test layout and the `library.*` imports

- **Decision**: Move `library/tests/*` to `ioc-radar/tests/belief_rogue_detector/` and `library/simulation`, `library/scripts` to `ioc-radar/tools/detector_tools/`. Rewrite `from library.tests.scripted import …` to the new location, and add `tools` to pytest's `pythonpath` so the tests can import the simulation caller (`request_key`) and the schema generators. `tests/integration/test_real_detector.py` stops locating the techniques checkout (`parents[3] / "ioc-governance-…"`) and imports the moved doubles.
- **Two moved tests need adapting, not deleting**:
  - `test_public_api.py` scans the callers `("library/simulation", "shared", "detection", "evaluation")` for private imports; `shared`, `detection` and `evaluation` stay behind. Re-point it to RADAR's callers (`src/ioc_radar` outside the subpackage, `tools/`) so the rule it enforces (nobody imports the detector's private modules) is kept.
  - `test_distribution.py` builds and installs the library as a distribution and runs its console scripts. That checks a packaging shape that no longer exists. Replace it with the equivalent for the new shape: import from an installed (non-editable) RADAR wheel and load the schemas (R3).
- **Rationale**: Keeps every behavioural assertion; only packaging-shape assertions change, and each change is listed in the migration note.
- **Alternatives**: Put the tools inside the shipped package (ships dev-only code in the image).

## R6: Coverage floor

- **Decision**: Keep `--cov=ioc_radar --cov-fail-under=80`. The detector (about 480 KB of source) is now measured. Run once before committing the move and record the number; if the combined figure drops below 80%, add tests for the uncovered detector paths rather than lowering the floor or omitting the subtree.
- **Rationale**: The floor is a stated project constraint; the library has a large suite, so a drop is unlikely.
- **Alternatives**: `omit` the subtree (hides code); lower the floor (disallowed).

## R7: Dependencies and lock file

- **Decision**: Add `openai>=1.40,<3` and `pydantic>=2,<3` to `ioc-radar` dependencies; remove `belief-rogue-detector` and its source entry; run `uv lock` (needs the `outshift-pypi` credentials for `oxp-client`) and commit the new `uv.lock`. In the image, the dependency layer becomes simply `pyproject.toml` + `uv.lock`.
- **Alternatives**: Pin `openai` tighter: no; the library's own range is kept.

## R8: Dockerfile and build context

- **Decision**: Delete the two detector `COPY` blocks and the comment about the path dependency from `ioc-radar/Dockerfile`; delete the three techniques entries from `ioc-radar/Dockerfile.dockerignore`. Nothing else in the build changes. The existing comment "rebuild after a submodule update" is kept only for the event schema from `ioc-scaling-oxp`.
- **Rationale**: Removes the cache-key trap noted in the Dockerfile (uv keys a local project on `pyproject.toml`): the detector is now part of the project source under `src`, which the existing `--reinstall-package ioc-radar` already covers.

## R9: Linters that scan the repository

- **Decision**: The `lint.yml` workflow runs super-linter over tracked files and the Makefile keeps the exclusion list in sync with `.github/linters/`. The moved attack environment brings 280 input files (YAML configs, data files) and Python scripts that were never linted here. Task: run the linter set locally on the moved tree, then (a) fix trivial findings, and (b) add excludes only for generated or data inputs (`mad_attack_env/inputs/data_qa/**`, `mad_attack_env/inputs/archive/**`), recorded in the migration note. No rule is disabled for hand-written code.
- **Alternatives**: Exclude the whole tree (hides real code).

## R10: Attack environment placement and wiring

- **Decision**: Copy tracked files only, using the submodule's own file list (`git -C <submodule> ls-files mad_attack_env`), to `mad_attack_env/` at the repository root; its `.gitignore` keeps generated `output/*` ignored (the 405 MB local size is untracked output). Wiring:
  - `scripts/bash/stack.sh`: `env_dir="mad_attack_env"`; drop the "fetch the submodule" hint for this path; comments updated.
  - `deploy/mad_attack_env/*.yaml`: `dataset.input` becomes `../../mad_attack_env/inputs/data_qa/final_14102026/<file>` (still resolved relative to the config file); header comments describe the copy as derived from `mad_attack_env/inputs/configs/final_14102026/…` in this repo.
  - `deploy/mas-onboarding/*.json` `source_url` and README: point at the file in this repository (`https://github.com/cisco-eti/radar/blob/main/mad_attack_env/inputs/configs/…`), matching the repository name recorded in `CLAUDE.md`.
  - `scripts/bash/test-stack.sh` fixture and assertion strings (lines 588–640) use the new path; assertion intent unchanged.
  - Makefile `stack-experiment` help text and `README.md` rows updated.
- **Note**: Two folders are now called `mad_attack_env`: the project (root) and the stack's config copies (`deploy/mad_attack_env/`). Kept as is because the spec asks to re-point, not restructure; the migration note explains the difference. The copies still differ from the originals (observability on, content captured), so they are not replaced by the originals.
- **Alternatives**: Move into `ioc-scaling-oxp`-style helper folder or under `deploy/`: no gain; rename the project: out of scope.

## R11: Which parts of the techniques repository are not migrated

- **Decision**: `data_quality/`, `detection/`, `evaluation/`, `shared/`, top-level docs and tooling stay behind. Dependency check performed: `mad_attack_env` has no imports of the detector or of `shared`; the only mentions of `belief_rogue_detector` outside the library are inside the library itself, its tests, and `README.md`. The one cross-cutting item is `test_public_api.py` (R5). Library README content that describes the detector is carried into `ioc-radar/docs/belief-rogue-detector/` and the `ioc-radar/README.md` section.
- **Rationale**: Matches the spec's Assumptions.

## R12: Reference check

- **Decision**: Extend `scripts/bash/check-no-old-name.sh` rather than adding a second script: add `ioc-governance-security-detections-techniques` to its pattern and remove the `':!ioc-governance-security-detections-techniques'` exemption. The script keeps excluding `specs/`, `docs/migrations/` (the migration note has to name the removed submodule), `cognition-fabric`, `ioc-scaling-oxp` and itself. `belief_rogue_detector` and `mad_attack_env` are legitimate names inside this repository now, so they are not in the pattern. The `:!` exemption for the techniques folder goes away because the folder no longer exists. Run it from CI (a step in the existing `ci.yml`, and add the script and `.gitmodules` to the workflow's `paths` filter, which today only watches `ioc-radar/**`). Add a self-test case to `test-stack.sh` style or a small bash test that plants a reference in a temporary index and expects exit 1 (Constitution III: the check is shown to fail).
- **Alternatives**: A separate script (duplicates the same `git grep` plumbing).

## R13: Removing the submodule

- **Decision**: `git submodule deinit -f ioc-governance-security-detections-techniques`, `git rm -f` the gitlink (this also edits `.gitmodules`), and remove `.git/modules/ioc-governance-security-detections-techniques`. Copy the files before deinit. Record the source commit `c607493a` for both migrated trees in the migration note. Existing clones update with: `git pull`, `git submodule sync`, `git submodule deinit -f ioc-governance-security-detections-techniques`, `rm -rf .git/modules/ioc-governance-security-detections-techniques`, then `git clean -fd ioc-governance-security-detections-techniques` if a stale folder remains.
- **Rationale**: Remaining submodules' tracked files are not edited.

## R14: Behaviour equivalence and saved state

- **Decision**: Before moving anything, produce a golden result: run the current detector over a recorded session with a scripted model (the suite already has `ScriptedModel`) and save the result and the state document as test fixtures; after the move the same run must give byte-equal JSON. For stored state: the state document carries only `schema_version` and data fields (no module path), and the store key layout is unchanged, so earlier items load as before; the existing upgrade tests (`test_state_upgrade`, `test_store_items`) plus a new fixture of a pre-move state document cover FR-014.
- **Alternatives**: Compare only verdicts (weaker than SC-002's verdicts and scores).

## R15: Documentation to update

`CLAUDE.md` (Detection line, Naming line "kept: …", Tech Stack block), `README.md` (layout table, `make stack-experiment` row), `ioc-radar/README.md`, `deploy/mas-onboarding/README.md`, `docker-compose.yml` comments, `docs/plans/ARCHITECTURE.md` if it names the submodule. Earlier specs are not edited.
