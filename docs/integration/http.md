# HTTP endpoints

RADAR serves plain HTTP on `IOCCE_PORT` (default `8080`, bound to `IOCCE_HOST`, default `0.0.0.0`). There is no TLS. Put a proxy in front of it if you need one. The interactive API docs and the OpenAPI schema are disabled.

No endpoint ever triggers a request to the SCOPE API. The handlers read stored state only; SCOPE is queried by the [check loop](../detection/sessions.md).

| Method and path | Purpose |
|-----------------|---------|
| `GET /health` | Liveness and the last known SCOPE reachability. |
| `GET /metrics` | Prometheus metrics. |
| `POST /callback` | Receives realtime client events from the event exporter. |
| `POST /notification` | Receives notifications from the Cognition Fabric. |

The callback and notification paths are `IOCCE_CALLBACK_PATH` (default `/callback`) and `IOCCE_NOTIFICATION_PATH` (default `/notification`). They must differ from each other and must not be `/health` or `/metrics`.

## GET /health

Returns 200 with `status` set to `alive` and a `scope` object: `status` (`reachable`, `unreachable` or `unknown` before the first request), `last_check_at` and `reason`. The reason is a status code or class name, or null. See [Health and metrics](../operations/health-and-metrics.md).

## GET /metrics

Returns the Prometheus text format. See [Health and metrics](../operations/health-and-metrics.md) for the metrics.

## POST /callback

The body must be one JSON event that validates against the realtime client event schema vendored in `ioc-radar/schema/`. The content type must be `application/json` or an `application/*+json` type.

| Status | Reason | When |
|--------|--------|------|
| 200 | `accepted` (body `{"status": "accepted"}`) | The event is valid. |
| 400 | `invalid_json` | The body is empty, is not valid JSON, or is not a JSON object. |
| 413 | `payload_too_large` | The body is larger than `IOCCE_MAX_BODY_BYTES` (default 1 MiB, 1048576 bytes). A declared `Content-Length` over the cap is refused without reading the body. |
| 415 | `unsupported_media_type` | The content type is not JSON. |
| 422 | `schema_violation` | The event does not match the schema. |

A rejection has the body `{"status": "rejected", "reason": ..., "errors": [...]}`, where each error gives a path and a rule. Rejections are counted in the metrics by reason.

An accepted `topology.session.started` or `topology.session.completed` event updates the session store. Other events are only counted. The event's `input` and `output` are never logged or echoed.

## POST /notification

The Cognition Fabric calls this when a multi-agent system changes. It is served only when `IOCCE_ENABLE_NOTIFICATIONS` is `true` (the default). The size cap and the 400, 413 and 415 responses are the same as for the callback.

A valid JSON object gets 200 with `{"status": "received"}` at once. The `event_type`, `mas_id` and `timestamp` fields are logged. When `IOCCE_CFN_URL` is set and a `mas_id` is present, RADAR then fetches the system's details from the Cognition Fabric in the background (5 second limit, redirects not followed) and logs a summary of agents, tools and topologies. A failed lookup is only a warning. See [Cognition Fabric registration](cfn.md).
