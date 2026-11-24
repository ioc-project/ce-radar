---

description: "Task list for feature 012: drop the ioc-scale-cf-deployment submodule"
---

# Tasks: Drop the ioc-scale-cf-deployment submodule

**Input**: Design documents from `/specs/012-drop-cf-deployment-submodule/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/stack-script.md, quickstart.md

**Tests**: The spec requires the existing stack smoke tests to be updated and pass (FR-010). No new test framework; changes go into `scripts/bash/test-stack.sh`.

**Organization**: by user story. All paths are relative to the repo root `/Users/jenapper/Caches/GitHub/ioc-governance-security-detections-ce`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: US1 start the stack from the new source, US2 settings and credentials, US3 old submodule gone

## Phase 1: Setup

- [x] T001 Confirm `cognition-fabric` is checked out at the pinned commit (`git submodule status`, `cognition-fabric/deploy/docker-compose.yml` and `cognition-fabric/.env.example` exist), and run `make test-stack` once on the unchanged tree to record the baseline result

---

## Phase 2: Foundational

No blocking work beyond T001; the three stories touch different files except `scripts/bash/test-stack.sh`, whose edits are ordered below (T005 before T009).

---

## Phase 3: User Story 1 - Start the full stack from the new platform source (Priority: P1) MVP

**Goal**: the merged compose is built from `cognition-fabric/deploy/docker-compose.yml` with the same services, ports and CE registration.

**Independent Test**: `docker compose --env-file .env.example config` succeeds with `cognition-fabric/.env` present and lists every required service; `make test-stack` config tests pass.

- [x] T002 [US1] In `docker-compose.yml` change the `include` path from `ioc-scale-cf-deployment/docker-compose.yml` to `cognition-fabric/deploy/docker-compose.yml`, the first `env_file` from `ioc-scale-cf-deployment/.env` to `cognition-fabric/.env` (keep `.env` second), and update the header and inline comments to name `cognition-fabric`
- [x] T003 [P] [US1] In `deploy/docker-compose.cf-overrides.yml` update the header comment: overrides merge into `cognition-fabric/deploy/docker-compose.yml` and paths resolve against `cognition-fabric/deploy/`
- [x] T004 [US1] In `scripts/bash/stack.sh` update the comment above the `EVENT_EXPORTER_CONFIG_FILE` and `OTEL_COLLECTOR_CONFIG_FILE` exports to name `cognition-fabric/deploy/` (behavior unchanged)
- [x] T005 [US1] In `scripts/bash/test-stack.sh` change `ensure_submodule_envs` (about line 79) to create `cognition-fabric/.env` from `cognition-fabric/.env.example` when absent, and keep the cleanup of exactly what it created
- [x] T006 [US1] Render the real merged config (`docker compose --env-file .env.example config --format json` with `EVENT_EXPORTER_CONFIG_FILE` and `OTEL_COLLECTOR_CONFIG_FILE` exported as absolute paths; if `cognition-fabric/.env` is absent, copy `cognition-fabric/.env.example` to it first and delete exactly that copy afterwards). Check: every name in `REQUIRED_SERVICES` is present; every port in `DEFAULT_PORTS` is published by the stated service; `ioc-scale-cf-demo-ce` has profile `demo-ce`; the project name is `ioc-governance-security-detections-ce` and not the included file's `ioc-scale-cf-deployment`; the CE registers with `http://ioc-scale-cfn-svc:9002`. If anything differs, fix `REQUIRED_SERVICES`/`DEFAULT_PORTS` in `scripts/bash/stack.sh` and the config assertions in `scripts/bash/test-stack.sh`, and record the result under R4 in `specs/012-drop-cf-deployment-submodule/research.md`
- [x] T007 [P] [US1] Compare variable names defined in `.env.example` with those in `cognition-fabric/.env.example`; report any clash (this repo's `.env` is read last and would override the platform value) and rename or document it in `.env.example`; record the result in `specs/012-drop-cf-deployment-submodule/research.md`

**Checkpoint**: the stack config renders from the new source.

---

## Phase 4: User Story 2 - Settings and credentials come from the new location (Priority: P1)

**Goal**: setup and start checks use `cognition-fabric/.env`, `cognition-fabric/deploy/.secrets` and name only new paths.

**Independent Test**: with a missing submodule file, a missing settings file or blank/placeholder keys, `stack.sh setup` and `stack.sh up` fail or report as in `contracts/stack-script.md`; `make test-stack` passes.

- [x] T008 [US2] In `scripts/bash/stack.sh`: set the second `SETTINGS_FILES` entry to `cognition-fabric/.env|cognition-fabric/.env.example|OPENAI_API_KEY AI_GATEWAY_API_KEY AI_GATEWAY_BASE_URL NEXTAUTH_SECRET`; set the first `SUBMODULE_FILES` entry to `cognition-fabric|cognition-fabric/deploy/docker-compose.yml`; change `mkdir -p ioc-scale-cf-deployment/.secrets` to `mkdir -p cognition-fabric/deploy/.secrets` and fix its comment
- [x] T009 [US2] In `scripts/bash/test-stack.sh` update the fixture and assertions to the new layout: `new_stack_fixture` (about lines 260-263: create `cognition-fabric/deploy/docker-compose.yml` and `cognition-fabric/.env`), `new_setup_fixture` (about lines 405-406: template is `cognition-fabric/.env.example`), `SETTINGS_FILES`, and every assertion about the CF env, secrets directory (now `cognition-fabric/deploy/.secrets`), missing-submodule and placeholder cases (about lines 426-484), so messages are asserted to name `cognition-fabric/...`
- [x] T010 [US2] In `scripts/bash/test-stack.sh` add two assertions: no setup/up output contains `ioc-scale-cf-deployment`, and a leftover `ioc-scale-cf-deployment/` directory in the fixture is ignored (no read, no error)
- [x] T011 [P] [US2] In `.env.example` replace the comment naming `ioc-scale-cf-deployment/.env` with `cognition-fabric/.env`, created from its `.env.example` by `make stack-setup`
- [x] T012 [US2] Run `shellcheck scripts/bash/stack.sh scripts/bash/test-stack.sh` and `make test-stack`; fix failures

**Checkpoint**: setup, start checks and smoke tests use the new location only.

---

## Phase 5: User Story 3 - The old submodule is gone from the repo (Priority: P2)

**Goal**: no trace of `ioc-scale-cf-deployment` outside historical specs, and the submodule is removed.

**Independent Test**: `git grep -n "ioc-scale-cf-deployment" -- . ':!specs'` is empty; `git submodule status` has no such entry; the directory and `.git/modules/ioc-scale-cf-deployment` are gone.

- [x] T013 [P] [US3] In `README.md` update the submodule table row (now `cognition-fabric/`, its `deploy/docker-compose.yml` is the basis of the stack, read only), the paragraph at about line 76, the prerequisites (lines 83-84), the edit command (line 92), the `make stack-setup` row (line 101; secrets directory `cognition-fabric/deploy/.secrets`) and the troubleshooting entry (line 123); add a short "Migrating from the old layout" section from `specs/012-drop-cf-deployment-submodule/quickstart.md`
- [x] T014 [P] [US3] In `CLAUDE.md` change the full-stack environment line (about line 38) to name the `cognition-fabric` submodule's `deploy` compose, outside the `SPECKIT` markers
- [x] T015 [US3] Ask the user to confirm their credentials from `ioc-scale-cf-deployment/.env` are saved (the untracked file is deleted with the directory; nothing copies it). Wait for the answer before T016
- [x] T016 [US3] Remove the submodule: `git submodule deinit -f ioc-scale-cf-deployment`, `git rm -f ioc-scale-cf-deployment` (drops the `.gitmodules` section), `rm -rf .git/modules/ioc-scale-cf-deployment`; confirm `.gitmodules` keeps the other three entries and the staged `cognition-fabric` entry
- [x] T017 [US3] Verify: `git grep -n -I "ioc-scale-cf-deployment" -- . ':!specs'` returns nothing; `git submodule status` lists no old entry; `ls ioc-scale-cf-deployment` fails; `git -C cognition-fabric status --porcelain` shows no changes to tracked files (FR-011); run `make test-stack` again (config tests now run without the old directory)

**Checkpoint**: the repo has no dependency on the old submodule.

---

## Phase 6: Polish

- [x] T018 Walk through `specs/012-drop-cf-deployment-submodule/quickstart.md` on the real tree: `make stack-setup` (creates `cognition-fabric/.env` and `cognition-fabric/deploy/.secrets` without overwriting), and, if Docker has the memory and the credentials are in place, `make stack-up` to confirm all services are healthy and the CE registers with CFN; report if the full start was not run. Count the manual steps against the old flow (SC-001); the 5-minute migration figure in SC-005 is an estimate, not measured (the full `make stack-up` was run and checked by the developer)
- [x] T019 [P] Run the repo lint targets that cover the changed files (`make ci-md`, `make ci-yaml`; `make ci` if time allows) and fix findings
- [x] T020 Update `specs/012-drop-cf-deployment-submodule/checklists/requirements.md` notes with the final findings from T006 and T007

---

## Dependencies & Execution Order

- T001 first.
- US1 (T002-T007) before US2: T006 needs T002 and T005; T005 and T009/T010 edit the same file, so T009 follows T005.
- US2 (T008-T012): T008 before T009; T012 last in the phase. T011 is independent.
- US3: T013 and T014 can start any time after T002; T015 gates T016; T016 and T017 come after T012 so the tests that ran with the old directory present are green first.
- Polish after US3.

### Parallel opportunities

- T003 with T002/T004 (different files); T007 with T006; T011 with T008/T009; T013 with T014; T019 with T018.

## Implementation Strategy

- **MVP**: Phase 3 (US1) renders a working stack from the new source while the old submodule still exists, so it can be backed out cleanly.
- **Then** US2 (settings and checks), then US3 (docs and removal, destructive step last and confirmed).
- Do not edit any tracked file inside `cognition-fabric`; do not commit credentials; do not print setting values.
