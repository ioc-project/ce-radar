# Data Model: Per-Session Cognition Store Items

## Store item (as the CE writes it)

| Field | Before | After |
|-------|--------|-------|
| `ce_id` | CFN-issued id (feature 007) | same |
| `namespace` | `ioc.ce.security-detections` (all kinds) | `ioc.ce.security-detections.input` / `.state` / `.output` |
| `key` | `input` / `state` / `output` (shared by every session) | the session id, unchanged |
| `type` | not set | not set |
| `value` | the input record / detector state / detection result | same |
| `metadata.session_id` | the session | same |
| `metadata.trace_id` | newest event's trace id when known | same |

**Identity rule** (OXP): `(namespace, key)`. A write to an existing pair replaces `ce_id`, `type`, `value` and `metadata`, assigns a new `timestamp` and keeps the insertion position.

## Namespace function

```
item_namespace(kind) = "ioc.ce.security-detections." + kind        kind in {"input", "state", "output"}
key                  = session_id                                  (non-empty, unchanged)
```

Injective: `(kind, session_id)` is the pair `(namespace, key)`. Within a namespace two sessions never share a key; for one session the three kinds are in three namespaces.

## Write and read

| Operation | Namespace | Key | When |
|-----------|-----------|-----|------|
| write `input` | `ioc.ce.security-detections.input` | session id | before each run, once mapping succeeded |
| write `state` | `ioc.ce.security-detections.state` | session id | after a successful run, before `output` |
| write `output` | `ioc.ce.security-detections.output` | session id | after a successful run |
| read state (cache miss) | `ioc.ce.security-detections.state` | session id (+ `metadata.session_id`, `ce_id`) | at the start of a run |

Transitions unchanged: cache hit, store read, none; unsupported or other-configuration states are discarded (feature 009).

## Metrics

Unchanged: `store_writes{key,outcome}` and `detection_failures{stage}` use the kind (`input`, `state`, `output`).

## Helper (`make stack-store-query`)

| Variable | Default | Meaning |
|----------|---------|---------|
| `SESSION_ID` | required | the session |
| `STORE_ITEM` | `output` | `input`, `state` or `output` |
| `IOCCE_CE_ID`, `OXP_URL` | as before | the `ce_id` to query, the OXP URL |
