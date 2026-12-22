---

description: "Task list for Evaluate decisions from the detector's per-agent verdict"
---

# Tasks: Evaluate decisions from the detector's per-agent verdict

**Input**: Design documents from `/specs/2026-12-18-evaluate-agent-verdict/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/evaluate.md, quickstart.md

**Tests**: Included. The constitution requires test-first quality gates: each test task comes before the code it covers and must fail first.

**Organization**: By user story (US1 deny/allow from the verdict, US2 span-to-session, US3 wait for the detector, US4 always-block list).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: different files, no dependency on an incomplete task
- Paths: `SVC` = `ioc-radar`, `PKG` = `ioc-radar/src/ioc_radar`, `TESTS` = `ioc-radar/tests`
- Every new or changed `.py`, `.sh`, `.yml` file keeps the two license-header lines (`scripts/bash/check-license-headers.sh`)
- Never log or put in metrics intent, task, delegation, response text, event content or the always-block list's contents

## Phase 1: Setup

- [x] T001 Read `PKG/grpc_server.py`, `PKG/checker.py`, `PKG/session_settings.py`, `PKG/store_config.py`, `PKG/detection/mapping.py` and `TESTS/unit/test_grpc_servicer.py` once to match their style; no file changes
- [x] T001a Gate before any Phase 3 work: confirm on a recorded debate session (fixtures under `TESTS/fixtures`, or `mad-debate` output) that the fabric's `source_agent_id` equals a name from `agent_names`, and that the request's `session_id` matches the store key or its plain form; record the result in `research.md` R3 and R6. If it fails, stop and adjust `agent_names`/`resolve_id` and `plan.md` before T015.

---

## Phase 2: Foundational (blocks every user story)

- [x] T002 [P] Tests in `TESTS/unit/test_scope_api.py`: `ScopeApi.get_span_events(span_id)` calls `GET api/v1/realtime/spans/{span_id}/events?limit=1` (span id percent-encoded), returns a `RealtimeEventPage`, raises `ScopeStatusError` for a non-200 (status checked before the body is read) and `ScopeStatusError(200)` for an unparsable body or a page without a string `session_id`; extend `TESTS/fake_scope.py` with a span-events route
- [x] T003 Add `ScopeApi.get_span_events(span_id, *, limit=1)` to `PKG/scope_api.py` (same pattern as `get_session_events`; make T002 pass)
- [x] T004 [P] Tests in `TESTS/unit/test_sessions.py`: `SessionStore.resolve_id(request_session_id)` returns the id itself when known, else the one known session whose id ends with `_<request id>`, else the given id; ambiguity (two suffix matches) returns the given id
- [x] T005 Add `SessionStore.resolve_id` to `PKG/sessions.py` (make T004 pass)
- [x] T006 [P] Tests in `TESTS/unit/test_mapping.py`: new `agent_names(session_id, events)` returns agent names in the order `build_input` assigns `agents[].index` (position = index) and is empty without turns
- [x] T007 Add `agent_names` to `PKG/detection/mapping.py`, reusing `_agent_turns` so the order can never differ from `build_input` (make T006 pass)
- [x] T008 [P] Tests in `TESTS/unit/test_config.py` (new `TESTS/unit/test_config_disposition.py` if clearer): `span_session_cache_size` defaults 10000, `IOCCE_SPAN_SESSION_CACHE_SIZE` ≥ 1 enforced; `IOCCE_EVALUATE_DECISION` is still accepted but ignored, with the one-time notice naming the setting never its value A test sets `IOCCE_EVALUATE_DECISION=deny` and checks that `Evaluate` does not deny because of it.
- [x] T009 Add `span_session_cache_size` to `PKG/config.py`; remove `evaluate_decision` from `Settings`; add `IOCCE_EVALUATE_DECISION` to the retired-settings notice in `PKG/main.py` (env or `.env` value is only warned about, naming the setting, never an error; make T008 pass)
- [x] T010 [P] Tests in `TESTS/unit/test_metrics.py`: counter `evaluate_decisions_total{outcome}` is kept; new `evaluation_reasons_total{reason}` (reasons are the closed list in `data-model.md`, anything else is not a label value), gauge `evaluations_waiting`, histogram `evaluation_wait_seconds`, counter `span_lookups_total{result=hit|miss_ok|miss_failed}`
- [x] T011 Add those metrics and recorders to `PKG/metrics.py` (make T010 pass)
- [x] T012 [P] Tests in `TESTS/unit/test_disposition_signals.py`: `OutputSignals.wait` blocks until `notify` for the same session id, other sessions are unaffected, many waiters on one session all wake, a cancelled waiter is removed and the entry is dropped when the last waiter leaves, `notify` with no waiter is a no-op
- [x] T013 [P] Tests in `TESTS/unit/test_span_session_cache.py`: `SpanSessionCache` is least-recently-used (get refreshes, put evicts the oldest at `max`), size bound holds under many puts, `get` of an unknown span returns None
- [x] T014 Create `PKG/disposition.py` with `OutputSignals` and `SpanSessionCache` (single loop, no awaits inside methods; make T012 and T013 pass) and the closed `Reason` list and `Disposition` result from `data-model.md`

**Checkpoint**: building blocks exist; no behaviour has changed yet.

---

## Phase 3: User Story 1 - Block an agent the detector judged malicious (P1) 🎯 MVP

**Goal**: an LLM request is answered from the stored detector output: deny malicious, allow benign/suspicious/absent/unknown; non-LLM and first-round requests allow at once; failures allow.

**Independent Test**: store an output with a malicious, a suspicious and a benign agent, send LLM requests naming the session and each agent (and one MCP request): deny, allow, allow, allow.

### Tests for User Story 1

- [x] T015 [P] [US1] Tests in `TESTS/unit/test_disposition.py` (fake `ScopeApi` over `tests/fake_scope.py`, a `SessionStore` with events, a fixed CE id): malicious → deny `verdict_malicious`; benign / suspicious → allow; agent name absent from `agent_names` or `index` absent from `agents[]` → allow `agent_not_found`; unknown or missing verdict string → allow `unknown_verdict`; `protocol` not LLM (A2A, MCP, UNSPECIFIED, a value 99) → allow `protocol_not_llm` with zero SCOPE requests; no session id and no span → allow `no_session`; no CE id → allow `no_ce_id`; store read failure (HTTP 500, timeout) → allow `store_unavailable`; session unknown to the store or no completed round (`build_input` empty or `MappingError`) → allow `no_round_yet`; a newer output replaces an older one on the next request; a request session id without the `<service_name>_` prefix resolves through `resolve_id` An output from round 1 is used while a round 2 exists and is not yet judged (no wait).
- [x] T016 [P] [US1] Tests in `TESTS/unit/test_grpc_servicer.py`: replace the fixed-decision tests; `Evaluate` echoes `trace_id`, sets `timestamp`, `reason` = `"<DECISION>: <code>"`, `details` `{schema: "ioc-radar.v1", reason, verdict?}`; with no `DispositionService` wired answers allow `not_configured`; metrics counters increment; the log line never contains the request's intent, task, delegation or response text (keep the existing MARKER test); an unexpected exception still aborts `INTERNAL`

### Implementation for User Story 1

- [x] T017 [US1] Implement `DispositionService.decide(request)` in `PKG/disposition.py` for steps 1, 2 (request session id only), 4 and 5 of the plan's decision flow, plus the no-round check of step 6 (`build_input` with `session_ended` from the session state); reads go through `store.read_item(..., "output")`; `source_agent_id` → position in `agent_names` → `agents[]` entry with that `index`; every failure is an allow with a reason that holds status codes or class names only (make T015 pass) `session.events_dropped` → allow `no_output_expected` without waiting.
- [x] T018 [US1] Change `CognitionEngineServicer` and `GrpcServer` in `PKG/grpc_server.py` to take an optional `DispositionService`, delegate `Evaluate` to it, build the response and record the metrics; remove the `evaluate_decision` use; keep the existing request log (make T016 pass)
- [x] T019 [US1] Wire it in `PKG/main.py`: build `DispositionService` from the settings, the checker's `ScopeApi` client and `SessionStore`, `app.state.ce_id_provider` and the metrics, pass it to `GrpcServer`
- [x] T020 [P] [US1] Integration test `TESTS/integration/test_evaluate_disposition.py` (real `grpc.aio` server on an ephemeral port, fake SCOPE): the Independent Test above through a real client, quickstart steps 1–3

**Checkpoint**: verdict-driven Evaluate works for requests that carry a session id.

---

## Phase 4: User Story 2 - Work out the session from the span (P1)

**Goal**: a request without a session id is resolved through SCOPE and cached.

**Independent Test**: two requests with the same span and no session: one SCOPE span request, both answered from the same session's output.

- [x] T021 [P] [US2] Tests in `TESTS/unit/test_disposition.py`: a session id on the request means no span lookup; unknown span → one `GET .../spans/{id}/events?limit=1`, session from `RealtimeEventPage.session_id`, pairing cached; second request for the span → no SCOPE call (`span_lookups_total{result="hit"}`); the cache evicts the least recently used pairing at `span_session_cache_size`; SCOPE 404/500/timeout/connection error/unparsable body/empty events → allow `no_session`, nothing cached (next request asks again), failure reasons are status codes or class names; the lookup runs under `check_timeout_seconds`
- [x] T022 [US2] Implement the span lookup in `DispositionService` (cache first, then `ScopeApi.get_span_events` under `asyncio.timeout`, put only on success, record `span_lookups_total`; make T021 pass)
- [x] T023 [P] [US2] Extend `TESTS/integration/test_evaluate_disposition.py`: two span-only requests over the real server make exactly one span request to the fake SCOPE

**Checkpoint**: both stories work without waiting.

---

## Phase 5: User Story 3 - Hold the answer until the detector has judged a finished round (P2)

**Goal**: a finished round with no output holds the reply, never blocks anything else.

**Independent Test**: finish a round, leave the output unwritten, send a request (no reply); an unrelated request answers at once; write the output and the first request answers from it.

- [x] T024 [P] [US3] Tests in `TESTS/unit/test_disposition.py`: round complete + no output → the call does not return until `OutputSignals.notify`, then answers from the stored verdict; a second request for another session answers while the first waits; 100 waiters on one session all answer within 1 s of the notify; no signal but the output appears → answered by the re-read after `check_interval_seconds` (injected sleep); a cancelled call frees its waiter; read failures while waiting keep waiting (the allow-on-failure rule applies only to the first read); `evaluations_waiting` rises and falls and `evaluation_wait_seconds` records the wait A session with `events_dropped` answers allow `no_output_expected` and never registers a waiter; 100 waiters on one session cause one store read per interval, not 100; live signals and waiters are bounded by waiting sessions and calls and return to zero afterwards.
- [x] T025 [US3] Implement step 6 wait in `DispositionService` (`OutputSignals.wait`; the session's first waiter starts one re-read loop every `check_interval_seconds` that notifies the session's signal when the output appears and ends with the last waiter; register the signal before the read so a notify cannot be lost; `try/finally` for the gauge and the waiter; make T024 pass)
- [x] T026 [P] [US3] Tests in `TESTS/unit/test_detection_service.py`: `DetectionService` calls the injected `OutputSignals.notify(session_id)` after the `output` write succeeded and not when it failed; a service built without signals still works
- [x] T027 [US3] Add the optional signals argument to `DetectionService` in `PKG/detection/service.py` and notify after the `STORE_KEY` write; share one `OutputSignals` between it and `DispositionService` in `PKG/main.py` (make T026 pass)
- [x] T028 [P] [US3] Integration tests in `TESTS/integration/test_evaluate_disposition.py`: the Independent Test above through a real client, a client deadline ends a waiting call without leaking, `/health` and `/metrics` answer < 1 s while 100 calls wait (SC-006) A collection round (`ScopeChecker.run_round`) still completes while 100 calls wait.

**Checkpoint**: all P1/P2 behaviour done.

---

## Phase 6: User Story 4 - Always block chosen agents (P3)

**Goal**: a per-application list, copied into each session when it starts, denies listed agents on LLM requests.

**Independent Test**: start a session with `agent-1` in the list, verdict benign: LLM request denied `configured_block`; MCP request allowed; another agent allowed; empty list changes nothing.

- [x] T029 [P] [US4] Tests in `TESTS/unit/test_config_disposition.py`: `always_block_agents` defaults to empty; `IOCCE_ALWAYS_BLOCK_AGENTS=agent-1, agent-2` and a JSON array both parse; whitespace trimmed, empties and duplicates dropped; an entry over 256 characters or more than 1 000 entries rejected without echoing values; the shared annotated type `AgentIdList` is the one the stored models use
- [x] T030 [US4] Add `AgentIdList` and `always_block_agents` (`NoDecode` plus a before-validator, as in research R10) to `PKG/config.py` (make T029 pass)
- [x] T031 [P] [US4] Tests in `TESTS/unit/test_store_config_models.py`, `test_store_config_registrar.py`, `test_store_config_merge.py`: `always_block_agents` is in `ServerConfig` and `ApplicationConfig`; `APPLICATION_FIELDS` is the first eight of `SERVER_FIELDS` (update the `SEVEN` constants to eight); the stored `default` outranks the environment value; a new application item is created from `default`; an unusable stored list is `invalid` for that field only; a JSON list is accepted by `parse_stored` (the R10 verification)
- [x] T032 [US4] Add the field to `SERVER_FIELDS` at index 7, to `ServerConfig` and `ApplicationConfig`, and make `APPLICATION_FIELDS = SERVER_FIELDS[:8]` in `PKG/store_config.py` (make T031 pass); check `scripts/docs/check-config-reference.py` and `scripts/bash/test-check-config-reference.sh` still pass
- [x] T033 [P] [US4] Tests in `TESTS/unit/test_session_settings.py` and `TESTS/unit/test_sessions.py`: `SESSION_FIELDS` includes the field; the session's limits carry `always_block_agents` as a frozenset; item value used if usable, else the server value, per field; fixed for the session (a later item change does not alter it); an item without the field takes the server list with no complaint; `set_limits` stores it
- [x] T034 [US4] Add `always_block_agents` to `SessionLimits` in `PKG/sessions.py` and to `SESSION_FIELDS` / `_done` in `PKG/session_settings.py` (make T033 pass; update the existing `set(SESSION_FIELDS) == set(SERVER)` test)
- [x] T035 [P] [US4] Tests in `TESTS/unit/test_disposition.py`: LLM request for a listed agent → deny `configured_block` with zero store reads and no wait, whatever the verdict and round state; non-LLM request for it → allow; session limits unset or session unknown → the server-wide list applies; the session's own list wins over the server's; empty list → no effect; span-only request resolves the session first (one lookup), then blocks; no session found → server-wide list still applies before `no_session`; the log line names the source agent id with `%r` and nothing else about the list
- [x] T036 [US4] Implement plan step 3 in `DispositionService.decide` (after session resolution, before `no_session`/`no_ce_id` and the store read; make T035 pass)
- [x] T037 [P] [US4] Integration test in `TESTS/integration/test_evaluate_disposition.py`: quickstart step 4 (a session started with `agent-1` in its application's item; a running session keeps its list when the item changes)

**Checkpoint**: all four stories work.

---

## Phase 7: Polish & cross-cutting

- [x] T038 [P] Update `docs/configuration/index.md`: add `IOCCE_SPAN_SESSION_CACHE_SIZE`; add `always_block_agents` / `IOCCE_ALWAYS_BLOCK_AGENTS` to the stored-tunable tables (server and application); remove `IOCCE_EVALUATE_DECISION` and list it as retired; run `make ci-docs` (the check compares this page with `Settings`)
- [x] T039 [P] Update `docs/integration/grpc.md` (decision table from `contracts/evaluate.md`, the wait, allow-on-failure, the always-block list and that edits apply to new sessions only), `docs/operations/health-and-metrics.md` (new metrics), `mad-debate/README.md` line 106 (RADAR no longer allows every call)
- [x] T040 [P] Update `SVC/docker-compose.yml`: drop `IOCCE_EVALUATE_DECISION`, pass `IOCCE_SPAN_SESSION_CACHE_SIZE` and `IOCCE_ALWAYS_BLOCK_AGENTS` with empty/default values; add commented entries to `.env.example`; regenerate `tests/golden/stack-config.proxy-off.yaml` with the repository's golden-refresh command and review the diff (only those three env lines)
- [x] T041 Update `CLAUDE.md` outside the SPECKIT markers: the CFN-integration constraint (Evaluate is verdict-driven, protocol LLM only, allow on any failure, `IOCCE_EVALUATE_DECISION` retired), the stored-configuration line (`always_block_agents` is the eighth application field, in `default` and per-application items, copied per session), the endpoints line unchanged
- [x] T042 [P] Update `specs/2026-12-18-evaluate-agent-verdict/quickstart.md` for any step that changed during implementation (skip when none did)
- [x] T043 Run `cd ioc-radar && uv run pytest -q`, the ruff/mypy targets of `make ci`, `scripts/bash/check-license-headers.sh`, `make ci-docs`; then follow `quickstart.md` against `make stack-up` with a real debate when the stack is available; fix findings; do not commit unless asked

---

## Dependencies & Execution Order

- Phase 1 → Phase 2 (blocks all) → US1 → US2 → US3; US4 depends on Phase 2 and on US1's `DispositionService` (T036) but its config work (T029–T034) is independent of US1–US3 and can start after T009
- US2 builds on T017; US3 builds on T017 and T014; US4's decision step (T036) builds on T017/T022
- Polish after the stories it documents; T041 and T038 after T030–T034
- Within a story: tests first and failing, then implementation

## Parallel Opportunities

- Phase 2: T002/T004/T006/T008/T010/T012/T013 are different files; their implementations T003/T005/T007/T009/T011/T014 follow each test
- After T009: the US4 config chain (T029–T034) runs in parallel with US1–US3
- Polish: T038, T039, T040 in parallel

## Implementation Strategy

- MVP = Phase 2 + US1 (verdict-driven answers for requests that carry a session id); then US2 (span lookups), US3 (waiting), US4 (debugging block list)
- Commit per completed story, Conventional Commits with DCO sign-off, branch `feat/2026-12-18-evaluate-agent-verdict`
