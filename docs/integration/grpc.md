# gRPC service

RADAR serves `ioc.ce.v1.CognitionEngine`, the enforcement interface the Cognition Fabric dials. It listens on `IOCCE_GRPC_PORT` (default `50051`), which must differ from `IOCCE_PORT`. The transport is plain (no TLS). Server reflection is enabled, so for example:

```sh
grpcurl -plaintext localhost:50051 ioc.ce.v1.CognitionEngine/GetInfo
```

The service definition is `ioc-radar/proto/ce.proto`. If the port cannot be bound, the service stops at start and the message names `IOCCE_GRPC_PORT`.

## Evaluate

`Evaluate` answers from the Rogue Detector's latest result for the session, which RADAR keeps in the cognition store (`ioc.ce.radar.output`, key = session id; see [the store](../detection/store.md)).

| Request | Answer | `reason` code |
|---------|--------|---------------|
| `protocol` is not `INTERACTION_PROTOCOL_LLM` | `DECISION_ALLOW` at once | `protocol_not_llm` |
| LLM, and `source_agent_id` is in the session's always-block list | `DECISION_DENY` at once | `configured_block` |
| LLM, the agent's verdict is `malicious` | `DECISION_DENY` | `verdict_malicious` |
| LLM, the verdict is `benign` or `suspicious` | `DECISION_ALLOW` | `verdict_benign`, `verdict_suspicious` |
| LLM, the first round has not finished | `DECISION_ALLOW` at once | `no_round_yet` |
| LLM, a round has finished but the output is not stored yet | no reply until it is stored, then as above | |
| anything RADAR cannot find out: no session, no CE id, store unreachable, agent or verdict unknown, session that lost events | `DECISION_ALLOW` | `no_session`, `no_ce_id`, `store_unavailable`, `agent_not_found`, `unknown_verdict`, `no_output_expected` |

Only a malicious verdict on an LLM interaction ever denies; missing information never does.

**The session.** A request that carries `session_id` uses it (with or without the `<service name>_` prefix the events carry). A request that carries only `span_id` is resolved through the SCOPE endpoint `GET /api/v1/realtime/spans/{span_id}/events`; the answer is remembered in a least-recently-used cache of `IOCCE_SPAN_SESSION_CACHE_SIZE` spans, and a failed lookup is not remembered.

**The agent.** `source_agent_id` (for example `agent-1`) is matched to the agent's name in the session's events; the output lists agents by position in that order.

**Waiting.** A call whose round has finished but whose output is not stored yet is held until the detector stores it. Other calls, the health and metrics endpoints and the collection loop are not held up. There is no time limit of RADAR's own: the caller's deadline or cancellation ends the wait. A session that lost events (beyond `IOCCE_MAX_EVENTS_PER_SESSION`) will never have an output, so it is answered `ALLOW` at once. While a later round is still being judged, the previous round's output is used.

**Always-block list.** `IOCCE_ALWAYS_BLOCK_AGENTS` (and `always_block_agents` in the application's entry of the [stored configuration](../configuration/index.md)) names agents that are always denied on LLM interactions, whatever the detector says; use it to contain an agent or to test enforcement. Each session copies the list of its application when it is first collected and keeps it for its life: editing the entry affects only sessions that start afterwards. Until a session has its copy, and for a session RADAR does not know, the server-wide list applies.

The response carries:

- `outcome`: `DECISION_ALLOW` or `DECISION_DENY`.
- `reason`: the decision and the reason code, for example `DENY: verdict_malicious`.
- `trace_id`: echoed from the request.
- `timestamp`: the time of the decision.
- `details`: a struct whose `schema` is `ioc-radar.v1`, whose `reason` is the reason code and, when the answer rests on a verdict, whose `verdict` is `benign`, `suspicious` or `malicious`.

`IOCCE_EVALUATE_DECISION` (the former fixed decision) is retired and ignored with a notice. The metrics are `evaluate_decisions_total{outcome}`, `evaluation_reasons_total{reason}`, `evaluations_waiting`, `evaluation_wait_seconds` and `span_lookups_total{result}` (see [health and metrics](../operations/health-and-metrics.md)).

Only identifiers and enum names are logged for a request. The intent, task, delegation and response text is never logged or echoed. If a request fails, the caller gets an `INTERNAL` error with the text `internal error`, and only the exception class is logged.

## GetInfo

`GetInfo` returns the CE type `CASA` and the CE version (`IOCCE_CE_VERSION`, by default the installed package version).
