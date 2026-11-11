# Contract: `POST {IOCCE_NOTIFICATION_PATH}` (inbound, default `/notification`)

Request: `application/json` object (max `IOCCE_MAX_BODY_BYTES`); fields `event_type`, `mas_id`, `timestamp`.

| Condition | Response |
|-----------|----------|
| not JSON content type | 415 (same body shape as `/callback` rejections) |
| body too large | 413 |
| empty, invalid JSON, or not an object | 400 |
| accepted | 200 `{"status":"received"}` |

After the response is sent, if `IOCCE_CFN_URL` and a string `mas_id` exist: `GET {cfn}/api/multi-agentic-systems/{mas_id}?metadata=true` (5 s timeout, `mas_id` URL-encoded), log the summary on 200, a warning otherwise. Never triggers an OXP request. Route not registered when notifications are disabled.

Lookup tasks are tracked in `app.state.notification_tasks` and cancelled at shutdown. With notifications enabled but no `IOCCE_CFN_URL`, the endpoint still answers 200 and skips the lookup.
