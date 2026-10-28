# Tasks: Full-Stack Local Environment

**Input**: Design documents from `/specs/003-full-stack-compose/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: Included. Constitution Principle IV requires test-first, and plan.md names `scripts/bash/test-stack.sh` and `docker compose config` assertions as the quality gates. Write each test task first and watch it fail before the implementation task that follows it.

**Organization**: Grouped by user story. `stack.sh` is one file, so tasks that edit it are sequential (no `[P]`).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story the task belongs to (US1..US4)

## Path Conventions

Infrastructure at the repository root and in `deploy/`; shell logic in `scripts/bash/`. Submodule tracked files are never edited (FR-013).

---

## Phase 1: Setup

**Purpose**: Tooling and ignore rules that every later task relies on.

- [X] T001 Add `.env` to `/.gitignore` so the root settings file is never committed (FR-011)
- [X] T002 [P] Remove the obsolete `version: '3.8'` line (and the now-redundant `---` if it ends up leading) from `deploy/docker-compose.overlay.yml`; change nothing else
- [X] T003 [P] Create `scripts/bash/test-stack.sh`: a bash 3.2 test harness (helpers `assert_eq`, `assert_contains`, `assert_fails_naming`, a temp-dir fixture for the `setup` and preflight tests only (copies the scripts and template files, never the submodules or the real `.env` files), summary and non-zero exit on any failure) with no test cases yet; run `shellcheck` on it

---

## Phase 2: Foundational (blocks all user stories)

**Purpose**: The compose definition and wiring files. No story can be validated without a config that merges cleanly.

### Tests first

- [X] T004 Add config tests to `scripts/bash/test-stack.sh` for quickstart scenarios 1 and 2: `docker compose --env-file .env.example config` exits 0 with no warnings (run against the real tree, because `include` paths are relative to it: create the two submodule `.env` files empty only if absent, and remove exactly those in a `trap`; both paths are git-ignored, so submodule status stays clean); merged config has no duplicate service and each host port has one publisher; sample app `OTLP_HTTP_ENDPOINT` is `http://host.docker.internal:4318`; `EVENT_EXPORTER_CONFIG_FILE` exported as an absolute repo path in the test environment and the merged exporter service mounts that absolute path onto `/config.yaml`; CE has `IOCCE_PORT=9100` and `IOCCE_OXP_API_BASE_URL=http://host.docker.internal:8081`; `CLICKHOUSE_DATABASE=default` for exporter, API and workers. Confirm they fail.
- [X] T005 Add rules-contract tests to `scripts/bash/test-stack.sh`: `deploy/event-exporter-rules.yaml` parses as YAML, has at least one rule, and every `callback_url` equals `http://host.docker.internal:9100/callback` (contracts/local-settings.md). Confirm they fail.

### Implementation

- [X] T006 [P] Create `.env.example` at the repository root per contracts/local-settings.md (`IOCCE_PORT=9100`, `IOCCE_OXP_API_BASE_URL`, `IOCCE_CHECK_INTERVAL_SECONDS`, `CLICKHOUSE_*` with `CLICKHOUSE_DATABASE=default` and `# legit:ignore` on the password line, `MLFLOW_HOST`, `MLFLOW_PORT`). No secrets. Do not put `EVENT_EXPORTER_CONFIG_FILE` here: a relative path would resolve against `ioc-scaling-oxp/`; `stack.sh` sets it (T013).
- [X] T007 [P] Create `deploy/event-exporter-rules.yaml` with the four generic rules from contracts/local-settings.md (R9), each posting to `http://host.docker.internal:9100/callback`
- [X] T008 [P] Create `deploy/docker-compose.volumes.yml` (named volume `clickhouse-data` at `/var/lib/clickhouse` for `clickhouse-server`) and `deploy/docker-compose.neo4j-volumes.yml` (named volumes `neo4j-data`, `neo4j-logs`, `neo4j-config`, `neo4j-plugins` for `neo4j` at `/data`, `/logs`, `/config`, `/plugins`), each declaring its volumes under top-level `volumes:` (R7). Two files because an override only merges into its own include entry.
- [X] T009 Create root `docker-compose.yml` (name `ioc-governance-security-detections-ce`): `include` entries for `[ioc-scaling-oxp/docker-compose.yml, deploy/docker-compose.neo4j-volumes.yml]`, `ioc-ce-security-detections/docker-compose.yml` and `[deploy/docker-compose.overlay.yml, deploy/docker-compose.volumes.yml]`; service `noa-trip-planner` via `extends` of `oxp-sample-apps/noa-trip-planner/docker-compose.yml` with `OTLP_HTTP_ENDPOINT: http://host.docker.internal:4318`; top-level `networks: app_network` (R1, R2). Depends on T006–T008.
- [X] T010 Make T004 and T005 pass. Fix wiring (variable names, `EVENT_EXPORTER_CONFIG_FILE` path form, `--env-file` interpolation) until `docker compose config -q` is clean. Record in `specs/003-full-stack-compose/research.md` how verify items 1 and 2 turned out.

**Checkpoint**: Merged config valid and wired.

---

## Phase 3: User Story 1 - Start and stop the whole stack (P1) 🎯 MVP

**Goal**: One command starts everything and waits for readiness; one command stops it.

**Independent Test**: quickstart scenarios 3, 4, 7 and 8, with the three `.env` files created by hand (copy the templates) until US3 lands.

### Tests first

- [X] T011 [US1] Add preflight tests to `scripts/bash/test-stack.sh` for `stack.sh up`: Compose below 2.24 names required and installed version (stub `docker` on `PATH`); an occupied port (bind with `nc -l` on a free test port passed via an override list) names the port and the publishing service and starts no container; a pull error containing `ghcr.io` names `ghcr.io` and `docker login ghcr.io`; a service stuck not-ready after the wait names that service. Confirm they fail.
- [X] T012 [US1] Add a test that `stack.sh down` exits 0 when nothing is running and that its docker invocation is `down --remove-orphans` without `--volumes`. Confirm it fails.

### Implementation

- [X] T013 [US1] Create `scripts/bash/stack.sh` with `set -euo pipefail`, repo-root detection, subcommand dispatch (`setup`, `up`, `down`, `clean`), a shared `compose()` wrapper that runs `docker compose --env-file .env` from the repo root, exports `EVENT_EXPORTER_CONFIG_FILE=<repo root>/deploy/event-exporter-rules.yaml` as an absolute path for every compose call (so an `.env` value cannot make it relative), and helper `die` that prints to stderr and exits non-zero. Run `shellcheck`.
- [X] T014 [US1] Implement `stack.sh up` preflight in this order: Compose version ≥ 2.24 (R10), host-port-free check over the published ports in data-model.md using `nc -z`/`lsof` with a port→service table, then `compose up -d --build --wait --wait-timeout 600` (R8). Submodule and credential checks are added in US3.
- [X] T015 [US1] On `up` failure, print `docker compose ps` filtered to services not running or not healthy, map a `ghcr.io` pull denial to the registry-login message, and exit non-zero. On success print the endpoint table from contracts/make-targets.md.
- [X] T016 [US1] Implement `stack.sh down` (`compose down --remove-orphans`)
- [X] T017 [US1] Add Makefile targets `stack-up` and `stack-down` with `##` help text matching contracts/make-targets.md, and add `stack-up stack-down` to `.PHONY`; confirm they appear in `make help`
- [X] T038 [US1] Dependency check for submodule drift (spec edge case): add a test beside T011 where the stubbed `docker compose config --services` omits one of `claris-api`, `event-exporter`, `otel-collector`, `clickhouse-server`, `noa-trip-planner`, `ioc-ce-security-detections`; `stack.sh up` must fail naming the missing service(s) and say a submodule update removed it, before any container starts. Confirm it fails, then implement it in `stack.sh up` right after the Compose version check (and before the port check). Do this before T018.
- [X] T018 [US1] Make T011, T012 and T038 pass. Then run quickstart scenarios 3, 4, 7, 8 against real Docker, and record verify items 3 and 4 (`/healthz`, collector→exporter delivery) in `specs/003-full-stack-compose/research.md`.
  - Run on a 2 GiB Docker VM: scenarios 7 and 8 passed; 3 and 4 passed only in part (ClickHouse and RabbitMQ were OOM-killed after the start returned). Details in the quickstart verification log and research R12.

**Checkpoint**: Start and stop work and are repeatable. This is the MVP.

---

## Phase 4: User Story 2 - Events reach the CE callback (P1)

**Goal**: Using the sample app increases the CE accepted-event count.

**Independent Test**: quickstart scenarios 5 and 6.

- [X] T019 [US2] Add `scripts/bash/verify-events.sh`: sums `callback_events_total` over all `type` labels from `http://localhost:9100/metrics`, sends `POST http://localhost:8000/ask` with JSON `{"question": "Plan a 2-day trip to Lisbon", "thread_id": "verify-events"}` (`AskRequest` in `oxp-sample-apps/noa-trip-planner/src/noa_trip_planner/api.py`; `debugging` defaults to true), polls up to 60 s, prints before/after and exits non-zero if the counter did not rise (SC-003). Shellcheck clean.
- [X] T020 [US2] Run `verify-events.sh` against a running stack. If it fails, trace the failing hop (sample app → collector → exporter logs → CE logs) and fix the wiring in the root `docker-compose.yml`, `.env.example` or `deploy/event-exporter-rules.yaml`. Confirm `callback_events_total` is the exposed metric name (prometheus-client appends `_total` to the `callback_events` counter in `ioc-ce-security-detections/src/ioc_ce_security_detections/metrics.py`) and update the quickstart if it differs.
- [X] T021 [US2] Run quickstart scenario 6 (stop only the CE): other services stay up and the exporter log shows failed callbacks. Document the log line to look for in the README section (T033).

**Checkpoint**: End-to-end delivery proven.

---

## Phase 5: User Story 3 - First-time setup is guided (P2)

**Goal**: `make stack-setup` creates missing settings files safely and `stack-up` refuses to start without submodules or credentials.

**Independent Test**: quickstart scenarios 10 and 11.

### Tests first

- [X] T022 [US3] Add setup tests to `scripts/bash/test-stack.sh` in the fixture: first run creates `.env`, `ioc-scaling-oxp/.env`, `oxp-sample-apps/noa-trip-planner/.env` with mode 0600 and prints the blank keys; second run changes no file (checksums equal) and reports each as kept; an existing file with custom content is never overwritten; no template key with a secret-looking value is written. Confirm they fail.
- [X] T023 [US3] Add tests: a missing submodule (`ioc-scaling-oxp/docker-compose.yml` absent in the fixture) makes both `setup` and `up` fail naming the path and `git submodule update --init --recursive`; blank or placeholder credentials make `up` fail naming file and key, before any docker call (docker stub records calls and must record none). Confirm they fail.

### Implementation

- [X] T024 [US3] Implement the submodule check (FR-012) in `stack.sh`: required files are `ioc-scaling-oxp/docker-compose.yml`, `oxp-sample-apps/noa-trip-planner/docker-compose.yml`; call it at the start of `setup` and `up`
- [X] T025 [US3] Implement `stack.sh setup`: copy `.env.example`, `ioc-scaling-oxp/.env.template` and `oxp-sample-apps/noa-trip-planner/.env.example` to their `.env` targets only if absent, `chmod 600`, print created/kept per file and the required blank keys from data-model.md
- [X] T026 [US3] Implement the credential check in `stack.sh up`, run after the submodule check and before the port check: required keys per data-model.md, with empty values and template placeholders (`your-api-key-here`, `https://your-ai-gateway-url.com/v1`) treated as unset; print every missing file:key, then exit non-zero
- [X] T027 [US3] Add Makefile target `stack-setup` with `##` text and `.PHONY` entry
- [X] T039 [US3] Bad-credentials check (spec edge case): in `ioc-scaling-oxp/.env` and the sample app `.env` set an invalid gateway key, run `make stack-up`, confirm the platform, collector and CE reach ready and only `POST localhost:8000/ask` fails; record the observed error text and the file to fix in the README section (T032). Do this before T028.
- [X] T028 [US3] Make T022 and T023 pass; run quickstart scenarios 10 and 11 (including the port-9100 case) against real Docker and confirm `git status` is clean in every submodule

**Checkpoint**: A fresh clone reaches a running stack in five documented steps.

---

## Phase 6: User Story 4 - Reset to a clean state (P3)

**Goal**: Normal stop keeps data; clean removes it.

**Independent Test**: quickstart scenario 9.

- [X] T029 [US4] Add a test that `stack.sh clean` invokes `down --remove-orphans --volumes` and that no path outside Docker (no `rm`) appears in the function; confirm it fails
- [X] T030 [US4] Implement `stack.sh clean` and the Makefile target `stack-clean` with `##` text and `.PHONY` entry
- [X] T031 [US4] Run quickstart scenario 9 against real Docker: telemetry survives `stack-down` + `stack-up`, is gone after `stack-clean`, and `$HOME/neo4j` is not created or modified. Record verify item 2 (Neo4j override replaces binds) in `specs/003-full-stack-compose/research.md`.

**Checkpoint**: All four stories work.

---

## Phase 7: Polish and cross-cutting

- [X] T032 [P] Add a "Full-stack environment" section to `README.md` (FR-014): prerequisites (Docker Desktop on macOS, Compose 2.24+, `docker login ghcr.io`), the five steps, stop and clean, endpoint table, how to verify events reach the CE (via `verify-events.sh` and by hand), the CE-down log line from T021, and the Linux-unsupported note
- [X] T033 [P] Add the stack diagram and the host-published-port wiring table (research R4) to `docs/plans/ARCHITECTURE.md`
- [X] T034 [P] Add a short entry for the new quality gates (shellcheck, `test-stack.sh`, `docker compose config`) to `docs/plans/TESTING.md`
- [X] T035 Add a `test-stack` Makefile target running `scripts/bash/test-stack.sh` and add it to `.PHONY`; run `shellcheck scripts/bash/stack.sh scripts/bash/test-stack.sh scripts/bash/verify-events.sh` with zero warnings
- [ ] T036 Run quickstart scenarios 12 and 13: the repository's secret scanning (Legit: the root `.legitignore` exists and `.github/workflows/` has no scanner step, so confirm the PR's Legit check passes; add paths to `.legitignore` only if it flags a template placeholder) plus `gitleaks detect` locally if installed, `git check-ignore` on the three `.env` paths, and a clean `git submodule status` plus empty `git -C <submodule> status --porcelain` in each (SC-007, FR-013)
  - Partly done: `git check-ignore`, clean submodule status and `gitleaks` ran (see quickstart verification log). `gitleaks` found 2 `generic-api-key` hits in an unrelated submodule file; the PR's Legit check cannot run locally.
- [ ] T037 Run the full quickstart end to end from a fresh clone with `--recurse-submodules`, tick every scenario, and note the elapsed time against SC-001
  - Not done: needs a fresh clone with submodules and a Docker VM of about 8 GiB (see research R12).

---

## Dependencies and execution order

- Phase 1 → Phase 2 → stories. T009 needs T006–T008; T010 needs T004, T005, T009.
- US1 needs Phase 2 only. US2 needs US1 (a running stack). US3 needs US1 (it extends `stack.sh`). US4 needs US1.
- US1's live run uses hand-copied `.env` files; US3 replaces that with `stack-setup`.
- All `stack.sh` and `test-stack.sh` tasks are sequential because they edit the same files.
- T038 runs before T018, and T039 before T028 (each is listed one line above its gate task). IDs T038 and T039 were added after the first numbering, so they appear out of sequence.
- Polish needs all stories.

```text
T001 ─┬─ T004 → T005 ─┐
T002 ─┤               ├→ T010 → US1 → US2
T003 ─┘  T006,T007,T008 → T009 ─┘      ├→ US3
                                       └→ US4 → Polish
```

## Parallel opportunities

- Phase 1: T002 and T003 alongside T001.
- Phase 2: T006, T007, T008 are three different files and run together.
- Polish: T032, T033, T034 are documentation in three files.
- After US1, US3 and US4 touch different functions of `stack.sh`; run them one after the other if one agent works on it, or in separate worktrees and merge.

## Implementation strategy

1. **MVP**: Phases 1–3. A developer with hand-made `.env` files can start and stop the whole stack.
2. Add US2 to prove event delivery, the point of the environment.
3. Add US3 for guided setup and fail-fast messages (SC-004, SC-005).
4. Add US4, then polish and the fresh-clone run.

Commit per phase using Conventional Commits (`feat(stack): …`) with DCO sign-off.
