---

description: "Task list for CFN Integration for the Security Detections CE"
---

# Tasks: CFN Integration for the Security Detections CE

**Input**: Design documents from `/specs/007-cfn-ce-integration/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: Required. The constitution mandates test-first (principle IV). Test tasks come before the code they cover and MUST fail first.

**Organization**: Grouped by user story. Paths are relative to the repository root. `SVC` = `ioc-ce-security-detections`, `PKG` = `SVC/src/ioc_ce_security_detections`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on unfinished tasks)
- **[Story]**: US1 = register with the fabric at startup, US2 = answer enforcement calls over gRPC, US3 = accept MAS lifecycle notifications

## Phase 1: Setup

- [x] T001 Run `uv run pytest` in `SVC/` and confirm the baseline is green; stop and report if not. Existing tests must keep passing, except the one cognition-store `ce_id` assertion that T014 updates: no existing test sets `run_grpc`, and `create_app` never contacts CFN, so after T017 and T026 re-run the full suite to confirm none of them binds port 50051 or sends a CFN request
- [x] T002 Add `grpcio>=1.60`, `grpcio-reflection>=1.60`, `protobuf>=4.25` to dependencies and `grpcio-tools>=1.60` to the dev group in `SVC/pyproject.toml`; run `uv lock` (needs `UV_INDEX_OUTSHIFT_PYPI_*` credentials) to update `SVC/uv.lock`
- [x] T003 [P] Copy `ioc-scale-cf-demo-ce/template-ce/proto/ce.proto` unchanged to `SVC/proto/ce.proto`
- [x] T004 [P] Create `SVC/scripts/generate_proto.py` (regenerate, and `--check` to fail on stale files) adapted from the template script, output to `PKG/generated/`
- [x] T005 Run the generator to create `PKG/generated/__init__.py`, `ce_pb2.py`, `ce_pb2_grpc.py` (relative import fix applied)

---

## Phase 2: Foundational (blocks all user stories)

- [x] T006 [P] Contract test in `SVC/tests/contract/test_proto_bindings.py`: `generate_proto.py --check` passes and `ce.proto` is byte-identical to the template copy when the submodule is present (skip otherwise)
- [x] T007 [P] Unit tests in `SVC/tests/unit/test_config_cfn.py`: defaults (`grpc_port` 50051, `ce_host` `localhost`, notifications enabled, path `/notification`, decision `allow`, `cfn_url` None, `ce_name` `ioc-ce-security-detections`, `ce_version` equal to the installed package version (and `0.0.0` when `importlib.metadata` raises `PackageNotFoundError`), empty `ce_name`/`ce_version` rejected, `default_ce_id` the former fixed UUID `bbb8abd7-982b-4d07-908d-bc0204930d30`, `cfn_timeout_seconds` 10, `cfn_retry_interval_seconds` 30, `cfn_retry_max_attempts` 10; a non-positive timeout or retry interval, a negative attempt count and a non-UUID `default_ce_id` are rejected), `evaluate_decision` accepts only allow/deny (case and whitespace normalised), `cfn_url` validator rejects credentials/query/fragment/bad scheme without echoing the value, `grpc_port` equal to `port` rejected, `notification_path` rejected when reserved or equal to `callback_path`, and `callback_path` rejected when equal to `notification_path` (both orderings), `IOCCE_CE_TYPE` is ignored (type is not a setting)
- [x] T008 Add the new settings to `PKG/config.py` (`cfn_url`, `grpc_port`, `ce_host`, `ce_name` (default `ioc-ce-security-detections`), `ce_version` (default from package metadata, fallback `0.0.0`), `evaluate_decision`, `enable_notifications`, `notification_path`, `cfn_timeout_seconds`, `cfn_retry_interval_seconds`, `cfn_retry_max_attempts`, `default_ce_id`, a UUID defaulting to `bbb8abd7-982b-4d07-908d-bc0204930d30` and documented in a comment as for testing and standalone runs without a CFN URL) with field validators and a cross-field model validator for the port and path collisions, plus the module constant `CE_TYPE: Final = "DETECTIVE"`; make T007 pass
- [x] T009 [P] Unit tests in `SVC/tests/unit/test_metrics_cfn.py` for counters `evaluate_decisions_total{outcome}` and `notifications_total` (bounded labels) rendered by `/metrics`
- [x] T010 Add the two counters and `record_evaluation(outcome)` / `record_notification()` to `PKG/metrics.py`; make T009 pass
- [x] T011 Rename `_is_json` and `_read_capped` in `PKG/callback.py` to public names and update their uses; run the existing callback tests to confirm no behavior change

**Checkpoint**: settings, bindings and metrics ready.

---

## Phase 3: User Story 1 - Register with the fabric at startup (Priority: P1) MVP

**Goal**: The CE announces itself to CFN on startup, updates on conflict, retries in the background if the first attempt fails, and is never blocked by failures.

**Independent Test**: Start the app against an `httpx.MockTransport` fake CFN; check the POST payload, the 409 → PATCH path, and that failures leave the app serving.

### Tests for User Story 1 (write first, must fail)

- [x] T012 [P] [US1] Unit tests in `SVC/tests/unit/test_registration.py` with `httpx.MockTransport`: 201 returns `CeIdentity(ce_id, cfn_id)`; payload `name` and `version` come from `ce_name`/`ce_version`; payload has name, version, `ce_type` `DETECTIVE`, `enforcing_url` `host:grpc_port`, `enforcing_endpoint` `ioc.ce.v1.CognitionEngine`, `health_url`, `health_endpoint` `/health`, notification fields only when enabled; a response slower than `cfn_timeout_seconds` (POST, or POST plus PATCH together) fails the attempt within that deadline and returns None; 409 with `existing_ce_id` at top level and under `detail` → PATCH to `/api/cognition-engine/{id}` with the four address fields and 200 returns the identity; 409 without id, 5xx, timeout and connect error return None and log only the status code or exception class (no body, no credentials); redirects not followed
- [x] T013 [P] [US1] Tests in `SVC/tests/integration/test_registration_startup.py`: `run()` (with `uvicorn.run` and the fake CFN transport patched) calls registration once before the app is created and passes the returned `CeIdentity` to `create_app`; `app.state.ce_identity` holds `ce_id` and `cfn_id` after a 201 and after a 409 → PATCH; with no `cfn_url` there is no request, a log line says the CE runs unregistered, and `ce_identity` is None; a failing, refusing or hanging fake CFN (bounded by `cfn_timeout_seconds`, set small in the test) yields None and the app still builds and serves `/health`, `/metrics` and the callback; `create_app(settings)` with default arguments never contacts CFN. If the first attempt fails the app is built with `ce_identity` None and the retry loop (T015/T022) takes over
- [x] T014 [US1] Tests first (must fail): update `SVC/tests/unit/test_collector.py` (the `rig` helper passes `ce_id=lambda: TEST_CE_ID` to `OxpChecker`; `test_ended_session_output_is_stored_once` asserts `body["ce_id"]` equals `TEST_CE_ID` instead of `r.settings.ce_id`); add tests that `build_request(ce_id, session_id, events)` writes the given id; that a checker whose provider returns None collects events normally but sends no cognition-store request and logs one warning (not one per session); that `create_app` gives the checker a provider returning the current `app.state.ce_identity.ce_id`, so replacing the identity changes the id used by the next write; that with `cfn_url` unset the provider returns `settings.default_ce_id` and output is written under it; that with `cfn_url` set and no identity nothing is written (no fallback to `default_ce_id`); and that `Settings` has no `ce_id` field and ignores a leftover `IOCCE_CE_ID` (`SVC/tests/unit/test_config_cfn.py`)
- [x] T015 [US1] Tests first (must fail) in `SVC/tests/unit/test_reregister.py` with the fake CFN transport and an injected `sleep`: after a failed first attempt the loop calls `register_ce` every `cfn_retry_interval_seconds`; on the first success it replaces `app.state.ce_identity` with the returned `CeIdentity` and stops; after `cfn_retry_max_attempts` failures it logs one error (no credentials or payload) and stops; max attempts 0 starts no loop; no loop when `cfn_url` is unset or the first attempt succeeded; the task is cancelled promptly on shutdown even while sleeping or mid-request; endpoints keep answering while it runs; the next cognition store write after a successful retry uses the new `ce_id`

### Implementation for User Story 1

- [x] T016 [US1] Implement `CeIdentity` (frozen dataclass: `ce_id`, `cfn_id`), `RegistrationRequest` and `async def register_ce(settings, *, transport=None) -> CeIdentity | None` in `PKG/registration.py` per `contracts/cfn-registration.md`: build the request from `Settings`, POST (PATCH on 409) under one `asyncio.timeout(settings.cfn_timeout_seconds)` deadline, no redirects, close its own client, return the identity or None, never raise; make T012 pass
- [x] T017 [US1] In `PKG/main.py` `run()`, after settings and schema validation and before `uvicorn.run`, call `asyncio.run(register_ce(settings))` when `cfn_url` is set (log the unregistered notice otherwise) and pass the result to `create_app(..., ce_identity=identity)`; `create_app` gains `ce_identity: CeIdentity | None = None` and stores it in `app.state.ce_identity`. The lifespan does no registration. Make T013 pass The lifespan only starts the re-register task from T022.
- [x] T018 [US1] Add the CFN address, CE host/name/version and gRPC port to `log_startup` in `PKG/main.py` (never the full URL userinfo; the validator already forbids it)
- [x] T019 [US1] Change `build_request` in `PKG/store.py` to take `ce_id: str` instead of reading `settings.ce_id`
- [x] T020 [US1] Change `OxpChecker.__init__` in `PKG/checker.py` to take `ce_id: Callable[[], str | None]` (default `lambda: None`); `_store_output` calls it at write time, skips the write and logs a single warning ("no CFN-issued CE id; cognition store output is not written") when it returns None, otherwise passes the value to `build_request`; in `PKG/main.py` `create_app` pass a provider returning `app.state.ce_identity.ce_id` if an identity exists, else `str(settings.default_ce_id)` when `settings.cfn_url` is None, else None (serialize with T017 and T026, same file)
- [x] T021 [US1] Remove the `ce_id` field from `PKG/config.py` (`default_ce_id` was added in T008; keep the `UUID` import); replace the `IOCCE_CE_ID` row in `SVC/README.md` with `IOCCE_DEFAULT_CE_ID` (used only when `IOCCE_CFN_URL` is unset; with a CFN URL the id CFN issued at registration is written, and nothing is written until registration succeeds); fix any remaining `settings.ce_id` use found by `grep -rn "settings.ce_id\|IOCCE_CE_ID" SVC`; run the full suite
- [x] T022 [US1] Implement `async def reregister_loop(app, settings, *, transport=None, sleep=asyncio.sleep)` in `PKG/registration.py` and start it from the `PKG/main.py` lifespan through the `AsyncExitStack` (cancel on exit) when `settings.cfn_url` is set, `cfn_retry_max_attempts > 0` and `app.state.ce_identity` is None; make T015 pass (serialize with T017, T026 and T020, same file)

**Checkpoint**: US1 works alone; the CE appears in CFN (retrying in the background if the first attempt fails), and its CFN-issued id replaces the former `IOCCE_CE_ID` setting, with `IOCCE_DEFAULT_CE_ID` used only when no CFN URL is set.

---

## Phase 4: User Story 2 - Answer enforcement calls over gRPC (Priority: P1)

**Goal**: `Evaluate` returns the configured fixed decision without logging intent text; `GetInfo` reports `DETECTIVE` and the version.

**Independent Test**: In-process `grpc.aio` server on an ephemeral port with a real client, decision set to each value.

### Tests for User Story 2 (write first, must fail)

- [x] T023 [P] [US2] Unit tests in `SVC/tests/unit/test_grpc_servicer.py`: allow (default) and deny responses carry outcome, non-empty reason, echoed `trace_id`, ISO-8601 UTC timestamp, `details` `{schema, configured_decision}`; `GetInfo` returns `DETECTIVE` and the configured version; with marker text in `original_intent`, `task_intent`, `delegated_task` and `response_content`, `caplog` contains the marker 0 times; an internal error yields `INTERNAL` with a fixed message
- [x] T024 [P] [US2] Integration tests in `SVC/tests/integration/test_grpc_server.py`: a busy port makes startup fail naming `IOCCE_GRPC_PORT`; real client call to both RPCs on an ephemeral port; reflection lists the service; the server stops within the grace period; evaluating increments `evaluate_decisions_total`; a gRPC call never causes an OXP request (fake OXP records zero hits)

### Implementation for User Story 2

- [x] T025 [US2] Implement `CognitionEngineServicer` and `GrpcServer` (`start()`, `stop(grace=5)`, bound port, reflection, insecure port) in `PKG/grpc_server.py` per `contracts/enforcement-grpc.md`; make T023 pass
- [x] T026 [US2] Add `run_grpc: bool = False` to `create_app` and restructure the `PKG/main.py` lifespan with an `AsyncExitStack` so the checker (guarded by `run_checker`, no early return) and the gRPC server (guarded by `run_grpc`) start independently and stop in reverse order; `run()` passes `run_grpc=True`. On exit the stack also cancels and awaits every task left in `app.state.notification_tasks` (create the empty set in `create_app`). A busy port fails startup naming `IOCCE_GRPC_PORT`. Make T024 pass

**Checkpoint**: the fabric can call the CE; with US1 the whole enforcement path works.

---

## Phase 5: User Story 3 - Accept MAS lifecycle notifications (Priority: P2)

**Goal**: Acknowledge notifications immediately and log a MAS summary pulled from CFN afterwards.

**Independent Test**: Post notifications to the running app with a fake CFN that succeeds, fails and hangs.

### Tests for User Story 3 (write first, must fail)

- [x] T027 [P] [US3] Unit tests in `SVC/tests/unit/test_notification_summary.py` for `format_mas_summary` using fixtures (agents, topologies, nodes, edges, tools, MCP binding; missing or wrong-typed fields print "not supplied"; configuration, schemas and raw snapshots never appear)
- [x] T028 [P] [US3] Contract tests in `SVC/tests/contract/test_notification_contract.py`: 200 `{"status":"received"}` for a valid body; 415 non-JSON content type; 413 over the body cap; 400 for empty, invalid JSON or non-object; non-string `mas_id` → 200 with no CFN request; route absent (404) when notifications are disabled; custom `notification_path` honoured
- [x] T029 [P] [US3] Integration tests in `SVC/tests/integration/test_notification_lookup.py`: with fake CFN returning 200, the summary is logged and the request was `GET /api/multi-agentic-systems/{id}?metadata=true` with the id URL-encoded; with 500, timeout or connect error the response is still 200 and a warning is logged; the response is returned before a slow lookup finishes; no `cfn_url` → no lookup; an OXP request is never made; `notifications_total` increments. Shutdown while a lookup is in flight (fake CFN hanging) cancels it and completes within a bounded time

### Implementation for User Story 3

- [x] T030 [US3] Port `format_mas_summary` and helpers from the template `notification_server.py` to `PKG/notification.py`; make T027 pass
- [x] T031 [US3] Implement `register_notification(app, settings, metrics, ...)` in `PKG/notification.py` per `contracts/notification-endpoint.md`: reuse `is_json`/`read_capped` and the callback's rejection body shape, log fields with `%r`, run the CFN lookup (5 s timeout, no redirects) as a background task after the response, kept in `app.state.notification_tasks` with a done-callback that discards it; make T028 and T029 pass
- [x] T032 [US3] Call `register_notification` from `register_routes` in `PKG/routes.py` when `enable_notifications` is true (the registration payload's notification fields are already handled by T016)

**Checkpoint**: all three stories work independently and together.

---

## Phase 6: Polish & Cross-Cutting Concerns

- [x] T033 [P] Update `SVC/Dockerfile` to `EXPOSE 8080 50051`
- [x] T034 [P] Update `SVC/docker-compose.yml`: publish `${IOCCE_GRPC_PORT:-50051}`, pass `IOCCE_CFN_URL` (optional), `IOCCE_CFN_TIMEOUT_SECONDS`, `IOCCE_CFN_RETRY_INTERVAL_SECONDS`, `IOCCE_CFN_RETRY_MAX_ATTEMPTS`, `IOCCE_DEFAULT_CE_ID`, `IOCCE_CE_HOST`, `IOCCE_CE_NAME`, `IOCCE_CE_VERSION`, `IOCCE_GRPC_PORT`, `IOCCE_EVALUATE_DECISION`, `IOCCE_ENABLE_NOTIFICATIONS`, `IOCCE_NOTIFICATION_PATH` with defaults; no credentials
- [x] T035 Check root `docker-compose.yml`, `Makefile` and `deploy/` for how the stack could reach CFN; write a "Connecting to CFN" section in `SVC/README.md` listing the values to set for the stack (`IOCCE_CFN_URL`, `IOCCE_CE_HOST` reachable by CFN, e.g. a service name or `host.docker.internal`, `IOCCE_GRPC_PORT`) and check they match `docker-compose.yml` defaults; do not edit submodule files
- [x] T036 Extend `SVC/scripts/smoke-container.sh` to check the gRPC port is open and `/notification` answers 200 in the container
- [x] T037 [P] Update `SVC/README.md` (new settings table, endpoints, gRPC port, registration behavior, `DETECTIVE` type) (the `CLAUDE.md` constraints were restored and amended during analysis remediation)
- [x] T038 Add a paragraph "Spec `specs/007-cfn-ce-integration/` adds ..." to the `ioc-ce-security-detections` section of `docs/plans/ARCHITECTURE.md` (gRPC `CognitionEngine` service, `/notification`, startup registration and background re-registration, `DETECTIVE` type, fabric-issued `ce_id`) and update the section's opening sentence that lists the endpoints; `docs/plans/TESTING.md` needs no change unless a gate changes
- [x] T039 Run in `SVC/`: `uv run pytest --cov=ioc_ce_security_detections --cov-report=term-missing` (the new modules `grpc_server.py`, `notification.py`, `registration.py` and the changed lines must reach ≥ 80% line coverage, TESTING.md Gate 2), `uv run ruff check`, `uv run mypy`, `python scripts/generate_proto.py --check`, and the security checks of TESTING.md Gate 6 (`pip-audit` on the updated lockfile, and `gitleaks` or the repo's equivalent over the diff, which must show no secrets); all must pass
- [x] T040 Run the callback burst test (`SVC/tests/integration/test_callback_burst.py`) and confirm 100 events/s sustained is unchanged (SC-006)
- [x] T041 Walk through `specs/007-cfn-ce-integration/quickstart.md` against a fake CFN and a real container; confirm second start takes the PATCH path (SC-001)

---

## Dependencies & Execution Order

- Phase 1 → Phase 2 → stories. T005 needs T002–T004. T008 needs T007; T010 needs T009; T011 is independent of both.
- US1 (T012–T022; the tests T014 and T015 are written first against the planned `CeIdentity` and `ce_identity` interface and fail on import until T016 and T017 land, and T019–T022 follow T016 and T017 because they use them), US2 (T023–T026) and US3 (T027–T032) depend only on Phase 2 and can run in parallel; T017, T020, T022 and T026 all edit `main.py` and T032 edits `routes.py`, so apply the `main.py` tasks one after another in that order.
- Polish after the stories it documents (T033–T038 may start once US1–US3 interfaces are fixed).

## Parallel Examples

- Phase 1: T003 and T004 together.
- Phase 2: T006, T007, T009 together, then T008, T010, T011.
- Per story: all test tasks of the story together (US1: T012+T013+T014+T015; US2: T023+T024; US3: T027+T028+T029).

## Implementation Strategy

- **MVP**: Phases 1–2 plus US1 (registration) — the CE becomes visible in CFN.
- **Increment 2**: US2 — enforcement calls work (registration points at a live service).
- **Increment 3**: US3 — notifications.
- Run the full suite at each checkpoint; commit per story using Conventional Commits.
