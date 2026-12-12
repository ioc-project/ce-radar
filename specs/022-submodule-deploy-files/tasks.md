# Tasks: Platform and enforcement-proxy files from git submodules

**Input**: `/specs/022-submodule-deploy-files/` (spec.md, plan.md, research.md, data-model.md, contracts/, quickstart.md)
**Prerequisites**: plan.md, spec.md
**Tests**: Required by FR-011 and the constitution (test-first): the cases in `scripts/bash/test-stack.sh` are changed or added before the code they cover and must fail first.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 run from submodules, US2 one `.env` and generated settings, US3 fail fast, US4 update by pointer

## Phase 1: Setup

- [x] T001 Confirm the pins and a clean start: `git submodule status` is empty; read the commits in `deploy/cognition-fabric.lock` (`7835cab42700434b0c9ffb747ee7e3c33ccc17e1`) and `deploy/enforcement-proxy.lock` (`39d6e87fa8a9a988896a00ed19b3ae8ed460d84f`); the branch is `feat/022-submodule-deploy-files`
- [x] T002 Record in `specs/022-submodule-deploy-files/research.md` (R8) the list of files that stay in `deploy/` (`docker-compose.cf-overrides.yml`, `event-exporter-rules.yaml`, `mad_attack_env/`, `enforcement-proxy-identities.default.yaml`) and the list that is removed (everything in `deploy/cognition-fabric.lock`, the tree `deploy/enforcement-proxy/`, both locks)

---

## Phase 2: Foundational (blocks every story)

- [x] T003 Update the failing tests in `scripts/bash/test-stack.sh` for the new layout before any code: the fixtures (`new_fixture`, `new_proxy_fixture`, `render_stack_config`) provide the submodule layout (platform compose file at `deploy/cognition-fabric/deploy/docker-compose.yml`, the `.env` link, `deploy/cognition-fabric/.env.example`, the proxy tree under `deploy/enforcement-proxy/`); `test_32_missing_vendored_compose_file` and its neighbours (`test_32a`..`test_32d`) check the submodule paths and messages; `render_stack_config` builds its env file the way setup does (`.env.example` followed by `deploy/cognition-fabric/.env.example`) and passes that to `--env-file`, so removing the platform block from `.env.example` does not change the render (research R1) — done: fixtures build the composed env file and the link; tests `test_32`, `test_32e`..`test_32i`, `test_p30`, `test_p31`..`test_p31c`
- [x] T004 Remove the copies and locks: `git rm -r` the files listed in `deploy/cognition-fabric.lock` (compose file, `docker-db/`, `demo-ce/`, `scripts/`, `clickhouse-rabbitmq-config.xml`, `event-exporter-config.yaml`, `otel-collector-config.yaml`), `deploy/cognition-fabric.lock`, `deploy/enforcement-proxy.lock` and the committed `deploy/enforcement-proxy/` tree (first, so the proxy submodule can take the path of the old tree) — done (git rm of the copies and both locks; the committed proxy tree removed first)
- [x] T005 Create the submodules at the pinned commits: `git submodule add https://github.com/ioc-project/cognition-fabric deploy/cognition-fabric` then check out `7835cab42700434b0c9ffb747ee7e3c33ccc17e1`; `git submodule add https://github.com/ioc-project/enforcement-proxy deploy/enforcement-proxy` then check out `39d6e87fa8a9a988896a00ed19b3ae8ed460d84f`; `.gitmodules` records both — done: pins `7835cab` and `39d6e87`
- [x] T006 Point the root `docker-compose.yml` at `deploy/cognition-fabric/deploy/docker-compose.yml` (keep the override file and `env_file: .env`); update the comments at its top; check `deploy/docker-compose.cf-overrides.yml` still merges (its paths are already absolute variables)

**Checkpoint**: submodules present at the pins; `docker compose config` renders with the link in place (T008 creates it for real).

---

## Phase 3: User Story 1 - Run the stack from the submodules (P1) MVP

**Goal**: `make stack-up` works from the submodule files; proxy off renders as before, paths aside.
**Independent test**: render and compare with the golden file; run the stack tests.

- [x] T007 [US1] In `scripts/bash/stack.sh` replace `VENDORED_COMPOSE="deploy/docker-compose.yml"` and every platform path with the submodule paths (compose file, `deploy/cognition-fabric/deploy/.secrets` used by `mkdir -p` in setup, the message at the "service missing from the merged compose config" check); keep `EVENT_EXPORTER_CONFIG_FILE` pointing at `deploy/event-exporter-rules.yaml`
- [x] T008 [US1] In `scripts/bash/stack.sh` `cmd_setup`: create the link `deploy/cognition-fabric/.env` -> `../../.env` (relative to the link's directory); keep a regular file at that path and say so; never edit another submodule file — done in `cmd_setup`
- [x] T009 [US1] In `scripts/bash/stack.sh` set `PROXY_LAUNCHER` and the `enforcement-images.sh` source to the proxy submodule paths (they equal the old paths; confirm no change is needed) and replace the "restore with `git checkout -- deploy/enforcement-proxy`" hints with `git submodule update --init`
- [x] T010 [US1] Regenerate `tests/golden/stack-config.proxy-off.yaml` (keep its license header) and make `test_p32_proxy_off_config_unchanged` compare it; the expected diff against the old golden file is exactly the eight platform `source:` path lines (config files, scripts, `.secrets`); review it as such. Any other differing line means the env file is incomplete: fix the fixture, not the golden file — done: the golden diff against the old file is the 8 platform `source:` lines
- [x] T011 [US1] Update `test_p30_proxy_vendored_set` and `test_p30b_proxy_imports_resolve` in `scripts/bash/test-stack.sh`: no lock file; check the proxy launcher, libraries and recipe files exist under `deploy/enforcement-proxy/` and the imports of its Python resolve (same ast check, now over the submodule tree)
- [x] T012 [US1] Add a test in `scripts/bash/test-stack.sh` that `.gitmodules` lists exactly `deploy/cognition-fabric` and `deploy/enforcement-proxy` with their upstream URLs, that `git ls-files -s` shows both as mode 160000 (submodule entries), and that each working tree holds its key file (the platform compose file, the proxy launcher). The pinned SHAs are recorded only in T001 and in the migration note (T026), never in a test — done as `test_32h_submodules_are_recorded`

**Checkpoint**: `bash scripts/bash/test-stack.sh` passes up to the settings tests (US2 next).

---

## Phase 4: User Story 2 - One `.env` and generated settings (P1)

**Goal**: `make stack-setup` generates `.env` and `.env.proxy` from this repository's keys and the submodules' templates; the platform reads the one `.env`.
**Independent test**: run setup in a fixture and inspect both files.

- [x] T013 [US2] Add the failing tests in `scripts/bash/test-stack.sh`: setup creates `.env` = this repository's keys then the platform template (`deploy/cognition-fabric/.env.example`); an existing `.env` and `.env.proxy` are kept; `.env.proxy` has the switch, the proxy sample in place of the marker, then the stack values, so the last assignment of `CF_ENFORCEMENT_ADDRESS`, `CF_ENFORCEMENT_ALLOW_PLAINTEXT` and `RUNTIME_IMAGES` is the stack's; the committed `.env.example` and `.env.proxy.example` hold no upstream block (replace `test_p31_proxy_settings_template`); with the proxy submodule absent setup still succeeds and says the sample is missing; the link and `deploy/cognition-fabric/.secrets`-style directory exist after setup; the submodule working tree reports nothing (`git -C ... status --short` empty) in a fixture that is a git repository
- [x] T014 [US2] Edit `.env.example`: remove the `# BEGIN/END cognition-fabric .env.example` block and its drift-check comment; keep this repository's `IOCCE_*` keys; add a header line saying the platform template is appended at setup
- [x] T015 [US2] Edit `.env.proxy.example`: keep the switch, then a marker line `# @@ENFORCEMENT-PROXY-SAMPLE@@`, then the stack values (`CF_ENFORCEMENT_ADDRESS`, `CF_ENFORCEMENT_ALLOW_PLAINTEXT`, `RUNTIME_IMAGES`); remove the verbatim upstream block
- [x] T016 [US2] In `scripts/bash/stack.sh` `cmd_setup`: build `.env` and `.env.proxy` as in T013 (mode 600 for `.env.proxy` as now; no overwrite); read the keys the checks need from the generated files; when `.env` already exists, print one line saying new upstream keys are in `deploy/cognition-fabric/.env.example`; update the "former submodule" note for the old `cognition-fabric/` directory, which is now the real submodule path (remove that note and `test_32d_leftover_cognition_fabric_directory` accordingly) — done (`create_env`, `create_proxy_settings`); `test_32d` removed
- [x] T017 [US2] Make T013 pass; run `bash scripts/bash/test-stack.sh`

**Checkpoint**: setup, generated settings and the one `.env` verified by tests.

---

## Phase 5: User Story 3 - Fail fast when a submodule is missing (P2)

**Goal**: a missing submodule stops `stack-up` before anything starts, with the fix named.
**Independent test**: remove the submodule files in a fixture and run `stack-up`.

- [x] T018 [US3] Add the failing tests in `scripts/bash/test-stack.sh`: platform compose file missing -> non-zero exit, no docker call, message names the file and `git submodule update --init`; `.env` link missing -> names `make stack-setup`; proxy on and launcher missing -> names the launcher and `git submodule update --init`; proxy off and proxy submodule missing -> start proceeds; a submodule with a local edit (a modified tracked file) does not stop `stack-up` and the edit is left untouched; `stack-setup` with the platform submodule missing fails, names `git submodule update --init` and creates no settings file (F6)
- [x] T019 [US3] Implement in `scripts/bash/stack.sh` the checks and messages of `contracts/setup-and-checks.md` (platform file, link, proxy launcher only when the proxy is on); make T018 pass; assert in the fixture that no docker call happened before the failure (SC-004)

**Checkpoint**: the three fail-fast cases covered.

---

## Phase 6: User Story 4 - Update by moving a pointer (P2)

**Goal**: no copy drift machinery; CI fetches submodules; Dependabot proposes pointer updates.
**Independent test**: search the repository for the removed items; workflows parse.

- [x] T020 [P] [US4] Remove `scripts/bash/check-compose-drift.sh` and `scripts/bash/test-check-compose-drift.sh`, the `ci-compose` target and its entry in the `ci` loop in `Makefile`, and the `VENDORED` handling in `Makefile` (the lint file lists)
- [x] T021 [P] [US4] In `.github/workflows/schema-drift.yml` remove the `compose-drift` job and the `deploy/*.lock`, `check-compose-drift.sh` path triggers and header lines (keep the schema-drift job); in `.github/workflows/lint.yml` remove the lock-file and proxy-tree exclusions (first confirm whether the linter walks submodule files and record the answer in the commit message; if it does, exclude `deploy/cognition-fabric/` and `deploy/enforcement-proxy/` instead)
- [x] T022 [P] [US4] In `scripts/bash/check-license-headers.sh` and `scripts/bash/test-check-license-headers.sh` remove the lock-file and `prefix=` skips (the submodule paths are not tracked files of this repository; verify with `git ls-files`, keep a skip only if a submodule file is listed, and record in the commit message what each check walks)
- [x] T023 [P] [US4] Add `with: submodules: true` to the `actions/checkout` steps of `.github/workflows/ci.yml` (stack tests) and `.github/workflows/lint.yml`; `docs.yml`, `docker-build-*` and the schema job of `schema-drift.yml` do not read the submodule files and stay unchanged; add the `gitsubmodule` ecosystem (weekly, directory `/`) to `.github/dependabot.yml` — done in part: Dependabot `gitsubmodule` added. No workflow job runs the stack tests or reads the submodule files (the super-linter and `make ci` use `git ls-files`), so no checkout got `submodules: true`; add it to the first job that needs the files
- [x] T024 [US4] Search for leftovers and fix them: `grep -rn "cognition-fabric.lock\|enforcement-proxy.lock\|check-compose-drift\|ci-compose\|VENDORED" .` outside `specs/` and `docs/migrations/`

---

## Phase 7: Polish and cross-cutting

- [x] T025 [P] Docs: update `docs/operations/stack.md` (submodule setup, update workflow, the vendored-files section becomes a submodule section, the drift row removed), `docs/getting-started/full-stack.md`, `docs/development/ci.md` (drift checks, the jobs), `README.md` (the vendored-files paragraph), `docs/plans/TESTING.md` if it lists the drift check
- [x] T026 [P] Write `docs/migrations/022-submodule-deploy-files.md` (what changed, a leftover `cognition-fabric/` directory at the repo root from feature 012 is unused and can be deleted, migrating an existing checkout with `git pull && git submodule update --init && make stack-setup`, updating a submodule, what is removed); add a pointer line to `docs/migrations/021-enforcement-proxy-stack.md`
- [x] T027 [P] Update `CLAUDE.md`: the "Full-stack constraints" line (no submodules -> two submodules, lock files and drift check removed), the "Enforcement proxy" line (files from the submodule, settings generated, no lock), keep the Tech Stack block generated by the plan step
- [x] T028 Run `bash scripts/bash/test-stack.sh`, shellcheck on the changed scripts, `make ci-license ci-yaml ci-md docs-build`, and `make -n ci`; fix what fails
- [ ] T029 Live run (by the user or with their go-ahead): fresh clone with submodules, `make stack-setup`, `make stack-up`, `make stack-down`; with `IOCCE_ENFORCEMENT_PROXY=true` and a workload the launcher starts from the submodule; record the result in `specs/022-submodule-deploy-files/quickstart.md`, including that `git -C deploy/cognition-fabric status --short` and the same for `deploy/enforcement-proxy` print nothing — PARTLY: `make stack-setup` on the real checkout created the link, kept `.env`/`.env.proxy`; both submodules report no change; `docker compose config` renders; the proxy launcher `doctor` accepts the submodule layout. Not run: `make stack-up` (live)
- [ ] T030 Open the pull request (stacked on PR #82's branch or after it merges) with the checklist of the spec's success criteria SC-001..SC-006 — see the pull request

---

## Dependencies and order

- Phase 1, then Phase 2 (T003 tests first, T004 (remove) before T005 (add), then T006).
- US1 (Phase 3) before US2 and US3 (they share `stack.sh`); US2 and US3 are sequential edits of the same file. US4 (Phase 6) is independent of US2 and US3 and its tasks marked [P] touch different files.
- Polish after all stories; T029 and T030 last.

## Parallel examples

- After Phase 2: T020, T021, T022, T023 (different files).
- Polish: T025, T026, T027.

## Implementation strategy

MVP is Phase 1-3: the stack runs from the submodules with the single `.env` link, verified by the golden diff. Then generated settings (US2), fail-fast (US3), removal of the drift machinery and CI (US4), docs.
