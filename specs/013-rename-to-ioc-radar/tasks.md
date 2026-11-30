---

description: "Task list for feature 013: rename the project to ioc-radar (RADAR)"
---

# Tasks: Rename the project to ioc-radar (RADAR)

**Input**: Design documents from `/specs/013-rename-to-ioc-radar/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/names.md, quickstart.md

**Tests**: The spec requires the existing tests and stack smoke tests to keep passing without loosened assertions (FR-010) and a zero-leftover check (FR-013). The constitution requires failing checks first, so Phase 2 writes the new check and updates the expected names before any rename (T003, T004). No new test framework.

**Organization**: by user story. All paths are relative to the repo root `/Users/jenapper/Caches/GitHub/ioc-governance-security-detections-ce`. Run all commands from the repo root.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: US1 one name in the project, CI and container, US2 deployment and scripting, US3 documentation and RADAR, US4 history untouched

**Replacement rules** (from plan.md; apply outside `specs/` and the three submodules, exact patterns only, never plain `security-detections`):

- `ioc_ce_security_detections` → `ioc_radar`
- `ioc-ce-security-detections` → `ioc-radar` (this includes `ioc-ce-security-detections.v1` → `ioc-radar.v1`)
- `ioc.ce.security-detections` → `ioc.ce.radar`
- Never touch `ioc-governance-security-detections-techniques` or `ioc-governance-security-detections-ce`.
- Use `git mv` for moves. Commit only when asked. When committing, commit the moves (T005, T006, T017's `git mv`) before the content edits so git records renames.

## Phase 1: Setup

- [x] T001 Confirm the branch is `feat/013-rename-to-ioc-radar` with only `specs/013-rename-to-ioc-radar/` and `CLAUDE.md` changed (`git status --short`), and `git submodule status` shows the three submodules checked out
- [x] T002 Record the baseline on the unchanged tree: `cd ioc-ce-security-detections && uv run pytest --cov=ioc_ce_security_detections -q` (note the number of tests and the coverage), `make test-stack` (note the pass count), and `shellcheck scripts/bash/*.sh`; also time how long `make stack-up` takes to report ready if a stack can be started (credentials permitting); write these numbers in `specs/013-rename-to-ioc-radar/baseline.md` for the later comparison in T016, T025, T026 and T036

---

## Phase 2: Foundational (red checks first, then the moves)

**Purpose**: the new check and the new expected names fail now; the folder and package moves unblock every story.

- [x] T003 Create `scripts/bash/check-no-old-name.sh` (bash 3.2 compatible, `set -euo pipefail`, Apache-2.0 header like the other scripts): run `git grep -n -I -E 'ioc_ce_security_detections|ioc-ce-security-detections|ioc\.ce\.security-detections'` over tracked files, excluding `specs/`, `cognition-fabric`, `ioc-scaling-oxp`, `ioc-governance-security-detections-techniques` and **the script itself** (`':!scripts/bash/check-no-old-name.sh'`, because it has to contain the patterns); print `file:line` of each match and exit 1 if any, exit 0 and print nothing if none; no allowlist. Make it executable, pass `shellcheck`, and run it now: it MUST fail (red) with matches in the old folder and none in the script itself
- [x] T004 Make the expected names red before the rename, in the old folder and the stack tests: in `ioc-ce-security-detections/tests/**` change every asserted `ioc.ce.security-detections` to `ioc.ce.radar` (files include `unit/test_store_items.py`, `unit/test_output_history.py`, `unit/test_per_session_items.py`, `unit/test_fake_store_identity.py`, `tests/detection_fakes.py` docstring) and the asserted `ioc-ce-security-detections.v1` to `ioc-radar.v1` in `unit/test_grpc_servicer.py`; in `scripts/bash/test-stack.sh` change the namespace assertions (around lines 671-682) to `ioc.ce.radar`. Run `uv run pytest -q` in the old folder and `scripts/bash/test-stack.sh`: the changed tests MUST fail (red), and nothing else may change
- [x] T005 Move the project folder: `git mv ioc-ce-security-detections ioc-radar` (untracked files such as `.venv` move with it; delete the stale `ioc-radar/.venv` so T016 builds a fresh one: `rm -rf ioc-radar/.venv`)
- [x] T006 Move the package: `git mv ioc-radar/src/ioc_ce_security_detections ioc-radar/src/ioc_radar`; `ls ioc-radar/src` shows only `ioc_radar`

**Checkpoint**: tree has the new paths and still the old text; T003 and T004's checks are red.

---

## Phase 3: User Story 1 - One consistent project name everywhere (Priority: P1) MVP

**Goal**: the project builds, tests and containerizes under `ioc-radar`, with the CI workflow generic and no old name left in the project folder or CI.

**Independent Test**: `scripts/bash/check-no-old-name.sh` reports nothing under `ioc-radar/` and `.github/`; `cd ioc-radar && uv run pytest --cov=ioc_radar --cov-fail-under=80` passes with the baseline test count; the image builds and `ioc-radar/scripts/smoke-container.sh` passes.

- [x] T007 [US1] Replace the package name in all Python files under `ioc-radar/` (`src/ioc_radar/**`, `tests/**`, `scripts/generate_proto.py`): `git ls-files -z ioc-radar | xargs -0 grep -IlZ ioc_ce_security_detections | xargs -0 sed -i '' 's/ioc_ce_security_detections/ioc_radar/g'` (macOS sed); then `grep -rn ioc_ce_security_detections ioc-radar` prints nothing
- [x] T008 [US1] In `ioc-radar/pyproject.toml` set `name = "ioc-radar"` and the console script to `ioc-radar = "ioc_radar.main:run"`
- [x] T009 [P] [US1] In `ioc-radar/src/ioc_radar/config.py` set `DEFAULT_CE_NAME = "ioc-radar"` (it must equal the distribution name because `metadata.version(DEFAULT_CE_NAME)` reads it)
- [x] T010 [P] [US1] In `ioc-radar/src/ioc_radar/grpc_server.py` set `DETAILS_SCHEMA = "ioc-radar.v1"` (no fallback, spec FR-018); `tests/unit/test_grpc_servicer.py` already expects it from T004
- [x] T011 [P] [US1] In `ioc-radar/src/ioc_radar/store.py` set `STORE_NAMESPACE = "ioc.ce.radar"` and update the comments and docstrings that spell the old namespace (lines near 31-51 and 112); also update any other source comment that names the old namespace (`grep -rn 'ioc.ce.security-detections' ioc-radar/src ioc-radar/tests`)
- [x] T012 [P] [US1] In `ioc-radar/src/ioc_radar/main.py` set the FastAPI `title` to `IoC RADAR` (line near 114) and its `description` to mention "RADAR (Rogue Agents Detection, Attribution, and Response)" so the API docs page explains the acronym; check no test asserts the old title
- [x] T013 [P] [US1] In `ioc-radar/Dockerfile`, `ioc-radar/Dockerfile.dockerignore` and `ioc-radar/scripts/smoke-container.sh` replace the folder paths, `--reinstall-package ioc-radar`, `CMD ["/app/bin/ioc-radar"]`, build-command comments and image-name references
- [x] T014 [P] [US1] In `ioc-radar/docker-compose.yml` set `name: ioc-radar`, the service key `ioc-radar`, `dockerfile: ioc-radar/Dockerfile`, and the defaults `IOCCE_CE_HOST: ${IOCCE_CE_HOST:-ioc-radar}` and `IOCCE_CE_NAME: ${IOCCE_CE_NAME:-ioc-radar}`
- [x] T015 [US1] Update `ioc-radar/uv.lock`: run `cd ioc-radar && uv lock` (credentials from `ARTIFACTORY_*`, `UV_INDEX_OUTSHIFT_PYPI_*` or `~/.netrc`); if the private index is unreachable, change only the root entry `name = "ioc-ce-security-detections"` (line 427) to `name = "ioc-radar"` and prove it with `uv lock --check`; record which path was used for the PR. `git diff ioc-radar/uv.lock` must show no dependency version changes and no new index URLs or credentials
- [x] T016 [US1] Verify the project: `cd ioc-radar && uv sync && uv run pytest --cov=ioc_radar --cov-fail-under=80 -q` (same test count and no lower coverage than T002, T004's tests now green), `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`; then `uv run python scripts/generate_proto.py` and `git status --short ioc-radar/src/ioc_radar/generated` shows no change
- [x] T017 [US1] Rename the workflow with `git mv .github/workflows/ioc-ce-security-detections.yml .github/workflows/ci.yml`; in `.github/workflows/ci.yml` set `name: ci`, change both path filters to `ioc-radar/**` and `.github/workflows/ci.yml`, the two `working-directory` values to `ioc-radar`, and `--cov=ioc_radar`; confirm it does not clash with the names in `.github/workflows/lint.yml` and `stale.yml`
- [x] T018 [US1] Build and smoke the container: `make ce-build` (needs registry credentials; if missing, the command names the registry, report that and stop this task) then `ioc-radar/scripts/smoke-container.sh`; the image is named for the `ioc-radar` service and `/health`, `/metrics`, `/callback` respond

**Checkpoint**: US1 complete; the project is `ioc-radar` and independent of the other stories (stack scripts still name the old service until US2).

---

## Phase 4: User Story 2 - Deployment and scripting use the new name (Priority: P1)

**Goal**: the full stack starts from the renamed service with no manual edits.

**Independent Test**: `docker compose --env-file .env.example config --services | grep -x ioc-radar` succeeds; `make test-stack` passes with the baseline count and renamed assertions; a real `make stack-up` brings `ioc-radar` up healthy and registered.

- [x] T019 [US2] In root `docker-compose.yml` change the `include` path to `ioc-radar/docker-compose.yml` and the header comment (line 5) to name `ioc-radar`; leave `name: ioc-governance-security-detections-ce` unchanged
- [x] T020 [P] [US2] In `deploy/docker-compose.cf-overrides.yml` rename the service key (line 17) to `ioc-radar`
- [x] T021 [P] [US2] In `deploy/event-exporter-rules.yaml` change the five `callback_url` lines (14, 17, 20, 23, 26, commented and active) to `http://ioc-radar:9100/callback`
- [x] T022 [US2] In `scripts/bash/stack.sh` rename the service in `REQUIRED_SERVICES` (line 41), the `build-ce` comments (lines 9 and 358), the container filter `label=com.docker.compose.service=ioc-radar` (line 373), `compose build ioc-radar` (line 489), and set `namespace="ioc.ce.radar.$item"` with its comment (lines 382 and 388)
- [x] T023 [US2] In `scripts/bash/test-stack.sh` rename the service in the 13 lines that name it (fixtures, stubs, assertions near lines 125, 151, 160, 177, 232, 244, 264, 317) and the fixture folder `FIXTURE/ioc-radar`; assertions are renamed, never loosened or removed
- [x] T024 [P] [US2] In `Makefile` change the `ce-build` help text (line 14) to name `ioc-radar`; in `.env.example` change `IOCCE_CE_HOST=ioc-radar` (line 21)
- [x] T025 [US2] Verify configuration and scripts: `shellcheck scripts/bash/*.sh`, `make test-stack` (baseline pass count from T002, namespace assertions from T004 now green), and with `cognition-fabric/.env` present `docker compose --env-file .env.example config --services | grep -x ioc-radar`
- [ ] T026 [US2] Start the real stack and check it (needs the credentials in `cognition-fabric/.env`; run `make stack-down` first if the old stack is up, then `docker ps -a --filter "name=ioc-ce-security-detections"` must list nothing). Check the untracked `.env` by key name only, never printing values: `grep -c '^IOCCE_CE_HOST=' .env` and `grep -c '^IOCCE_CE_NAME=' .env`; if either is set, `grep -q '^IOCCE_CE_HOST=ioc-radar$' .env` (and likewise for the name) must succeed, otherwise the old value overrides the new compose default and the platform would call a host that no longer exists, so fix it as in quickstart step 4. Follow `specs/013-rename-to-ioc-radar/quickstart.md` steps 1-7 once and time them (SC-006), and compare the time to ready with `baseline.md` (SC-003). Then `make stack-up` reports all services ready including `ioc-radar`, the event exporter callback reaches `http://ioc-radar:9100/callback`, the CE registers with CFN under `ioc-radar` (it is a new CE identity with a new `ce_id`, FR-019; check the CFN CE list and the CE log, and that the old registration is the only other entry, research D2), and after an experiment `make stack-store-query SESSION_ID=<id>` reads `ioc.ce.radar.output`; then `make stack-down`. If credentials are missing, say which and mark the task skipped, not done

  **Result (partial, left unchecked on purpose)**: `.env` had the previous `IOCCE_CE_HOST`; fixed that one line. `make stack-up` exited 2 after about 58 s because Compose 5.7.0 `up --wait` aborts when a one-shot init container exits (`container ioc-scale-oxp-rabbitmq-init exited (0)`); all required services were running and `ioc-radar` and `oxp-api` were healthy a few seconds later, the CE registered as a new CE (`POST` 201, new `ce_id`), a restart took the documented 409 then PATCH path with the same `ce_id`, the CFN container reached `http://ioc-radar:9100/health`, `make stack-store-query` asked for `ioc.ce.radar.output`, and `make stack-down` left no containers. Not run: `make stack-experiment` (it spends model-gateway credits) and the 10-minute upgrade timing. Whether the `--wait` abort also happens on `main` was not tested.

**Checkpoint**: US1 and US2 give a working renamed stack.

---

## Phase 5: User Story 3 - Documentation introduces RADAR (Priority: P2)

**Goal**: current docs present the project as RADAR with the expansion at first use, and carry the upgrade note.

**Independent Test**: in each current doc, the first `RADAR` is followed by "Rogue Agents Detection, Attribution, and Response", no doc uses RADAR before that, and no current doc names the old project.

- [x] T027 [US3] Rewrite `ioc-radar/README.md`: title `ioc-radar` (no acronym in the heading, because a heading counts as a use) and a first sentence that says "RADAR (Rogue Agents Detection, Attribution, and Response) is ..."; replace every old path, command, image and hostname; set the namespace to `ioc.ce.radar.<kind>` at lines near 12 and 25 and reword the legacy "layout change (feature 010)" sentence to call the earlier namespaces "the old namespaces" (old text about them stays as history without spelling the old namespace string, so the check passes); mention the new default `IOCCE_CE_NAME` and `ioc-radar.v1`; add a short upgrade section that links to `specs/013-rename-to-ioc-radar/quickstart.md` and states in words (without spelling any old name, because the check has no allowlist) that the project, service, CE name and store namespaces were renamed, that results under the previous namespaces are no longer read, and that readers must move to `ioc.ce.radar.*` (FR-012, FR-017), and that the CE registers as `ioc-radar` and so gets a new platform identity and `ce_id` (FR-019)
- [x] T028 [US3] Rewrite `README.md` (root): keep the repository title, introduce RADAR with its expansion in the first paragraph and say the service is `ioc-radar`; replace the 17 old-name lines (folder table row, run and test commands, namespace in the `stack-store-query` row near line 106, hostnames near lines 122 and 126, the workflow table row near line 165 → `ci.yml` "Lint, type-check and test the service (coverage floor 80%) on changes under `ioc-radar/`"); add a short "Upgrading from the previous project name" section that links to `specs/013-rename-to-ioc-radar/quickstart.md` (which lives under `specs/`, so it may spell the old names) and summarizes the steps without spelling any old name
- [x] T029 [P] [US3] Update `CLAUDE.md`: replace the old paths and namespace in the hand-maintained constraints (lines 29, 41), expand RADAR at its first use there, add a feature 013 amendment line, written with the new names only (project `ioc-radar`, package `ioc_radar`, namespace `ioc.ce.radar.*`, schema `ioc-radar.v1`, workflow `ci.yml`, kept names `IOCCE_`, `ioc.ce.v1.CognitionEngine`, `DETECTIVE`), and update the "(feature 003-005 ... feature 007 amendments ...)" heading to mention 013; leave the `SPECKIT` block to the script
- [x] T030 [P] [US3] Add a one-line comment with the RADAR expansion at its first use in `.env.example` (next to the `IOCCE_CE_HOST` line); confirm `CONTRIBUTING.md`, `SECURITY.md`, `docs/plans/*` and `deploy/mas-onboarding/*` need no change (they name only the repository or the techniques submodule)
- [x] T031 [US3] Check the acronym rule: `git grep -n -w RADAR -- '*.md' '*.example' ':!specs'`; for each file the first hit is followed on the same line or the next sentence by the full expansion, and none of the files uses RADAR earlier; fix any that fail. `scripts/bash/check-no-old-name.sh` reports nothing in docs

**Checkpoint**: docs done.

---

## Phase 6: User Story 4 - The rename is recorded and history is left alone (Priority: P3)

**Goal**: earlier specs unchanged; this spec holds the mapping.

**Independent Test**: no diff in `specs/001*` to `specs/012*`.

- [x] T032 [US4] Run `git diff --exit-code main -- specs ':!specs/013-rename-to-ioc-radar'` (exit 0, no output) and confirm `specs/013-rename-to-ioc-radar/contracts/names.md` and `spec.md` state the old and new names

---

## Phase 7: Polish and cross-cutting

- [x] T033 Run the full checks: `scripts/bash/check-no-old-name.sh` (silent, exit 0), `make ci` (markdown, yaml, python, json lint; fix findings in files this feature touched), `make test-stack`, the project pytest with coverage, and the secret scan gate from `docs/plans/TESTING.md`; no credentials or setting values in the diff
- [x] T034 Clean up: `ls ioc-ce-security-detections 2>&1` says no such directory (remove a stale one with `rm -rf`), `git submodule status` unchanged, `git status --short` shows renames (`R`) for the folder, package and workflow
- [x] T035 Update `docs/plans/ARCHITECTURE.md` only if it names the project, namespace or service (`grep -n -i 'security.detections\|ioc.ce' docs/plans/*.md`; the plan found none)
- [x] T036 Write the PR notes (do not open the PR unless asked): rename summary; the `ci` required check name to update in repository settings; consumers of the old store namespaces and of `details.schema` must update; the CE registers under `ioc-radar`; the `uv.lock` path used (T015); baseline and final test counts (T002, T033); the quickstart upgrade steps

---

## Dependencies and order

```text
Phase 1 (T001-T002)
  -> Phase 2 (T003, T004 red checks; T005, T006 moves)
       -> US1 (T007-T018)
       -> US2 (T019-T026)   needs T005; T025 needs US1's T011 (namespace) to go green; T026 needs T018 image
       -> US3 (T027-T031)   can start after T006; T031 needs T027-T030
       -> US4 (T032)        any time after Phase 2; final run in Phase 7
  -> Phase 7 (T033-T036) after all stories
```

- T003 and T004 touch different files and may run together, but both before T005.
- T005 then T006 are sequential.
- Within US1: T007 and T008 first; then T009-T014 are parallel (different files); T015 after T008; T016 after T007-T015; T017 is independent of T007-T016 but before T033; T018 after T013, T014, T016.
- Within US2: T019 first; T020, T021, T024 parallel; T022 and T023 are separate files but T023 assertions depend on T022's names; T025 after T019-T024; T026 last.
- US3: T027 and T028 are separate files and may run in parallel with T029, T030; T031 last.
- `scripts/bash/test-stack.sh` is edited by T004 (namespace lines) and T023 (service names): do T004 first.

## Parallel examples

```text
After T006:   T007 and T008, then T009 T010 T011 T012 T013 T014 together
After T019:   T020 T021 T024 together
Docs:         T027 T028 T029 T030 together (US3 can run beside US2 once T006 is done)
```

## Implementation strategy

- **MVP**: Phases 1-3 (through T018). The project builds, tests and containerizes as `ioc-radar`; the stack scripts still point at the old service until US2, so the stack does not start between US1 and US2. Do not stop there.
- **Real deliverable**: US1 and US2 together (both P1), because the stack depends on both. Then US3 (P2) and US4 (P3), then Phase 7.
- **Red before green**: do not skip T003 and T004; seeing them fail proves the checks detect the old names.
- **If blocked**: registry credentials (T015, T018) and platform credentials (T026) are outside the repo; use the fallback or mark the task skipped and say so in the PR notes.
