# gRPC service

RADAR serves `ioc.ce.v1.CognitionEngine`, the enforcement interface the Cognition Fabric dials. It listens on `IOCCE_GRPC_PORT` (default `50051`), which must differ from `IOCCE_PORT`. The transport is plain (no TLS). Server reflection is enabled, so for example:

```sh
grpcurl -plaintext localhost:50051 ioc.ce.v1.CognitionEngine/GetInfo
```

The service definition is `ioc-radar/proto/ce.proto`. If the port cannot be bound, the service stops at start and the message names `IOCCE_GRPC_PORT`.

## Evaluate

`Evaluate` answers from the Rogue Detector's latest result for the session, which RADAR keeps in the cognition store (`ioc.ce.radar.output`, key = session id; see [the store](../detection/store.md)). The decision is taken when the result is stored, not when `Evaluate` is called: RADAR adds to each entry of the detector's `agents[]` its `name` and its `disposition` (`"allow"` or `"deny"`; the detector leaves them at `""` and `"allow"`), and `Evaluate` only reads the entry whose `name` is the request's agent.

| Request | Answer | `reason` code |
|---------|--------|---------------|
| `protocol` is not `INTERACTION_PROTOCOL_LLM` | `DECISION_ALLOW` at once | `protocol_not_llm` |
| LLM, the agent's disposition is `deny` | `DECISION_DENY` | `disposition_deny` |
| LLM, the disposition is `allow` | `DECISION_ALLOW` | `disposition_allow` |
| LLM, the caller has finished fewer than two turns | `DECISION_ALLOW` at once | `no_round_yet` |
| LLM, the output has not judged the caller's last finished round yet | the call waits for that verdict, until the caller's deadline, then `DECISION_ALLOW` (see below) | `verdict_pending` |
| anything RADAR cannot find out: no session, no CE id, store unreachable, agent or disposition unknown (an output of an earlier version has none), session that lost events | `DECISION_ALLOW` | `no_session`, `no_ce_id`, `store_unavailable`, `agent_not_found`, `unknown_disposition`, `no_output_expected` |

Only an LLM interaction is ever denied; missing information never denies.

**The session.** A request that carries `session_id` uses it (with or without the `<service name>_` prefix the events carry). A request that carries only `span_id` is resolved through the SCOPE endpoint `GET /api/v1/realtime/spans/{span_id}/events`; the answer is remembered in a least-recently-used cache of `IOCCE_SPAN_SESSION_CACHE_SIZE` spans, and a failed lookup is not remembered. SCOPE indexes a span a moment after its call starts, so a span SCOPE does not know yet is asked again every 0.25 s, up to 40 times, before the answer is `no_session`.

**The rule.** When RADAR stores a result, an agent is denied if its verdict is in the session's `block_verdicts` or its name is in the session's always-block list. `block_verdicts` is `enforcement.block_verdicts` of the application's entry of the [stored configuration](../configuration/index.md), else of `default`, else `["malicious"]` (the detection UI's "Blocking rules" write it). Each session reads its rule when it is first collected and keeps it for its life: an edit affects only sessions that start afterwards. Until a session has its rule, and for a session RADAR does not know, the server-wide list and `["malicious"]` apply.

**The agent.** `source_agent_id` (for example `agent-1`) is the agent's name in the session's events, as in `agents[].name`.

**Waiting.** The caller is in the round after the turns it has finished (`K`), so an LLM call needs the verdict of round `K`: it is answered from the stored output when `decision.round` of the output is at least `K`, and held until the detector stores such an output otherwise. `K` is counted over the session's events as SCOPE has them when the call arrives, not over RADAR's copy, which can be one check interval behind. A call with `K` below 2 is not held: the detector judges round 1 only once some agent has spoken twice, so holding round 2 would hold every agent. The wait ends at the caller's gRPC deadline minus 2 s, with `ALLOW` and the reason `verdict_pending`. CFN gives each call `CE_ENFORCEMENT_TIMEOUT_SECONDS` (30 s by default, 300 s in this deployment), and the proxy's `CF_ENFORCEMENT_TIMEOUT` must be longer (`mad-debate/proxy/envoy.env`); the proxy derives its other limits from it. Other calls, the health and metrics endpoints and the collection loop are not held up. A session that lost events (beyond `IOCCE_MAX_EVENTS_PER_SESSION`) will never have an output, so it is answered `ALLOW` at once. `IOCCE_CHECK_INTERVAL_SECONDS` sets how soon a finished round starts its detector run; set it low (for example 2) when calls are held.

**Always-block list.** `IOCCE_ALWAYS_BLOCK_AGENTS` (and `always_block_agents` in the application's entry) names agents that are always denied on LLM interactions, whatever the detector says; use it to contain an agent or to test enforcement.

The response carries:

- `outcome`: `DECISION_ALLOW` or `DECISION_DENY`.
- `reason`: the decision and the reason code, for example `DENY: disposition_deny`.
- `trace_id`: echoed from the request.
- `timestamp`: the time of the decision.
- `details`: a struct whose `schema` is `ioc-radar.v1` and whose `reason` is the reason code.

The metrics are `evaluate_decisions_total{outcome}`, `evaluation_reasons_total{reason}`, `evaluations_waiting`, `evaluation_wait_seconds` and `span_lookups_total{result}` (see [health and metrics](../operations/health-and-metrics.md)).

Only identifiers and enum names are logged for a request. The intent, task, delegation and response text is never logged or echoed. If a request fails, the caller gets an `INTERNAL` error with the text `internal error`, and only the exception class is logged.

## GetInfo

`GetInfo` returns the CE type `CASA` and the CE version (`IOCCE_CE_VERSION`, by default the installed package version).
