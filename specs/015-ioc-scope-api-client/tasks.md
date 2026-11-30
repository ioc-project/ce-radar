---

description: "Task list for feature 015: ioc-scope-api package, scope submodule, OXP to SCOPE rename"
---

# Tasks: Switch RADAR to the public ioc-scope-api package and the scope submodule, and rename OXP to SCOPE

**Input**: Design documents from `/specs/015-ioc-scope-api-client/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/scope-api-module.md, quickstart.md, db-migration.md

**Tests**: Requested by the constitution (test-first gates) and the spec (FR-005, FR-008, FR-020). The contract tests for `scope_api.py`, the renamed contract tests, the no-credentials stack test and the extended naming check are written (and seen failing) before the change they guard. Existing assertions are re-pointed or renamed, never loosened.

**Organization**: Grouped by user story. All paths are relative to the repository root. `OLD-SUB` = `ioc-scaling-oxp/` (present until T038 removes it). `NEW-SUB` = `scope/` (added in T036).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 (SCOPE API through the public package, including the OXP to SCOPE rename: FR-001 to FR-005, FR-018 to FR-021), US2 (no private registry: FR-006 to FR-009, FR-017), US3 (scope submodule replaces ioc-scaling-oxp: FR-010 to FR-014)

## Path Conventions

Single `ioc-radar/` web-service project (`src/ioc_radar/`, `tests/`, `scripts/`), stack scripts in `scripts/bash/`, deploy definitions in `deploy/`, migration notes in `docs/migrations/`.

---

## Phase 1: Setup

**Purpose**: Record what "unchanged" means and the "before" numbers, before anything moves.

- [X] T001 Run `make ci` on the branch as it is (registry credentials still available) and confirm it is green; note the test count and coverage in `docs/migrations/015-ioc-scope-api-and-scope-submodule.md` (new file, skeleton with headings: "Baseline", "Measurements", "Renamed names", "Submodule inventory", "Pinned scope commit", "Operator actions", "Left behind").
- [X] T002 [P] Record the "before" measurements from `specs/015-ioc-scope-api-client/quickstart.md` (image size, cold build time, start-up to healthy, idle resident memory, `/health` `/metrics` `/callback` p99, sustained events/s) in the "Measurements" table of `docs/migrations/015-ioc-scope-api-and-scope-submodule.md`.
- [X] T003 [P] Save the old-client facts needed later in the migration note: the exact paths, query keys and body shapes used by `oxp_client` for `session_events`, `create_store_item` and `list_store_items` (read from the installed `ioc-radar/.venv/lib/python3.13/site-packages/oxp_client/api/v1/`), into `docs/migrations/015-ioc-scope-api-and-scope-submodule.md` under "Baseline".
- [X] T004 [P] Record the exporter parity facts from research R6 (schema byte-identical; Dockerfile, config, `.env.template` differ by license header only; `go.mod` by header and module name) and re-run the comparison of `cmd/` and `internal/` between `OLD-SUB/event-exporter` and the upstream `integrations/cognition-fabric/event-exporter` at the commit to be pinned; write any further difference into "Submodule inventory" in `docs/migrations/015-ioc-scope-api-and-scope-submodule.md` (decides whether FR-013 needs more than a note).

**Checkpoint**: baseline green and recorded.

---

## Phase 2: Foundational (blocking prerequisites)

**Purpose**: The guards and the new module's contract tests, written first.

- [X] T005 Extend `scripts/bash/test-check-no-old-name.sh` with fixture cases for the new rules: a tracked file containing `oxp` in lower, upper and mixed case is reported (as are `oxp-client`, `outshift-pypi`, `ARTIFACTORY_`, `UV_INDEX_OUTSHIFT_PYPI` and `ioc-scaling-oxp`); the commented allowlist entry (`oxp-api` host in `deploy/docker-compose.cf-overrides.yml`) is not; `specs/`, `docs/migrations/` and the submodules stay excluded. Run it and see the new cases fail.
- [X] T006 Add the rule mechanism to `scripts/bash/check-no-old-name.sh`: a case-insensitive pattern list (initially empty) and an `allow` list of `path:pattern` pairs with a comment per entry; add the exclusion `:!scope` next to the existing submodule exclusions; keep existing behavior; the self-test cases for the mechanism pass.
- [X] T007 [P] Write `ioc-radar/tests/unit/test_scope_api.py` against `specs/015-ioc-scope-api-client/contracts/scope-api-module.md`: method, path (`/api/v1/realtime/sessions/{id}/events`, `/api/v1/cognition-store/store`), query keys (`start_event_id` omitted when `None`, `limit`, `ce_id`, `namespace`, `key`, `metadata.session_id`), JSON body without `None` fields, parsing into `scope.models.*`, unknown extra field tolerated, 3xx not followed and raised, `ScopeStatusError` text has no body, URL or credential, timeout and connection errors propagate as `httpx` exceptions. Use `httpx.MockTransport`. Run it and see it fail (module missing).
- [X] T008 [P] Write `ioc-radar/tests/unit/test_store_item_body_compat.py`: the JSON body of `scope.models.cognition_store.StoreItemRequest` built by `build_item` equals the recorded body shape from T003 (no field added; `type` and unset metadata omitted); a recorded SCOPE event page and store item (fixtures under `ioc-radar/tests/fixtures/`) load through `RealtimeEventPage` and `StoreItem`. Run and see it fail.

**Checkpoint**: guards and contract tests exist and fail for the right reason.

---

## Phase 3: User Story 1 - SCOPE API through the public package, OXP renamed to SCOPE (Priority: P1)

**Goal**: `ioc-scope-api==1.2.0` is the only source of SCOPE API types, RADAR calls the API through `scope_api.py`, `oxp-client` is gone, and every RADAR-owned "OXP" name says "SCOPE". Behavior is unchanged.

**Independent Test**: With the SCOPE API mocked, the unit, integration, contract and golden tests pass with assertions unchanged except renamed names. `git grep -i -E "oxp_client|oxp-client"` outside historical records is empty.

### Tests first (renamed contract tests)

- [X] T009 [P] [US1] Rename the expected names in `ioc-radar/tests/contract/test_metrics_contract.py` (`oxp_up`, `oxp_last_success_timestamp_seconds`, `oxp_checks`, `oxp_check_duration_seconds` to `scope_*`; values and labels unchanged) and `ioc-radar/tests/contract/test_health_contract.py` (field `oxp` to `scope`). Run and see them fail.
- [X] T010 [P] [US1] In `ioc-radar/tests/contract/test_settings_detector.py` (and the settings tests that name the variable) expect `IOCCE_SCOPE_API_BASE_URL` and `IOCCE_SCOPE_VERIFY_TLS`, and add the FR-019 case: with only `IOCCE_OXP_API_BASE_URL` set, startup fails fast with the required-setting error naming `IOCCE_SCOPE_API_BASE_URL`, and the old value is never used. Run and see it fail.
- [X] T011 [US1] Add one case-insensitive rule `oxp` to `scripts/bash/check-no-old-name.sh` (it also matches `oxp-client`, `oxp_client` and `ioc-scaling-oxp`), with the exclusions `specs`, `docs/migrations`, the submodules and an `allow` list of `path:pattern` entries; the first entry is the platform's `oxp-api` host in `deploy/docker-compose.cf-overrides.yml`, with a comment saying `cognition-fabric` owns the name. It reports the current tree (expected red until T024).

### Implementation

- [X] T012 [US1] In `ioc-radar/pyproject.toml` replace `oxp-client==0.2.0` with `ioc-scope-api==1.2.0` (no extras); also delete `[tool.uv.sources] oxp-client = …` so `uv lock` does not meet a source for a package that is no longer a dependency; the `[[tool.uv.index]] outshift-pypi` block is removed in T028. Run `uv lock` in `ioc-radar/` and check that `ruff<=0.15.22` resolves against the dev group; commit the new `ioc-radar/uv.lock`. Record the new transitive set in the migration note.
- [X] T013 [US1] Create `ioc-radar/src/ioc_radar/scope_api.py` (Copyright and SPDX header): `ScopeApi` (httpx.AsyncClient wrapper, no redirects, injectable transport, `aclose`), `get_session_events`, `create_store_item`, `list_store_items`, `ScopeStatusError(status_code)`, types from `scope.models.realtime_events` and `scope.models.cognition_store`, per `contracts/scope-api-module.md`. Make T007 and T008 pass.
- [X] T014 [US1] Re-point `ioc-radar/src/ioc_radar/checker.py` from `oxp_client` (`Client`, `session_events`, `RealtimeEventPage`, `UNSET`, `UnexpectedStatus`) to `scope_api.py`: same start event id, limit and paging while `has_more`, same total deadline, same reasons (`HTTP <code>`, `timeout after Ns`, `connection error: <Class>`, `unexpected error: <Class>`), `None` instead of `UNSET`.
- [X] T015 [US1] Re-point `ioc-radar/src/ioc_radar/store.py` (`create_store_item`, `list_store_items`, `StoreItem`, `StoreItemRequest`, `StoreMetadata`) to `scope_api.py`; `build_item` passes `trace_id or None`; `_newest` unchanged; update the module docstring.
- [X] T016 [US1] Re-point `ioc-radar/src/ioc_radar/detection/service.py` (and `ioc-radar/src/ioc_radar/main.py` where it builds the client) to `ScopeApi`; confirm `ioc-radar/src/ioc_radar/config.py` rejects an events page size above the 1000 limit of the query model (data-model note).
- [X] T017 [P] [US1] Re-point the tests that import `oxp_client` to `scope_api.py` and `scope.models` without changing assertions: `ioc-radar/tests/unit/test_checker.py` (including `test_collection_goes_through_oxp_client`, renamed to `..._scope_api`, and the `UnexpectedStatus` case using `ScopeStatusError`), `ioc-radar/tests/unit/test_detection_service.py`, `ioc-radar/tests/unit/test_output_history.py`, `ioc-radar/tests/unit/test_store_items.py`, `ioc-radar/tests/integration/golden_scenarios.py`, `ioc-radar/tests/integration/test_real_detector.py`, `ioc-radar/tests/integration/test_state_compat.py`.
- [X] T018 [US1] Run `cd ioc-radar && uv run pytest tests/integration/test_golden_equivalence.py tests/unit tests/contract -q`: the golden replay is byte-equal and T007, T008 are green (the renamed contract tests T009 and T010 still fail until the rename).

### Rename OXP to SCOPE (FR-018 to FR-021), one mechanical commit

- [X] T019 [US1] Rename in `ioc-radar/src/ioc_radar/config.py`: `oxp_api_base_url` to `scope_api_base_url` and `oxp_verify_tls` to `scope_verify_tls` (env `IOCCE_SCOPE_API_BASE_URL`, `IOCCE_SCOPE_VERIFY_TLS`), validator, comments; the old variables are not read and the required-setting error names the new variable (T010 green).
- [X] T020 [P] [US1] Rename in `ioc-radar/src/ioc_radar/metrics.py` (`scope_up`, `scope_last_success_timestamp_seconds`, `scope_checks`, `scope_check_duration_seconds`, help text), `ioc-radar/src/ioc_radar/state.py` (`ScopeStatus`, `scope_status`), `ioc-radar/src/ioc_radar/routes.py` (`ScopeHealth`, response field `scope`) (T009 green).
- [X] T021 [P] [US1] Rename in `ioc-radar/src/ioc_radar/checker.py` (`ScopeChecker`, task name `scope-checker`), `ioc-radar/src/ioc_radar/main.py` (imports, the start-up log line `scope_api=%s`, `settings.scope_*`), `ioc-radar/src/ioc_radar/sessions.py`, `ioc-radar/src/ioc_radar/detection/mapping.py`, `ioc-radar/src/ioc_radar/store.py` comments and docstrings.
- [X] T022 [US1] Rename the test support and every test mention: `ioc-radar/tests/fake_oxp.py` to `ioc-radar/tests/fake_scope.py` (`FakeOxp` to `FakeScope`), `ioc-radar/tests/conftest.py`, `ioc-radar/tests/detection_fakes.py`, and the remaining files listed by `git grep -l -i oxp -- ioc-radar/tests` (contract, integration and unit suites); hostnames like `oxp.test` become `scope.test`; expected values unchanged.
- [X] T023 [P] [US1] Rename in the stack and deploy files: `.env.example`, `ioc-radar/.env.example`, `docker-compose.yml`, `ioc-radar/docker-compose.yml` (`IOCCE_SCOPE_API_BASE_URL`, `IOCCE_SCOPE_VERIFY_TLS`, the error text), `deploy/docker-compose.cf-overrides.yml` (variable name only; the value `http://oxp-api:8000` stays, it names the platform's service), `scripts/bash/stack.sh` (`SCOPE_URL`, messages, comments), `scripts/bash/test-stack.sh` (`ce_scope=`, `SCOPE_URL` case), `Makefile` help text, `ioc-radar/scripts/smoke-container.sh`.
- [X] T024 [US1] Run `scripts/bash/check-no-old-name.sh` and the unit tests for the rules; every remaining hit outside the allowlist is renamed or, if owned by another project, added to the allowlist with a comment. All of `ioc-radar/tests` passes: `cd ioc-radar && uv run pytest -q` with the 80% floor.
- [X] T025 [P] [US1] Update documentation for US1: `ioc-radar/README.md` (SCOPE API wording, configuration table with the renamed variables, `ioc-scope-api` instead of `oxp-client`, metrics table, health example), `README.md`, and the "Renamed names" table (old, new, kind) and "Operator actions" (compose and env settings, dashboards and alerts on `oxp_*`, readers of the health `oxp` field) in `docs/migrations/015-ioc-scope-api-and-scope-submodule.md`. Also rename the OXP wording in `CLAUDE.md` (project-constraints lines for the checker, session tracking, registry, full-stack and CFN integration, and the tech-stack list: `IOCCE_OXP_*`, "OXP checker", "OXP API"), keeping the historical feature numbers.

**Checkpoint**: US1 complete. RADAR runs on `ioc-scope-api` models with the SCOPE name everywhere; `oxp-client` is not installed; golden replay is byte-equal.

---

## Phase 4: User Story 2 - No private registry (Priority: P1)

**Goal**: Building, testing and starting the stack need no Artifactory account, token, `~/.netrc` entry or registry login; every trace of the registry is removed.

**Independent Test**: With no `ARTIFACTORY_*`, `UV_INDEX_OUTSHIFT_PYPI_*` and no `~/.netrc`, the image builds without `--secret`, `make ci` and `make stack-up` succeed, and `check-no-old-name.sh` is clean.

### Tests first

- [X] T026 [US2] In `scripts/bash/test-stack.sh` remove the registry preflight cases (the ones asserting `outshift-pypi`, `ARTIFACTORY_USERNAME`, `ARTIFACTORY_PASSWORD` in the output, the `.env` pass, the uv-variable mapping, the `~/.netrc` cases and the stub log of `ARTIFACTORY_USERNAME`) and add: `up` with all registry variables empty and no `.netrc` passes the preflight and prints no registry text; `up` with old `ARTIFACTORY_*` set is unaffected; the other fail-fast cases (submodule, port, model credential, other registry login) still run. Run and see the new cases fail.
- [X] T027 [US2] Add the US2 rules to `scripts/bash/check-no-old-name.sh`: `artifactory.devhub-cloud.cisco.com` (the other registry names are already matched by the T011 rule and the T005 cases); make `scripts/bash/test-check-no-old-name.sh` cover them. Expected red until T033.

### Implementation

- [X] T028 [US2] `ioc-radar/pyproject.toml`: remove `[[tool.uv.index]] outshift-pypi` (the sources mapping went in T012); regenerate `ioc-radar/uv.lock` and check it names only the public index (`grep -c artifactory ioc-radar/uv.lock` is 0); update the project description (no `oxp-client`).
- [X] T029 [US2] `ioc-radar/Dockerfile`: remove both `--mount=type=secret` pairs and the header lines about secrets; header now says build from the repository root with `docker build -f ioc-radar/Dockerfile .`; keep the `uv==0.5.26` builder and cache mounts.
- [X] T030 [P] [US2] `ioc-radar/docker-compose.yml` and root `docker-compose.yml` (if it has them): remove `build.secrets` entries and the top-level `secrets` block (`ARTIFACTORY_USERNAME`, `ARTIFACTORY_PASSWORD`).
- [X] T031 [US2] `scripts/bash/stack.sh`: remove the `~/.netrc` reader, the credential preflight and export, and the registry lines in the usage text (lines around 135 to 170 and 295 to 297); the remaining preflight checks are unchanged. `scripts/bash/test-stack.sh` fixtures follow (T026 green).
- [X] T032 [P] [US2] `ioc-radar/scripts/smoke-container.sh`: remove the credential lookup, `~/.netrc` fallback and failure message (lines ~50 to 67) and the secret flags of its `docker build`; `.github/workflows/ci.yml`: remove `UV_INDEX_OUTSHIFT_PYPI_*` env and the `oxp-client is private` comment of the `pip-audit` step (the step now audits the whole tree; handle any finding, do not silence it, FR-017); `.env.example` and `ioc-radar/.env.example`: remove `ARTIFACTORY_*` and the explanation.
- [X] T033 [US2] Docs: `ioc-radar/README.md` (delete the private-registry section and its table; build command without secrets), `README.md`, `CLAUDE.md` ("Registry access" line, Python/dependency lines, tech-stack lines), and "Left behind" in the migration note. Then `scripts/bash/check-no-old-name.sh` is clean for the US2 rules.
- [X] T034 [US2] Verify on a clean environment (no registry variables, `~/.netrc` moved aside): `cd ioc-radar && uv sync --frozen`; `docker build -f ioc-radar/Dockerfile .` (no `--secret`); `scripts/bash/test-stack.sh`; `ioc-radar/scripts/smoke-container.sh`.

**Checkpoint**: US2 complete. No registry text or credential path anywhere outside `specs/` and `docs/migrations/`.

---

## Phase 5: User Story 3 - scope submodule replaces ioc-scaling-oxp (Priority: P1)

**Goal**: `scope/` (from `ioc-project/scope`) supplies the event schema and the event exporter; `ioc-scaling-oxp` is gone with no reference left.

**Independent Test**: A fresh clone with submodules runs `make ci`, the container smoke test and `make stack-up`; `git grep -i ioc-scaling-oxp` outside `specs/` and `docs/migrations/` is empty; the exporter built from `scope/integrations/cognition-fabric/event-exporter` delivers events to RADAR.

### Tests first

- [X] T035 [US3] In `scripts/bash/test-stack.sh` change fixtures and assertions to the new submodule: `$FIXTURE/scope/integrations/cognition-fabric/event-exporter` with a `Dockerfile` stub (lines ~269 to 271), the submodule-missing message names `scope` and `git submodule update --init scope` (FR-014), and add a case for the missing `scope` submodule. Add the rule `ioc-scaling-oxp` (and the path prefix `ioc-scaling-oxp/`) to `scripts/bash/check-no-old-name.sh` and its self-test. Run and see them fail.

### Implementation

- [X] T036 [US3] Replace the submodule: `git submodule deinit -f ioc-scaling-oxp && git rm -f ioc-scaling-oxp` (remove `.git/modules/ioc-scaling-oxp`), then `git submodule add https://github.com/ioc-project/scope scope`; check out and record the pinned commit (re-read upstream `main`; research R6 saw `6f7bab7`), `shallow = true` in `.gitmodules` if the other submodules use it. Never edit tracked files inside it. Write "Pinned scope commit" and why in the migration note.
- [X] T037 [US3] Re-point the schema path to `scope/integrations/cognition-fabric/event-exporter/internal/otlp/realtime-client-event.schema.json` in: `ioc-radar/src/ioc_radar/config.py` (default), `ioc-radar/.env.example`, `ioc-radar/tests/conftest.py`, `ioc-radar/scripts/smoke-container.sh` (`SCHEMA=` and the "run `git submodule update --init scope`" message), `ioc-radar/Dockerfile` (comment, `COPY` source), `ioc-radar/Dockerfile.dockerignore` (the `!` entry). Check the schema is byte-identical to the old one (it must be; see T004).
- [X] T038 [US3] Re-point the exporter and stack references: `docker-compose.yml` (`build: scope/integrations/cognition-fabric/event-exporter`, comment), `scripts/bash/stack.sh` (submodule check lines ~38, messages; the Dockerfile path it tests), `deploy/event-exporter-rules.yaml` (comment and README link now `scope/integrations/cognition-fabric/event-exporter/README.md`), `scripts/bash/check-no-old-name.sh` (remove the `:!ioc-scaling-oxp` exclusion (`:!scope` was added in T006)), `Makefile` if it names the submodule.
- [X] T038a [US3] Read `.github/workflows/ci.yml` and `ioc-radar/tests/conftest.py` to see how CI gets the event schema today (ci.yml has no `submodules:` setting). Make `scope` available the same way (checkout `submodules` option, or a token if the repository needs one). Confirm every CI job that reads the schema passes. Record the result in "Submodule inventory" in `docs/migrations/015-ioc-scope-api-and-scope-submodule.md`.
- [X] T039 [P] [US3] Docs: `README.md` (submodule table row for `scope/`, "container build needs at least `scope` checked out"), `ioc-radar/README.md` (schema default, build note, schema ownership sentence), `CLAUDE.md` ("Full-stack environment" and "Absorbed projects" lines, project constraints), and "Submodule inventory" in the migration note: every reference moved (file, old path, new path, reason) and any exporter difference from T004.
- [X] T040 [US3] Run `git grep -n -i ioc-scaling-oxp -- . ':!specs' ':!docs/migrations'` (expect nothing), `scripts/bash/check-no-old-name.sh` (clean), `scripts/bash/test-stack.sh`, `docker compose config` for the root and `ioc-radar` Compose files, and `ioc-radar/scripts/smoke-container.sh` against the new schema path.

**Checkpoint**: US3 complete. Stack builds the exporter from `scope`; no reference to the old submodule.

---

## Phase 6: Polish and cross-cutting verification

- [ ] T041 Full-stack run (Docker Desktop, no registry credentials, fresh `.env` from the template): `make stack-up`, wait for `ioc-radar` and `event-exporter` healthy, run the stack smoke test, send traffic (`make stack-experiment` or the quickstart traffic), and confirm RADAR collects events from the SCOPE API and writes `ioc.ce.radar.*` items (`make stack-store-query SESSION_ID=<id>`). If the platform serves different paths than `scope_api.py` uses, record them in the migration note and fix `scope_api.py` and `test_scope_api.py` (research R7 step 4). *(Not done as written: the user's stack was already running, so it was not recreated; verified read-only against the live SCOPE API instead, see "Verification results" in the migration note. Still to do: `make stack-up` with the new build and a traced run.)*
- [ ] T042 Cross-version store check (db-migration): an item written by the pre-change build (checkout `main` image) is read back by this build and the reverse (same namespace and key); record the result in the migration note. *(Read direction verified live: items written by the previous build load through the new code. The write direction is covered by the recorded request-body test. Not exercised end to end.)*
- [X] T043 Run `make ci` (lint, types, tests with 80% floor, golden equivalence, license headers, no-old-name check and its self-test, license-header check on the new `scope_api.py`, `fake_scope.py`, test files and migration note) and fix findings.
- [X] T044 [P] Measurements after the change into the "Measurements" table (T002 columns): image size, cold build time, start-up to healthy, idle memory, p99 of `/health` `/metrics` `/callback` below 1 s, 100 events/s sustained (`ioc-radar/tests/integration/test_collection_under_load.py` plus the existing load check); state the cost of the larger dependency set plainly (SC-005, SC-008).
- [X] T045 [P] Final sweeps: `scripts/bash/check-no-old-name.sh` (it enforces SC-009 with the case-insensitive `oxp` rule) prints nothing; `git grep -n -i -E "artifactory|outshift-pypi"` outside history is empty (SC-003); `git status` shows no `.env` or credential files; update `specs/015-ioc-scope-api-client/quickstart.md` with the measured numbers.
- [ ] T046 Run the `specs/015-ioc-scope-api-client/quickstart.md` steps 1 to 7 end to end on a machine with no registry access and tick each result in the migration note; list "Left behind" (nothing removed from `cognition-fabric`, the `oxp-api` host name, historical specs). *(Steps 1-4, 6, 7 done and recorded; step 5 partial, see T041.)*

---

## Dependencies and Execution Order

- **Phase 1** first; T002 to T004 are independent of each other.
- **Phase 2** blocks the stories: T005 before T006; T007 and T008 are parallel to them.
- **US1** (Phase 3): T009 and T010 (tests) before T019 to T022; T012 before T013; T013 before T014 to T016; T017 after T014 to T016; the rename (T019 to T023) after T018 so the swap and the rename review as two commits; T024 after T023; T025 last.
- **US2** (Phase 4) after US1 because both edit `ioc-radar/pyproject.toml`, `stack.sh`, `test-stack.sh` and the Compose files; T026 and T027 before T028 to T033.
- **US3** (Phase 5) after US2 for the same files; T035 before T036; T036 before T037, T038 and T038a.
- **Polish** after all stories; T041 needs a working Docker Desktop and the platform images.
- Stories are independently testable at their checkpoints but share files, so they are sequenced rather than parallel; the `[P]` marks only tasks on different files within a phase.

## Parallel Opportunities

- Phase 1: T002, T003, T004.
- Phase 2: T007 and T008 with T005 and T006.
- US1: T009 and T010; T020, T021 and T023 after T019 (different files); T017 with T025 prose.
- US2: T030 and T032 with T029.
- US3: T039 with T037, T038 and T038a.
- Polish: T044 and T045.

## Implementation Strategy

1. **MVP**: Phases 1 and 2, then US1 through T018 (client swap with golden replay green). This alone proves the package works and is the riskiest part (research R1, R7).
2. **Increment 2**: the rename (T019 to T025) as a single mechanical commit.
3. **Increment 3**: US2 (registry removal), then US3 (submodule swap), each with its naming-check rule going green.
4. **Close**: Polish phase, full stack run, measurements and the migration note.
5. Commit per phase with Conventional Commits (`feat`, `refactor`, `build`, `ci`, `test`, `docs`) and the DCO sign-off required by the constitution.
