# Data Model: Event Exporter Callback

Nothing is persisted. These are the in-flight shapes and the in-memory counters.

## Realtime Client Event (input)

Defined by `ioc-scaling-oxp/event-exporter/internal/otlp/realtime-client-event.schema.json`, which is the source of truth and is not duplicated here. Summary of the envelope:

| Field | Required | Notes |
|-------|----------|-------|
| `type` | yes | One of the schema's event types (session, node, edge, LLM, tool, A2A/SLIM/MCP message, and the definition types `a2a.agent_card`, `mcp.tools.discovered`, `mcp.tools.published`) |
| `time` | yes | RFC 3339 date-time |
| `session.id`, `session.sequence` | yes | Non-empty id and sequence ≥ 1, except definition events, which may be empty and 0 |
| `source.service_name` | yes | Non-empty; version and instrumentation scope optional |
| `correlation` | yes | Optional `trace_id` (32 hex), `span_id` (16 hex), call, message, fork and parent ids |
| `data` | yes | Object whose shape depends on `type`. `input` and `output` are free-form. |
| `event_id` | no | Producer-supplied id |

No unknown fields are allowed at the envelope or in the typed `data` sections.

Note: the spec's list of supported types names the session, node, edge, LLM, tool and message events. The schema also defines the three definition events, and the service accepts them because FR-003/FR-004 make the schema authoritative.

## Delivery Outcome (response)

| Outcome | HTTP status | Body | Counter |
|---------|-------------|------|---------|
| Accepted | 200 | `{"status":"accepted"}` | `callback_events_total{type}` |
| Wrong media type | 415 | error | `callback_rejected_total{reason="unsupported_media_type"}` |
| Too large | 413 | error | `callback_rejected_total{reason="payload_too_large"}` |
| Not JSON, empty, or not an object | 400 | error | `callback_rejected_total{reason="invalid_json"}` |
| Schema violation | 422 | error with `errors[]` | `callback_rejected_total{reason="schema_violation"}` |
| Wrong method | 405 + `Allow: POST` | framework default | not counted |

Error body: `{"status":"rejected","reason":"<reason>","errors":[{"path":"/data/tool","keyword":"required","detail":"missing required property 'name'"}]}`. `errors` has at most 10 items. `detail` is derived from schema-side values only and never contains submitted values (research R2).

## Settings added

| Setting | Default | Validation |
|---------|---------|------------|
| `IOCCE_EVENT_SCHEMA_PATH` | `../ioc-scaling-oxp/event-exporter/internal/otlp/realtime-client-event.schema.json` | File must load and be a valid 2020-12 schema, else exit 2 |
| `IOCCE_CALLBACK_PATH` | `/callback` | Must start with `/`, must not collide with `/health` or `/metrics` |
| `IOCCE_MAX_BODY_BYTES` | `1048576` | Integer > 0 |
| `IOCCE_LOG_LEVEL` | `info` | One of `debug`, `info`, `warning`, `error`, `critical` (case-insensitive) |

## Metrics added

| Series | Labels | Cardinality |
|--------|--------|-------------|
| `callback_events_total` | `type` ∈ schema enum | 20 |
| `callback_rejected_total` | `reason` ∈ 4 fixed values | 4 (all start at 0) |
