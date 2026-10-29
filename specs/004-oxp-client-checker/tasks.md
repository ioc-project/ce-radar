---

description: "Task list for OXP Checker Uses the Official OXP Client"
---

# Tasks: OXP Checker Uses the Official OXP Client

**Input**: Design documents from `/specs/004-oxp-client-checker/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/checker-behavior.md, quickstart.md

**Tests**: Required. The constitution mandates test-first, and FR-014 requires checker test coverage. Test tasks come before the code they cover and MUST fail first.

**Organization**: Grouped by user story. Paths are relative to the repository root. `SVC` = `ioc-ce-security-detections`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on unfinished tasks)
- **[Story]**: US1 = checker uses the client, US2 = install from the registry everywhere, US3 = tests without a live OXP

## Phase 1: Setup

**Purpose**: Confirm the library and registry access before changing anything

- [x] T001 Export `UV_INDEX_OUTSHIFT_PYPI_USERNAME` and `UV_INDEX_OUTSHIFT_PYPI_PASSWORD`, then list the published `oxp-client` versions from `https://artifactory.devhub-cloud.cisco.com/artifactory/api/pypi/outshift-pypi/simple/oxp-client/` and record the latest stable version in `specs/004-oxp-client-checker/research.md` (R4)
- [x] T002 Install that wheel into a scratch venv in the scratchpad directory and confirm the R1/R2 assumptions: module `oxp_client.api.health.health_check_healthz_get` has `asyncio_detailed`; `oxp_client.Client` accepts `base_url`, `timeout`, `verify_ssl`, `follow_redirects`, `httpx_args`, `raise_on_unexpected_status`; how to close the async httpx client; and whether the generated client retries or sets its own timeouts beyond `Client(timeout=...)`. Record any difference in `specs/004-oxp-client-checker/research.md` (R1, R2)

---

## Phase 2: Foundational (blocks all user stories)

**Purpose**: The dependency must resolve before any code can import it

- [x] T003 In `SVC/pyproject.toml` add `oxp-client==<version from T001>` to `dependencies`, an explicit `[[tool.uv.index]]` named `outshift-pypi` with the URL from `contracts/checker-behavior.md`, and `[tool.uv.sources] oxp-client = { index = "outshift-pypi" }`; update the project description if it says "health endpoint" only
- [x] T004 Run `uv lock` in `SVC/` to regenerate `SVC/uv.lock`; check that `oxp-client` resolves from the private index, all other packages from PyPI, and no credential appears in the lock file
- [x] T005 Run `uv sync` in `SVC/` and confirm the existing test suite still passes (`uv run pytest`) before any code change

**Checkpoint**: `import oxp_client` works in the service venv; baseline tests green.

---

## Phase 3: User Story 1 - Health checks go through the OXP client library (Priority: P1) MVP

**Goal**: `OxpChecker` calls `GET /healthz` through `oxp-client` with identical outcomes, settings and shutdown behaviour.

**Independent Test**: Run the service against a reachable and an unreachable OXP API (or the mock transport); `/health` and `/metrics` report as before and the call is made through the client (SC-001).

### Tests for User Story 1 (write first, expect failure)

- [x] T006 [P] [US1] Update `SVC/tests/unit/test_checker.py` so `make_checker` builds the checker as before but asserts the client path: 200 is success, non-200 gives `HTTP <code>`, a 3xx redirect is not followed (`HTTP 302`), and the request URL is `<base>/healthz` for the four base-URL forms; add an assertion that `checker.client` is an `oxp_client.Client`
- [x] T007 [P] [US1] Update `SVC/tests/unit/test_checker_loop.py` for the new `checker.client` type: replace `checker.client.is_closed` with the closed check for the underlying httpx client (per T002), keep loop, cancellation and no-overlap assertions
- [x] T008 [P] [US1] Update `SVC/tests/integration/test_lifespan.py` for the same `is_closed` change; keep `transport=httpx.MockTransport(...)` usage

### Implementation for User Story 1

- [x] T009 [US1] In `SVC/src/ioc_ce_security_detections/checker.py` replace the `httpx.AsyncClient` with `oxp_client.Client(base_url=settings.oxp_api_base_url, timeout=httpx.Timeout(timeout), verify_ssl=settings.oxp_verify_tls, follow_redirects=False, raise_on_unexpected_status=False, httpx_args={"transport": transport})`, drop the manual `/healthz` URL, and keep `self.verify_tls`
- [x] T010 [US1] In `SVC/src/ioc_ce_security_detections/checker.py` make `run_once` call `health_check_healthz_get.asyncio_detailed(client=self.client)` inside the existing `asyncio.timeout(...)`; map `status_code` 200 to success, others to `HTTP <code>`; keep the `TimeoutError`/`httpx.TimeoutException`, `httpx.HTTPError` and generic `Exception` branches and reason strings from `contracts/checker-behavior.md`
- [x] T011 [US1] In `SVC/src/ioc_ce_security_detections/checker.py` update `aclose` to close the client's underlying async httpx client (per T002) and update the module docstring; keep `main.py` unchanged unless the `transport` parameter type needs adjusting (`SVC/src/ioc_ce_security_detections/main.py`)
- [x] T012 [US1] Run `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy` and `uv run pytest` in `SVC/`; fix typing of the generated client (if `oxp_client` ships no `py.typed`, add `[[tool.mypy.overrides]] module = "oxp_client.*" ignore_missing_imports = true` in `SVC/pyproject.toml`; no blanket `# type: ignore` comments)

**Checkpoint**: US1 works and is testable on its own with the service installed locally.

---

## Phase 4: User Story 2 - The library installs from the private registry in every build (Priority: P1)

**Goal**: Local install, CI, container image and full-stack start all resolve `oxp-client` from the registry without leaking credentials, and fail clearly when credentials are missing.

**Independent Test**: Clean checkout with credentials: install, test, `docker compose build`, smoke script all pass. Without credentials: failure names the registry and variables. `docker history` and the image filesystem contain no credentials (SC-005, SC-006).

### Tests for User Story 2 (write first, expect failure)

- [x] T013 [P] [US2] Add a test case to `scripts/bash/test-stack.sh` with two cases: (a) both variables unset in the shell and blank in `.env`: `stack.sh up` exits non-zero before building; (b) values only in `.env`: the preflight passes and `docker compose config` shows the build secrets resolved, not empty. In (a) the message contains `outshift-pypi`, `ARTIFACTORY_USERNAME` and `ARTIFACTORY_PASSWORD`; mirror the style of `test_24_up_registry_denied`

### Implementation for User Story 2

- [x] T014 [US2] In `SVC/Dockerfile` add `--mount=type=secret,id=ARTIFACTORY_USERNAME,env=UV_INDEX_OUTSHIFT_PYPI_USERNAME` and `--mount=type=secret,id=ARTIFACTORY_PASSWORD,env=UV_INDEX_OUTSHIFT_PYPI_PASSWORD` to both `uv sync` steps in the builder stage only; update the build-command comment at the top to show `--secret` usage
- [x] T015 [P] [US2] In `SVC/docker-compose.yml` add `build.secrets` for `ARTIFACTORY_USERNAME` and `ARTIFACTORY_PASSWORD` with a top-level `secrets:` block sourced from the environment; do not add them to `environment:`
- [x] T016 [P] [US2] Add blank `ARTIFACTORY_USERNAME=` and `ARTIFACTORY_PASSWORD=` placeholders with a comment to `SVC/.env.example` and to the root `.env.example`; keep `.env` git-ignored
- [x] T017 [US2] In `scripts/bash/stack.sh` add a preflight (next to the existing required-settings check) that first exports `ARTIFACTORY_USERNAME` and `ARTIFACTORY_PASSWORD` from `.env` when they are not already set in the shell (compose `secrets: environment:` reads the shell, not `--env-file`), then stops before any build if either is still empty, with a message naming the registry `artifactory.devhub-cloud.cisco.com` (repo `outshift-pypi`) and both variables; also accept `UV_INDEX_OUTSHIFT_PYPI_USERNAME`/`_PASSWORD` as a fallback and map them to the `ARTIFACTORY_*` names, so a developer set up for local installs needs no second pair; print them in the `stack.sh setup` output (not added to the `SETTINGS_FILES` required keys, so shell-only credentials still work); make T013 pass; run `shellcheck scripts/bash/stack.sh scripts/bash/test-stack.sh`
- [x] T018 [P] [US2] Update `SVC/scripts/smoke-container.sh` to fail early with the same message when the credentials are missing and to pass them to `docker compose up --build`
- [x] T019 [P] [US2] In `.github/workflows/ioc-ce-security-detections.yml` set `UV_INDEX_OUTSHIFT_PYPI_USERNAME` and `UV_INDEX_OUTSHIFT_PYPI_PASSWORD` from repository secrets on the `test` job's steps and on the `pip-audit` step; confirm secret names with the repo owners and note any that must be created. Then run the `pip-audit` pipeline against the new lock file; if it errors on or skips `oxp-client` (not on public PyPI), filter that package out of the exported requirements and comment in the workflow that it is audited by the OXP repo's own CI
- [x] T020 [P] [US2] Document registry access in `SVC/README.md` (where `oxp-client` comes from; a table showing `UV_INDEX_OUTSHIFT_PYPI_*` for local `uv` use and `ARTIFACTORY_*` for image builds, and that `stack.sh` maps one to the other; never commit credentials) and update the checker description in `docs/plans/ARCHITECTURE.md`
- [x] T021 [US2] Verify with real credentials: build the image, run `SVC/scripts/smoke-container.sh`, then `docker history --no-trunc` and a filesystem grep of the image for the credential value; paste the `docker history` and grep output into the PR description
- [x] T022 [US2] Verify without credentials: unset the variables and run `make stack-up` and a direct `docker compose build`; confirm the first stops with the named message and the second fails without leaving a tagged image

**Checkpoint**: US1 and US2 both work; the full stack builds and starts with the library included.

---

## Phase 5: User Story 3 - Tests still cover the checker without a live OXP (Priority: P2)

**Goal**: All six scenarios in FR-014 are covered offline with a simulated OXP API, and the existing state, metrics, health and outage tests pass unchanged.

**Independent Test**: `uv run pytest` passes with only the registry install needing network (SC-002).

- [x] T023 [P] [US3] In `SVC/tests/unit/test_checker.py` add cases for: connection failure (`httpx.ConnectError` from the handler gives `connection error: ConnectError`), timeout (slow handler gives `timeout after <T>s`), and an unexpected exception from the client call (monkeypatch `health_check_healthz_get.asyncio_detailed` to raise `RuntimeError` gives `unexpected error: RuntimeError`); add a case where the handler sleeps longer than `check_timeout_seconds` and assert `run_once` returns within the timeout plus a small margin (one total deadline, no retry stacking)
- [x] T024 [P] [US3] In `SVC/tests/unit/test_checker.py` add a case where the library raises `oxp_client.errors.UnexpectedStatus`, asserting the recorded reason is `unexpected error: UnexpectedStatus` and contains no URL or body text; add a case that the TLS setting is honoured (`verify_tls` false is passed to the client)
- [x] T025 [P] [US3] In `SVC/tests/unit/test_checker_loop.py` add a case that `stop()` cancels an in-flight slow check and closes the client, and that a failing check does not stop the loop (FR-007, FR-010)
- [x] T026 [US3] Confirm `SVC/tests/unit/test_config.py`, `SVC/tests/unit/test_config_validation.py`, `SVC/tests/unit/test_config_callback.py` (settings keep their names and defaults, FR-008), `SVC/tests/unit/test_metrics.py`, `SVC/tests/contract/test_metrics_contract.py`, `SVC/tests/contract/test_health_contract.py`, `SVC/tests/integration/test_outage_bounded.py` and `SVC/tests/integration/test_callback_lifecycle.py` pass with at most a mechanical edit for the new `checker.client` type and no changes to expected outputs; run `uv run pytest --cov=ioc_ce_security_detections --cov-fail-under=80`

**Checkpoint**: Full suite green offline.

---

## Phase 6: Polish and Cross-Cutting Concerns

- [x] T027 [P] Run `grep -rn "httpx" SVC/src` and confirm only the timeout/transport types remain and no other code path calls the OXP API (SC-001)
- [x] T028 [P] Run a secret scan (`gitleaks detect`) and `grep -rn "ARTIFACTORY" .` to confirm no credential values are committed (SC-005)
- [x] T029 Run `SVC/tests/integration/test_callback_burst.py` for sustained `/callback` throughput, and add a test in `SVC/tests/unit/test_routes_health.py` that `/health` and `/metrics` answer in under 1 s (`time.monotonic()` around a `TestClient` call) (SC-003)
- [x] T030 Walk through `specs/004-oxp-client-checker/quickstart.md` end to end on a clean checkout; fix any step that does not work as written
- [~] T031 Skipped: `docs/plans/CHANGELOG.md` is the repo template's own changelog (versions the `cisco-eti/repo-template`), not this service's. The change is recorded in the README and ARCHITECTURE.md instead.

---

## Dependencies and Execution Order

- Phase 1 (T001-T002) -> Phase 2 (T003-T005) -> everything else
- US1 (T006-T012) needs Phase 2; tests T006-T008 before T009-T011
- US2 (T013-T022) needs Phase 2; independent of US1 code except T021 which builds the final image (run after US1)
- US3 (T023-T026) needs US1 code (T009-T011)
- Polish needs all stories

### Parallel opportunities

- T006, T007, T008 (different test files)
- T015, T016, T018, T019, T020 (different files) once T014 is drafted
- T023, T024, T025 (T023/T024 touch the same file, so write them in one editing pass)
- US1 and US2 can proceed in parallel after Phase 2

## Implementation Strategy

- **MVP**: Phases 1-3 (library installed locally, checker converted, tests green). Stop and validate.
- **Next**: Phase 4 so the image and full stack build; Phase 5 for the added coverage; Phase 6 to finish.
- Commit per task group using Conventional Commits (`build:` for T003-T005, `feat:` or `refactor:` for T009-T011, `build:`/`ci:` for US2, `test:` for US3, `docs:` for T020, T031), each with a DCO sign-off (`git commit -s`) as `docs/plans/CONSTITUTION.md` requires.
