# Data Model

- **SpanSessionCache**: `OrderedDict[span_id → session_id]`, max entries `span_session_cache_size`; `get` moves to end, `put` evicts oldest; only successful lookups are put. Single loop, no awaits inside methods.
- **OutputSignals**: `dict[session_id → asyncio.Event]` with a waiter count; `wait(session_id)` registers, `notify(session_id)` sets and drops the event, entries removed when the last waiter leaves. Size ≤ sessions with waiting requests.
- **Disposition** (result of `DispositionService.decide`): `decision: allow|deny`, `reason` (closed set below), `session_id | None`, `verdict | None`, `waited_seconds`.
- **Reasons**: `configured_block`, `protocol_not_llm`, `no_session`, `no_ce_id`, `store_unavailable`, `no_round_yet`, `no_output_expected`, `agent_not_found`, `unknown_verdict`, `verdict_benign`, `verdict_suspicious`, `verdict_malicious`, `not_configured`.
- **Read-only inputs**: `output` item (`belief-rogue-detector-result/v6`: `agents[].index`, `agents[].verdict ∈ benign|suspicious|malicious`); `Session.events` (agent order via `mapping`).
- **Always-block list**: field `always_block_agents` (`AgentIdList`: ≤ 1 000 unique trimmed non-empty strings of ≤ 256 characters; default empty). Sources, highest first: the application's `config` item (copied at session start) → stored `default` → `IOCCE_ALWAYS_BLOCK_AGENTS` → built-in empty. Held per session as `SessionLimits.always_block_agents: frozenset[str]` (fixed for the session); server-wide value used before limits exist. `ServerConfig` and `ApplicationConfig` each gain the field; `APPLICATION_FIELDS = SERVER_FIELDS[:8]`; `SESSION_FIELDS` gains it.
- Config: `span_session_cache_size: int = 10000` (`IOCCE_SPAN_SESSION_CACHE_SIZE`, ≥ 1), documented in `docs/configuration/index.md`.
