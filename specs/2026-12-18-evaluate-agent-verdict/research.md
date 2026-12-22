# Research

## R1 Where the answer comes from
**Decision**: read `ioc.ce.radar.output`, key = session id, through `store.read_item` with the CE id from `ce_id_provider`. **Rationale**: it is how the checker/frontend read per-session items; stale-but-present output is the latest verdict. **Alternatives**: keep the last result in memory in `DetectionService` (lost on restart, duplicates the store); query the detector directly (blocks).

## R2 Span → session
**Decision**: `ScopeApi.get_span_events(span_id, limit=1)` → `RealtimeEventPage.session_id`; LRU `OrderedDict` like `MasIdCache`, default 10 000 entries (`IOCCE_SPAN_SESSION_CACHE_SIZE`), failures not cached. The generated `get_span_session_events_api_v1_realtime_spans_span_id_events_get` shows the page carries `session_id`, so one event is enough. **Alternatives**: scan all events of the span (more data, no gain); share `MasIdCache` (different key and value).

## R3 Plain vs prefixed session id
Events use `<service_name>_<plain id>`; the store key is the event session id; the spans endpoint takes the plain id. **Decision**: `SessionStore.resolve_id` matches the request id exactly, else by the `_<id>` suffix among known sessions, else uses the id as given. Costs no SCOPE call.

## R4 "First round completed"
**Decision**: `build_input(session_id, events, session_ended=…)` non-empty, i.e. the detector's own rule (every participant has a turn and some agent has spoken twice; all rounds once ended). Unknown session, or `MappingError` → no round yet → ALLOW. **Alternative**: `session.detected_cursor` (only true after a run, so it cannot tell "waiting" from "nothing yet").

## R5 Waiting without blocking
**Decision**: `grpc.aio` handlers are coroutines on the app loop (the server is created in the lifespan), so `await` on an `asyncio.Event` per session id (`OutputSignals`) blocks only that call. `DetectionService` sets it after the `output` write succeeds. A re-read every `check_interval_seconds` covers a missed signal. No server-side timeout (spec); a cancelled call frees its slot (`finally`, event dropped when no waiter is left). **Alternatives**: thread pool (not needed); polling only (slower, more SCOPE load). The first waiter of a session starts one re-read loop for that session (every `check_interval_seconds`) that sets the session's signal when the output appears; later waiters only wait on the signal and the loop ends with the last waiter, so 100 waiters cost one read per interval.

## R6 Agent identity
**Decision**: position of the request's `source_agent_id` among `mapping` agent names → `agents[index]`. Not found → ALLOW. **Risk**: naming convention of the source id; see plan "Open points".

**T001a result (2026-12-18)**: the mad-debate agents are created with `@agent(name=AGENT_ID)` (`mad-debate/app/agent.py`) and `cf/mas.json` declares the same `agent_id` values (`agent-0` … `agent-5`), so the event's `data.agent.name`, which `agent_names` orders, equals the id the fabric sends as `source_agent_id`. The request's `session_id` form could not be confirmed offline: `resolve_id` accepts the stored id, the id without its `<service_name>_` prefix, and the unchanged id.

## R7 Fixed decision setting
**Decision**: `IOCCE_EVALUATE_DECISION` is retired: ignored with a one-time notice (pattern of `warn_retired_settings`). **Rationale**: spec FR-019 and YAGNI. When the service has no disposition service wired (gRPC only, tests) the handler answers ALLOW `not_configured`.

## R9 Where the always-block list lives
**Decision**: a stored tunable, field `always_block_agents`, setting `IOCCE_ALWAYS_BLOCK_AGENTS` (comma-separated, default empty). Added to `SERVER_FIELDS` at index 7 (before `mas_id_cache_size`, `state_cache_max_mib`) so `ServerConfig` (the `default` item, outranking the environment) and `ApplicationConfig` both hold it, and `APPLICATION_FIELDS` changes from `SERVER_FIELDS[:7]` to `[:8]`. `SESSION_FIELDS` gains it, and `SessionLimits.always_block_agents` (a `frozenset[str]`) carries the copy; fixed for the session's life (clarification). **Rationale**: this is exactly the existing path (`ApplicationConfigRegistrar` creates items from `default`, `SessionSettingsResolver` reads once per session), so no new store access, no live re-read, and edits to an application's item reach new sessions only. **Alternatives**: a separate namespace/item (new read path, more store traffic); re-reading per `Evaluate` (rejected by the clarification).

## R10 Type and env parsing
**Decision**: shared annotated type `AgentIdList` in `ioc_radar.config`: a list of non-empty strings, each at most 256 characters, at most 1 000 entries (bounded memory), whitespace trimmed, duplicates dropped. Env: pydantic-settings `NoDecode` plus a `mode="before"` validator splitting on commas (a JSON array is also accepted), so `IOCCE_ALWAYS_BLOCK_AGENTS=agent-1,agent-2` works like other settings. A stored value that fails the type is `invalid_value` for that field only (existing rule: other fields still apply, the server list is used for it). To verify in implementation: `parse_stored`/`TypeAdapter` accept a JSON list for the annotated type. **Alternative**: JSON-only env (unlike every other setting's plain value).

## R8 Metrics
Keep `evaluate_decisions_total{outcome}` (existing dashboards) and add `evaluation_reasons_total{reason}` (reasons are the closed list in `data-model.md`), the gauge `evaluations_waiting`, the histogram `evaluation_wait_seconds` and `span_lookups_total{result=hit|miss_ok|miss_failed}`. The blocked outcome uses reason `configured_block`; `session_settings_total` is unchanged (the list is not a label). The list's contents are never put in metrics; the Evaluate log names the source agent id with `%r`, as it does today.
