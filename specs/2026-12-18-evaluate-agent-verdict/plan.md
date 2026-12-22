# Implementation Plan: Evaluate decisions from the detector's per-agent verdict

**Branch**: `feat/2026-12-18-evaluate-agent-verdict` | **Date**: 2026-12-18 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/2026-12-18-evaluate-agent-verdict/spec.md`

## Summary

`CognitionEngineServicer.Evaluate` stops returning the configured fixed decision. For an LLM request it finds the session (request id, else a bounded LRU span-to-session cache filled from SCOPE `GET /api/v1/realtime/spans/{span_id}/events`), applies the session's always-block list (a per-application tunable copied into the session when it starts: a listed agent is denied at once), otherwise reads the session's `ioc.ce.radar.output` item, maps the requesting agent to its `agents[]` entry and answers DENY for `malicious`, ALLOW for `benign`/`suspicious`. Non-LLM requests, sessions with no completed round, and every lookup failure answer ALLOW. When a round has completed but no output exists, the RPC awaits a per-session signal (set by the detection service after it writes the output) instead of replying; because `grpc.aio` handlers are coroutines on the app's event loop, a waiting request blocks nothing. The new tunable `always_block_agents` (env `IOCCE_ALWAYS_BLOCK_AGENTS`, default empty) joins the stored configuration (`default` and per-application items) and the per-session settings. Details: [research.md](research.md), [data-model.md](data-model.md), [contracts/evaluate.md](contracts/evaluate.md).

## Technical Context

**Language/Version**: Python 3.13
**Primary Dependencies**: grpcio (`grpc.aio`), httpx, `ioc-scope-client` 0.2.0 (already has `get_span_session_events_api_v1_realtime_spans_span_id_events_get`, response `RealtimeEventPage`), prometheus-client, pydantic-settings. Nothing new.
**Storage**: N/A new persistence. Reads the existing `ioc.ce.radar.output` store item; the span cache and waiters are in memory. No `db-migration.md`.
**Testing**: pytest, pytest-asyncio, `httpx.MockTransport` through `tests/fake_scope.py`, existing `tests/unit/test_grpc_servicer.py` style, an integration test over a real `grpc.aio` server
**Target Platform**: Linux container; developed on macOS
**Project Type**: web-service (single project, `ioc-radar/`)
**Performance Goals**: non-LLM and first-round requests answer immediately; an unrelated request answers < 1 s with 100 requests waiting (SC-006); a waiter answers < 1 s after the output is stored (SC-007); `/health`, `/metrics`, `/callback` unchanged
**Constraints**: all work on the one asyncio loop (no new threads); every SCOPE call under `IOCCE_CHECK_TIMEOUT_SECONDS`; failure reasons are status codes or class names; no intent/response/event content logged or in metrics; bounded labels; one instance; no new credentials
**Scale/Scope**: span cache default 10 000 entries; waiters bounded by open gRPC calls (one `asyncio.Event` per waiting session, not per request)

## Constitution Check

| Principle | Status |
|-----------|--------|
| I Spec as source of truth | Pass: spec ratified with its clarification; CLAUDE.md constraints to be amended (see Documentation) |
| III Test-first | Pass: tasks put tests before code; acceptance scenarios become tests |
| IV Documentation | Pass: `docs/configuration/index.md`, integration docs and CLAUDE.md updated |
| V Security | Pass: no content logged, no credentials, ids via `%r`; allow-on-failure never denies on missing data |
| VI Simplicity | Pass: reuses `ScopeApi`, `read_item`, `SessionStore`, `build_input`, the `MasIdCache` LRU pattern; one new module; no new dependency |

Re-check after design: still passes; no Complexity Tracking entries.

## Project Structure

### Documentation (this feature)

```text
specs/2026-12-18-evaluate-agent-verdict/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/evaluate.md
├── checklists/requirements.md
└── tasks.md             # /speckit.tasks
```

### Source Code (repository root)

```text
ioc-radar/
├── src/ioc_radar/
│   ├── disposition.py        # NEW: SpanSessionCache, OutputSignals, DispositionService (decide)
│   ├── grpc_server.py        # Evaluate delegates to DispositionService; GrpcServer takes it
│   ├── scope_api.py          # + get_span_events(span_id)
│   ├── sessions.py           # + resolve_id(request_session_id); SessionLimits.always_block_agents
│   ├── session_settings.py   # SESSION_FIELDS + always_block_agents copied into the session's limits
│   ├── store_config.py       # always_block_agents in ServerConfig/ApplicationConfig; APPLICATION_FIELDS becomes the first eight
│   ├── detection/mapping.py  # + agent_names(events): ordered agent names (position = agents[].index)
│   ├── detection/service.py  # signal OutputSignals after the output write
│   ├── config.py             # + span_session_cache_size, always_block_agents (comma-separated env, shared annotated type); evaluate_decision retired
│   ├── metrics.py            # evaluation outcome/wait/span-lookup metrics
│   └── main.py               # wire DispositionService into GrpcServer and the detection service
├── tests/unit/               # test_span_session_cache.py, test_disposition.py, extended test_grpc_servicer.py, test_scope_api.py, test_sessions.py, test_mapping.py
├── tests/integration/        # test_evaluate_disposition.py (real grpc.aio server, fake SCOPE)
docs/configuration/index.md, docs/integration/…   # settings (server and application tables), behaviour
.env.example                                        # commented IOCCE_ALWAYS_BLOCK_AGENTS and IOCCE_SPAN_SESSION_CACHE_SIZE
CLAUDE.md                     # CFN integration line: Evaluate no longer fixed
```

**Structure Decision**: single service project; one new module keeps the decision logic testable without gRPC, and `grpc_server.py` stays a thin transport.

## Decision flow (the `Evaluate` handler)

1. `protocol != LLM` → ALLOW `protocol_not_llm` (no lookups).
2. Session: `request.session_id`, else span cache, else SCOPE span events (cache on success only). Resolve to the store key (`SessionStore.resolve_id`).
3. Always-block: the list of the session (`Session.limits.always_block_agents`), or the server-wide list while the session has no limits yet or is unknown (also when step 2 found no session): `source_agent_id` in it → DENY `configured_block`, no store read, no wait. Then no session → ALLOW `no_session`; no CE id → ALLOW `no_ce_id`.
4. Read `output` (`store.read_item`). Read failure → ALLOW `store_unavailable`.
5. Found → verdict of the agent → DENY `malicious` / ALLOW `benign|suspicious|agent_not_found|unknown_verdict`.
6. Not found: no completed round (`build_input(...)` empty, or unknown session) → ALLOW `no_round_yet`; session has `events_dropped` → ALLOW `no_output_expected`; otherwise wait on `OutputSignals` (one store re-read per session per `check_interval_seconds`, started by the session's first waiter) and go to 5. Caller cancellation ends the wait.

## Open points for implementation to verify

- Agent name → `agents[].index`: the output carries only `index`; the order of agents in the collected events (`mapping._agent_turns`) defines it. The request's `source_agent_id` (e.g. `agent-1`) must equal that agent name. Verify against a recorded session in the tests; if SCOPE spells the name differently, the fix is in `agent_names` only.
- A blocked agent on a span-only request needs the session first, so it costs one span lookup (once; then cached). With no session found the server-wide list applies.
- Limits are chosen by the checker after the session's first page; a request before that sees the server-wide list. Existing per-application items lack the field and take the server value (the resolver's existing rule); the registrar adds it to new items and `default` is completed when only fields are missing.
- The request's `session_id` may be the plain SDK id while the store key is the event session id prefixed with `<service_name>_` (see `mas_id.plain_session_id`); `resolve_id` handles both.
