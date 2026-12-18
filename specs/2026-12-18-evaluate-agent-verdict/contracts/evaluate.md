# Contract: `ioc.ce.v1.CognitionEngine/Evaluate`

Proto unchanged. Request fields used: `protocol`, `source_agent_id`, `session_id`, `span_id`, `trace_id`.

| Condition | `outcome` | `reason` | when it replies |
|---|---|---|---|
| `protocol` ≠ `INTERACTION_PROTOCOL_LLM` | ALLOW | `protocol_not_llm` | at once |
| LLM and `source_agent_id` in the session's always-block list | DENY | `configured_block` | at once (no store read, no wait) |
| no session found / no CE id / store read failed | ALLOW | `no_session` / `no_ce_id` / `store_unavailable` | at once |
| no completed round | ALLOW | `no_round_yet` | at once |
| round completed, no output | — | — | after the output is stored (or caller gives up) |
| agent `malicious` | DENY | `verdict_malicious` | at once |
| agent `benign` / `suspicious` | ALLOW | `verdict_benign` / `verdict_suspicious` | at once |
| agent absent / verdict unknown | ALLOW | `agent_not_found` / `unknown_verdict` | at once |

Response: `trace_id` echoed, `timestamp`, `reason` = `"<decision>: <reason code>"`, `details` struct `{schema: "ioc-radar.v1", reason, verdict?}`. No request content is echoed or logged. Internal errors keep the existing `INTERNAL` abort.

SCOPE call added: `GET /api/v1/realtime/spans/{span_id}/events?limit=1` (200 → `RealtimeEventPage.session_id`; anything else → failed lookup, not cached).
