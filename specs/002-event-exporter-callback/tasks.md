---
description: "Task list for Event Exporter Callback Endpoint and Container Packaging"
---

# Tasks: Event Exporter Callback Endpoint and Container Packaging

**Input**: Design documents from `/specs/002-event-exporter-callback/`
**Prerequisites**: plan.md, spec.md (including the 2026-10-23 addition), research.md, data-model.md, contracts/callback-openapi.yaml, contracts/container.md, quickstart.md

**Tests**: Included. The constitution (Principle IV) and `docs/plans/TESTING.md` require test-first development: write each test, confirm it fails, then implement. Container checks (US5) are covered by a smoke script because they need Docker.

**Organization**: Grouped by user story. App root is `ioc-ce-security-detections/`; source in `ioc-ce-security-detections/src/ioc_ce_security_detections/`; tests in `ioc-ce-security-detections/tests/`. The `ioc-scaling-oxp` submodule is read (schema file) but never modified or imported.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story the task belongs to (US1 to US5)

---

## Phase 1: Setup

- [x] T001 Move `jsonschema` from the dev group to runtime dependencies and add `rfc3339-validator` in `ioc-ce-security-detections/pyproject.toml`, then regenerate `ioc-ce-security-detections/uv.lock` with `uv lock`
- [x] T002 [P] Create `ioc-ce-security-detections/tests/fixtures/events/valid/` with one valid sample JSON file per event type in `ioc-scaling-oxp/event-exporter/internal/otlp/realtime-client-event.schema.json` (20 types: session started/completed, node started/completed, edge updated, LLM started/completed, tool started/completed, A2A/SLIM/MCP message sent/received/completed as the schema allows, `a2a.agent_card`, `mcp.tools.discovered`, `mcp.tools.published`), named `<type>.json`
- [x] T003 [P] Create `ioc-ce-security-detections/tests/fixtures/events/invalid/` with one file per violation kind: missing `session`, missing `source`, unknown `type`, tool event without `tool.name`, extra top-level field, bad `time`, bad `trace_id`, `session.sequence` 0 on a non-definition event, non-object JSON (array), and empty body
- [x] T004 [P] Add `IOCCE_EVENT_SCHEMA_PATH`, `IOCCE_CALLBACK_PATH` and `IOCCE_MAX_BODY_BYTES` with defaults and comments to `ioc-ce-security-detections/.env.example`

---

## Phase 2: Foundational (blocks all user stories)

- [x] T005 [P] Write unit tests for the three new settings (defaults; `max_body_bytes` must be > 0; `callback_path` must start with `/` and must not be `/health` or `/metrics`; error lines name `IOCCE_<SETTING>` and never the value) in `ioc-ce-security-detections/tests/unit/test_config_callback.py`
- [x] T006 Add `event_schema_path`, `callback_path` and `max_body_bytes` with validators to `Settings` in `ioc-ce-security-detections/src/ioc_ce_security_detections/config.py` (FR-016)
- [x] T007 [P] Write unit tests for `EventValidator` in `ioc-ce-security-detections/tests/unit/test_events.py`: every valid fixture passes; every invalid fixture fails; errors have `path`, `keyword`, `detail`; no error detail contains a submitted value (use a sentinel string in `input`/`output` and ids); at most 10 errors; invalid timestamps rejected; load failures (missing file, not JSON, invalid schema) raise `SchemaLoadError` naming the setting and problem but not schema content
- [x] T008 Implement `EventValidator` in `ioc-ce-security-detections/src/ioc_ce_security_detections/events.py`: load and compile the schema once with `Draft202012Validator` and a date-time `FormatChecker`; `validate(obj)` returns the event `type` or a list of safe errors built from keyword, JSON pointer and schema-side values via `best_match` (research R1, R2)
- [x] T009 [P] Write unit tests for the new metrics (`callback_events_total{type}` increments; `callback_rejected_total` starts with all four reasons at 0; unknown `type` values cannot create series) in `ioc-ce-security-detections/tests/unit/test_metrics_callback.py`
- [x] T010 Add `callback_events_total` and `callback_rejected_total` with `record_event(type)` and `record_rejection(reason)` to `Metrics` in `ioc-ce-security-detections/src/ioc_ce_security_detections/metrics.py` (research R5)
- [x] T011 [P] Write an integration test that startup exits with code 2 and a message naming `IOCCE_EVENT_SCHEMA_PATH` when the schema is missing, unreadable, not JSON, or an invalid schema, without printing schema content, in `ioc-ce-security-detections/tests/integration/test_schema_startup.py` (FR-017)
- [x] T012 Load the validator in `run()` and pass it to `create_app()` in `ioc-ce-security-detections/src/ioc_ce_security_detections/main.py`; print the error and `SystemExit(2)` on `SchemaLoadError`; include the schema path and callback path in the startup log line (never schema content)
- [x] T012a Make `validator` an optional keyword argument of `create_app()` and `register_routes()` (default `None`, which skips registering the callback route) in `ioc-ce-security-detections/src/ioc_ce_security_detections/main.py` and `routes.py`, so the existing 001 tests keep working; add a `callback_app` fixture in `ioc-ce-security-detections/tests/conftest.py` that builds the app with a real `EventValidator`, and use it in the callback tests (T013 to T024)

**Checkpoint**: settings, validator and metrics available; existing tests still pass; the service refuses to start with a bad schema.

---

## Phase 3: User Story 1 - Receive Realtime Events (Priority: P1) MVP

**Goal**: A conforming event POSTed to `/callback` is acknowledged with 200, logged and counted.

**Independent Test**: POST each valid fixture and confirm a 200 `{"status":"accepted"}` plus a metrics increment per type.

- [x] T013 [P] [US1] Write contract tests in `ioc-ce-security-detections/tests/contract/test_callback_contract.py`: every valid fixture returns 200 with `{"status":"accepted"}` (parametrized over the fixtures); response arrives with no outbound HTTP call (use a transport that fails if used)
- [x] T014 [P] [US1] Write unit tests in `ioc-ce-security-detections/tests/unit/test_callback_accept.py`: accepted event increments `callback_events_total{type}`; exactly one INFO log line with `type`, `session.id` and `source.service_name`; log line never contains `input`/`output` content; control characters in ids are escaped in the log
- [x] T015 [US1] Implement the POST handler (parse body, validate, record metric, log, return `{"status":"accepted"}`) in `ioc-ce-security-detections/src/ioc_ce_security_detections/callback.py`; register it at `settings.callback_path` in `ioc-ce-security-detections/src/ioc_ce_security_detections/routes.py` and pass the validator and settings through `register_routes`
- [x] T016 [US1] Extend `ioc-ce-security-detections/tests/unit/test_routes_only.py` so the route allow-list includes the callback path and still excludes `/docs`, `/redoc` and `/openapi.json`

**Checkpoint**: valid events are received end to end.

---

## Phase 4: User Story 2 - Reject Malformed Events Clearly (Priority: P1)

**Goal**: Anything that does not match the schema is refused with a specific error, not counted as received.

**Independent Test**: POST each invalid fixture and confirm a client-error status, an error that names the failing part, and a rejection metric.

- [x] T017 [P] [US2] Write contract tests in `ioc-ce-security-detections/tests/contract/test_callback_rejections.py`: body not JSON and empty body return 400 `invalid_json`; JSON that is not an object returns 400; every schema-violation fixture returns 422 with `errors[]` naming the path or missing property; response body matches `Rejection` in `contracts/callback-openapi.yaml`; sentinel values placed in the body never appear in the response
- [x] T018 [P] [US2] Write unit tests in `ioc-ce-security-detections/tests/unit/test_callback_reject_metrics.py`: rejections increment `callback_rejected_total{reason}` and do not touch `callback_events_total`; rejections log the reason and error paths but no values
- [x] T019 [US2] Add the rejection paths (400 for empty/not-JSON/not-object, 422 with the safe error list, metrics, logging) to the handler in `ioc-ce-security-detections/src/ioc_ce_security_detections/callback.py`

**Checkpoint**: US1 and US2 together form a validating callback.

---

## Phase 5: User Story 3 - Reachable over Plain HTTP (Priority: P1)

**Goal**: All endpoints work over plain HTTP with no TLS settings and no redirects.

**Independent Test**: With default settings, request `/health`, `/metrics` and `/callback` over HTTP.

- [x] T020 [P] [US3] Write tests in `ioc-ce-security-detections/tests/integration/test_plain_http.py`: start the app with uvicorn on an ephemeral port with no TLS settings and request all three endpoints with `httpx` over `http://`; assert no 3xx and no refusal; assert `health` and `metrics` stay responsive while `/callback` returns errors (FR-014)
- [x] T021 [US3] Fix whatever T020 exposes (expected: nothing, since the service never configured TLS or redirects); confirm `run()` passes no `ssl_*` options to uvicorn in `ioc-ce-security-detections/src/ioc_ce_security_detections/main.py`

**Checkpoint**: plain-HTTP behavior is proven by test rather than assumed.

---

## Phase 6: User Story 4 - Method and Size Safeguards (Priority: P2)

**Goal**: Only well-formed JSON POSTs of reasonable size reach validation.

**Independent Test**: Send GET/PUT/DELETE, a non-JSON content type and an oversized body, and confirm 405, 415 and 413.

- [x] T022 [P] [US4] Write contract tests in `ioc-ce-security-detections/tests/contract/test_callback_safeguards.py`: GET, PUT and DELETE return 405 with `Allow: POST`; `text/plain`, missing content type and `application/xml` return 415; `application/json; charset=utf-8` and `application/cloudevents+json` are accepted; a body over the limit returns 413 both with a large `Content-Length` and with chunked/streamed bodies, and the app never reads more than the limit plus one chunk
- [x] T023 [P] [US4] Write unit tests for `IOCCE_MAX_BODY_BYTES` (small cap triggers 413; default is 1048576) and for the `unsupported_media_type` and `payload_too_large` metrics in `ioc-ce-security-detections/tests/unit/test_callback_limits.py`
- [x] T024 [US4] Add the content-type check (415), declared-length check and capped streaming read (413) ahead of JSON parsing in `ioc-ce-security-detections/src/ioc_ce_security_detections/callback.py` per research R3

**Checkpoint**: callback is hardened against misuse.

---

## Phase 7: User Story 5 - Run the Service as a Container (Priority: P2)

**Goal**: One compose command builds and runs the service with the callback working inside the container.

**Independent Test**: `ioc-ce-security-detections/scripts/smoke-container.sh` builds via compose, waits for healthy, and exercises health, metrics and callback over HTTP.

- [x] T025 [P] [US5] Create `ioc-ce-security-detections/Dockerfile.dockerignore` as an allow-list (`*`, then `!ioc-ce-security-detections/pyproject.toml`, `!ioc-ce-security-detections/uv.lock`, `!ioc-ce-security-detections/src/**`, `!ioc-scaling-oxp/event-exporter/internal/otlp/realtime-client-event.schema.json`) so `.env`, `.venv`, tests, `.git` and other submodules never enter the build (FR-021)
- [x] T026 [US5] Create `ioc-ce-security-detections/Dockerfile` modeled on `ioc-scaling-oxp/ioc-analytics-api/api/Dockerfile` (research R8, contracts/container.md): `python:3.13-slim-trixie` builder and runner, pinned `uv==0.5.26`, `UV_PROJECT_ENVIRONMENT=/app`, dependency layer then source layer with `uv sync --frozen --no-dev`, copy the schema to `/app/schema/` and set `IOCCE_EVENT_SCHEMA_PATH`, non-root `user`, `EXPOSE 8080`, exec-form `CMD ["/app/bin/ioc-ce-security-detections"]`, no build secrets
- [x] T027 [US5] Create `ioc-ce-security-detections/docker-compose.yml` (research R9, contracts/container.md): build context `..` with dockerfile `ioc-ce-security-detections/Dockerfile`; every `IOCCE_*` setting via `environment:` with `${VAR:-default}`; `IOCCE_OXP_API_BASE_URL` as `${...:?message}`; ports `${IOCCE_PORT:-8080}:${IOCCE_PORT:-8080}`; `extra_hosts: host.docker.internal:host-gateway`; health check on `/health` using `/app/bin/python` (interval 15s, timeout 5s, retries 3, start_period 10s); `restart: unless-stopped`; `cap_drop: [ALL]`; `security_opt: [no-new-privileges:true]`
- [x] T028 [US5] Create `ioc-ce-security-detections/scripts/smoke-container.sh` (executable, `set -euo pipefail`): fail if the submodule schema is missing; `docker compose up --build -d`; wait for `healthy` with a timeout; GET `/health` and `/metrics`; POST a valid fixture (expect 200) and an invalid one (expect 422); confirm `id -u` in the container is not 0; confirm `/app/schema/realtime-client-event.schema.json` exists; confirm the image has no `.env` and no `tests/` directory; confirm `compose up` without `IOCCE_OXP_API_BASE_URL` fails naming the variable; confirm a container started with an invalid URL exits 2 naming the setting only; grep the image filesystem for credential patterns and confirm none; kill the service process and confirm compose restarts it; run the container's own health check command against a port with no service and confirm it fails, and confirm the configured worst-case time to report `unhealthy` (retries × (interval + timeout)) is within 3 minutes (`docker pause` marks a container unhealthy instantly, so it does not exercise the check); kill-and-restart is simulated by SIGTERM to PID 1 because `docker kill` is treated as a manual stop; `docker compose stop` and confirm a clean exit; always `docker compose down` on exit
- [x] T029 [US5] Run `ioc-ce-security-detections/scripts/smoke-container.sh` and fix any failures in the files from T025 to T027; record the health-timing result (healthy under 60 s) in the task notes — result: healthy after 6-7 s, worst-case unhealthy detection 60 s

**Checkpoint**: the service builds and runs as a container with every User Story 5 scenario checked.

---

## Phase 8: Polish and Cross-Cutting

- [x] T030 [P] Add a load test in `ioc-ce-security-detections/tests/integration/test_callback_burst.py` that sustains 100 valid events per second for 10 seconds with interleaved `/health` and `/metrics` requests; assert every event is acknowledged in under 1 s and `/health` and `/metrics` respond in under 1 s (SC-003, SC-004); if it fails, move validation to `asyncio.to_thread` (research R4)
- [x] T030a [P] Add integration tests in `ioc-ce-security-detections/tests/integration/test_callback_lifecycle.py`: an in-flight POST completes during shutdown, and the callback still returns 200 while the OXP check is failing
- [x] T031 [P] Update `ioc-ce-security-detections/README.md` with the callback endpoint, the three new settings, the new metrics, the container and compose instructions, and the note that the image must be rebuilt after a schema submodule update
- [x] T032 [P] Update `docs/plans/ARCHITECTURE.md` with the callback and container components (create the section if absent)
- [x] T033 Run `uv run pytest --cov=ioc_ce_security_detections` (coverage at least 80% on new code), `uv run ruff check . && uv run ruff format --check .` and `uv run mypy` in `ioc-ce-security-detections/`; fix findings
- [x] T034 Walk through `specs/002-event-exporter-callback/quickstart.md` end to end, including pointing the exporter at the container on port 9100 (SC-007), and confirm every command behaves as written; also confirm the container can reach an OXP API running on the host through `host.docker.internal` (FR-024) — walked through on port 9100 with a host stub OXP API: health reachable, valid 200, invalid 422, GET 405, metrics, non-root, schema present, healthy. The real exporter binary was not run; delivery to `localhost:9100/callback` was checked with curl.
- [x] T035 Tidy the Technical Context bullets that `update-agent-context.sh` appended to `CLAUDE.md` (add labels, drop "(unchanged)")

---

## Dependencies and Execution Order

- Phase 1 has no dependencies. T002 to T004 can run in parallel; T001 comes first so the dependency exists for later tests.
- Phase 2 depends on Phase 1 and blocks every story. Within it, each test task comes before its implementation task; T005/T007/T009/T011 are independent of each other. T012 needs T006, T008 and T010.
- US1 (Phase 3) depends on Phase 2. US2 and US4 modify the same handler file as US1, so they follow US1 in order (US1, then US2, then US4). US3 only needs the handler to exist, so it can run any time after US1.
- US5 (Phase 7) depends on US1 (the container smoke test posts events) and Phase 2 (the schema setting). T025 can start right after Phase 1, but T029 needs US1 and US2 complete.
- Polish (Phase 8) comes last. T030, T030a, T031 and T032 are independent.

```text
Phase 1 -> Phase 2 -> US1 -> US2 -> US4
                        \-> US3
                        \-> US5 (build files in parallel; smoke test after US2)
                                -> Polish
```

## Parallel Execution Examples

- After T001: T002, T003 and T004 together.
- Phase 2 tests: T005, T007, T009 and T011 together, then T006, T008 and T010 together.
- US1 tests: T013 and T014 together.
- US5 files: T025 can run in parallel with US1 to US4 work; T026 and T027 follow it.
- Polish: T030, T030a, T031 and T032 together.

## Implementation Strategy

- **MVP**: Phases 1, 2 and US1. At that point valid events are received, logged and counted.
- **Increment 2**: US2 and US3 (the other P1 stories), which complete the endpoint's contract.
- **Increment 3**: US4 hardening and US5 packaging (both P2). US5's build files can start earlier if someone else is free.
- Every task in a story is test-first: write the test, see it fail, then implement.
