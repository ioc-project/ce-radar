---
description: "Task list for OXP Health Monitor Service"
---

# Tasks: OXP Health Monitor Service

> **Renamed 2026-10-23**: the project directory `oxp-health-monitor/` is now `ioc-ce-security-detections/`, the package is `ioc_ce_security_detections`, and the env prefix `OXPMON_` is now `IOCCE_`. Paths below use the new names; the tasks were completed under the old ones.

**Input**: Design documents from `/specs/001-oxp-health-monitor/`
**Prerequisites**: plan.md, spec.md (with 2026-10-14 clarifications), research.md, data-model.md, contracts/openapi.yaml, contracts/oxp-healthz.md, quickstart.md

**Tests**: Included. The constitution (Principle IV) and `docs/plans/TESTING.md` require test-first development: write each test, confirm it fails, then implement.

**Organization**: Grouped by user story. Project root is `ioc-ce-security-detections/`; source in `ioc-ce-security-detections/src/ioc_ce_security_detections/`, tests in `ioc-ce-security-detections/tests/`. The service does not import `oxp.client` or any OXP package (FR-006).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story the task belongs to (US1 to US4)

---

## Phase 1: Setup

- [x] T001 Create project skeleton: `ioc-ce-security-detections/src/ioc_ce_security_detections/__init__.py` and `ioc-ce-security-detections/tests/{unit,integration,contract}/` with `__init__.py` files
- [x] T002 Create `ioc-ce-security-detections/pyproject.toml` (Python >=3.13; deps: fastapi, uvicorn, httpx, pydantic-settings, prometheus-client; dev: pytest, pytest-asyncio, pytest-cov, pyyaml, jsonschema, ruff, mypy; script `ioc-ce-security-detections = ioc_ce_security_detections.main:run`; pytest `asyncio_mode = "auto"`; ruff and mypy config)
- [x] T003 [P] Create `ioc-ce-security-detections/.env.example` listing every `IOCCE_*` variable from data-model.md with example values (`IOCCE_OXP_API_BASE_URL=http://localhost:8000`)
- [x] T004 [P] Add `ioc-ce-security-detections/.gitignore` (`.env`, `.venv`, `__pycache__`, `.coverage`)

---

## Phase 2: Foundational (blocks all user stories)

- [x] T005 [P] Write unit tests for `CheckResult` and `HealthState` (initial `unknown`, replace latest, derived `reachable`/`unreachable`, reason truncated to 200 chars) in `ioc-ce-security-detections/tests/unit/test_state.py`
- [x] T006 Implement `CheckResult` (frozen dataclass) and `HealthState` in `ioc-ce-security-detections/src/ioc_ce_security_detections/state.py` per data-model.md
- [x] T007 [P] Write unit tests for settings defaults and env loading (`IOCCE_` prefix, defaults for host, port, interval 30, timeout 10, TLS verify true; `OXP_API_BASE_URL` has no default) in `ioc-ce-security-detections/tests/unit/test_config.py`
- [x] T008 Implement `Settings` (pydantic-settings, `IOCCE_` prefix, fields and defaults from data-model.md) in `ioc-ce-security-detections/src/ioc_ce_security_detections/config.py`

**Checkpoint**: state and settings available.

---

## Phase 3: User Story 1 - Service Liveness and Readiness (P1)

**Goal**: `GET /health` reports liveness plus the latest OXP result (`reachable`, `unreachable` or `unknown`).

**Independent Test**: Build the app with a pre-seeded `HealthState` and request `/health` for each state; no checker required.

### Tests (write first, must fail)

- [x] T009 [P] [US1] Contract test: `/health` responses for unknown, reachable and unreachable states validate against the `HealthReport` schema in `contracts/openapi.yaml` in `ioc-ce-security-detections/tests/contract/test_health_contract.py`
- [x] T010 [P] [US1] Unit tests for US1.1 to US1.4 (200 and `alive` while OXP is unreachable, timestamp and reason present, `unknown` before the first check, endpoint makes no outbound call) in `ioc-ce-security-detections/tests/unit/test_routes_health.py`

### Implementation

- [x] T011 [US1] Implement the `/health` route and `HealthReport` response model reading from `HealthState` in `ioc-ce-security-detections/src/ioc_ce_security_detections/routes.py`
- [x] T012 [US1] Implement `create_app(settings, state)` with `docs_url=None, redoc_url=None, openapi_url=None` (FR-015) and routes included, in `ioc-ce-security-detections/src/ioc_ce_security_detections/main.py`
- [x] T013 [P] [US1] Unit test that `/docs`, `/redoc` and `/openapi.json` return 404 and no routes exist beyond `/health` and `/metrics` (FR-015) in `ioc-ce-security-detections/tests/unit/test_routes_only.py`

**Checkpoint**: `/health` works against seeded state.

---

## Phase 4: User Story 2 - Periodic OXP Status Checks (P1)

**Goal**: A background loop sends `GET {base_url}/healthz` on an interval, records results, survives failures, never overlaps, and closes its HTTP client on shutdown.

**Independent Test**: Run the checker with `httpx.MockTransport` and flip the mock between 200 and failing responses.

### Tests (write first, must fail)

- [x] T014 [P] [US2] Unit tests for `run_once()` with `httpx.MockTransport`: 200 is success; 500, 404 and 302 (not followed) are failures with reason `HTTP <code>`; connect error gives `connection error: <ExceptionClass>`; a delayed response beyond the timeout gives `timeout after <n>s`; a slow-trickle response is cut off at the total deadline; request goes to `{base_url}/healthz` including a base URL with a path prefix and trailing slash; reason never exceeds 200 chars; each failed check emits one WARNING log with reason and duration and a successful check does not (verify with `caplog`) in `ioc-ce-security-detections/tests/unit/test_checker.py`
- [x] T015 [P] [US2] Unit tests for the loop: repeated checks at the interval, an unexpected exception does not stop the loop (US2.2/FR-008), recovery after failure (US2.3), a long check delays rather than overlaps the next (US2.4/FR-009), cancellation closes the HTTP client (FR-016) in `ioc-ce-security-detections/tests/unit/test_checker_loop.py`
- [x] T016 [P] [US2] Integration test: app lifespan starts the checker; `/health` reflects mock-API outage then recovery; shutdown cancels a mid-check run cleanly; `/health` stays under 1 s while a check hangs (SC-002) in `ioc-ce-security-detections/tests/integration/test_lifespan.py`

### Implementation

- [x] T017 [US2] Implement `OxpChecker` in `ioc-ce-security-detections/src/ioc_ce_security_detections/checker.py`: takes an `httpx.AsyncClient` (`follow_redirects=False`, `verify` from settings, `httpx.Timeout(timeout)`), `run_once()` does one GET to `base_url.rstrip("/") + "/healthz"` inside `asyncio.timeout(timeout)`, maps outcomes to `CheckResult` per research.md R5, and logs one WARNING (reason, duration) per failed check; accept an injectable async `sleep` callable (default `asyncio.sleep`) so tests can run the loop without real delays
- [x] T018 [US2] Implement the sequential loop (`await run_once()`, then `await self._sleep(interval)` using the injected sleep, catching all non-cancellation exceptions) and an async `aclose()` in `ioc-ce-security-detections/src/ioc_ce_security_detections/checker.py`
- [x] T019 [US2] Wire the checker into the FastAPI lifespan (create client and start task on startup; cancel the task and close the client on shutdown) and add the `run()` uvicorn entrypoint using `Settings.HOST` and `PORT` in `ioc-ce-security-detections/src/ioc_ce_security_detections/main.py`

**Checkpoint**: the service checks the OXP API end to end. MVP is US1 + US2.

---

## Phase 5: User Story 3 - Metrics Exposure (P2)

**Goal**: `GET /metrics` serves Prometheus text with check counts by outcome, duration, latest reachability and last success time.

**Independent Test**: Record synthetic results in the metrics module and scrape `/metrics`.

### Tests (write first, must fail)

- [x] T020 [P] [US3] Contract test: `/metrics` returns 200 `text/plain` that `prometheus_client.parser` parses in `ioc-ce-security-detections/tests/contract/test_metrics_contract.py`
- [x] T021 [P] [US3] Unit tests for metrics: both `oxp_checks_total` outcomes present at 0 before any check (US3.3), counters split success and failure, `oxp_up` 1 and 0, duration histogram, `oxp_last_success_timestamp_seconds` absent until a success, no `oxp_up` sample before the first check, series count unchanged after many failures in `ioc-ce-security-detections/tests/unit/test_metrics.py`

### Implementation

- [x] T022 [US3] Implement dedicated-registry metrics and `record(result)` in `ioc-ce-security-detections/src/ioc_ce_security_detections/metrics.py` per data-model.md
- [x] T023 [US3] Add the `/metrics` route (`text/plain; version=0.0.4`) in `ioc-ce-security-detections/src/ioc_ce_security_detections/routes.py`, and call `metrics.record()` from `run_once()` in `ioc-ce-security-detections/src/ioc_ce_security_detections/checker.py`

**Checkpoint**: metrics scrapeable.

---

## Phase 6: User Story 4 - Centralized Configuration (P2)

**Goal**: Every setting needed to reach the OXP API is configurable in one place; invalid config fails fast naming the setting; credentials in the URL are rejected.

**Independent Test**: Start with invalid values and confirm exit code 2, the setting named in the message, and no input values printed.

### Tests (write first, must fail)

- [x] T024 [P] [US4] Unit tests for validation: missing `OXP_API_BASE_URL`; scheme other than http/https; no host; userinfo (`http://user:pw@host`); query or fragment; interval <= 0 or non-numeric; timeout <= 0; port out of range; trailing slash stripped; each error names the setting and the message does not contain the supplied value in `ioc-ce-security-detections/tests/unit/test_config_validation.py`
- [x] T025 [P] [US4] Unit test that a timeout greater than the interval is accepted and logs one warning in `ioc-ce-security-detections/tests/unit/test_config_warning.py`
- [x] T026 [P] [US4] Integration test: `run()` with invalid environment exits with code 2 and prints `<setting>: <message>` lines, with a distinctive password in the URL never appearing in output (SC-007, FR-014); and a valid config makes the checker use the configured URL and interval (US4.1, US4.3) in `ioc-ce-security-detections/tests/integration/test_startup_validation.py`

### Implementation

- [x] T027 [US4] Add field constraints and the base URL validator (scheme, host, no userinfo/query/fragment, strip trailing `/`) to `ioc-ce-security-detections/src/ioc_ce_security_detections/config.py`
- [x] T028 [US4] In `run()` catch `pydantic.ValidationError`, print only setting names and messages (never input values), exit with code 2; log the timeout-greater-than-interval warning; log effective settings at startup in `ioc-ce-security-detections/src/ioc_ce_security_detections/main.py`

**Checkpoint**: all four stories complete.

---

## Phase 7: Polish and Cross-Cutting

- [x] T029 [P] Run `ruff check`, `ruff format --check` and `mypy` in `ioc-ce-security-detections/`; fix all warnings (Gate 5)
- [x] T030 [P] Run `pytest --cov=ioc_ce_security_detections` and confirm >= 80% line coverage (Gate 2)
- [x] T031 [P] Add `ioc-ce-security-detections/README.md` (purpose, config table, run instructions, the liveness-only limitation) and add the service to `docs/plans/ARCHITECTURE.md`
- [x] T032 [P] Add CI steps for lint, tests, `pip-audit` and `gitleaks` covering `ioc-ce-security-detections/` (Gates 5 and 6)
- [x] T033 Add a long-outage test (simulate thousands of failing checks by injecting a no-delay `sleep` into `OxpChecker`, assert stored state and metric series count stay constant) in `ioc-ce-security-detections/tests/integration/test_outage_bounded.py` (SC-005)
- [x] T034 Run all quickstart.md scenarios against a local OXP API and record results (Gate 7)

---

## Dependencies and Execution Order

- Phase 1 -> Phase 2 -> user stories -> Phase 7.
- **US1** depends on Phase 2 only. **US2** depends on Phase 2 and on `create_app` (T012). **US3** depends on US2 because T023 edits `checker.py`; T022 can start after Phase 2. **US4** hardens `config.py` and `main.py`, so run it after US2.
- Within a story: tests first (confirm they fail), then implementation.
- Tasks touching the same file (`checker.py`, `routes.py`, `main.py`, `config.py`) run one after another.

### Parallel opportunities

- Phase 1: T003 with T004.
- Phase 2: T005 with T007.
- US1: T009, T010, T013. US2: T014, T015, T016. US3: T020, T021. US4: T024, T025, T026.
- Polish: T029 to T032.
- After Phase 2, US1 and the metrics module (T022) can proceed in parallel.

## Implementation Strategy

1. **MVP**: Phases 1 to 4 (US1 + US2). Validate with quickstart scenarios 1 to 5.
2. Add US3, validate scenarios 6 and 7.
3. Add US4, validate scenario 8.
4. Polish and the full quickstart run (scenarios 9 and 10 included).
