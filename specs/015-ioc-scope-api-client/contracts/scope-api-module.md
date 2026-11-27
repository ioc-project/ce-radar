# Contract: `ioc_radar.scope_api`

Internal module contract (RADAR exposes no new external interface; endpoints, gRPC and store formats are unchanged, and the renamed metrics, health field and settings are listed in the migration note). As built in feature 015.

## Construction

`ScopeApi(base_url: str, timeout_seconds: float, *, verify_tls: bool = True, transport: httpx.AsyncBaseTransport | None = None)`

- Redirects are never followed. TLS and base URL come from settings. No credentials, no cookies. A trailing slash on `base_url` is ignored and a path prefix (`https://gw.test/scope`) is kept.
- `transport` is for tests (`httpx.MockTransport`).
- `verify_tls` is kept as an attribute; `is_closed` and `aclose()` expose the underlying client's state and close it.

## Calls

All calls honor the caller's total deadline (callers wrap them in `asyncio.timeout`).

| Call | HTTP | Returns |
|---|---|---|
| `get_session_events(session_id, *, limit, start_event_id=None)` | `GET /api/v1/realtime/sessions/{session_id}/events` (session id URL-quoted), query `limit`, and `start_event_id` only when given | `scope.models.realtime_events.RealtimeEventPage` |
| `create_store_item(item: StoreItemRequest)` | `POST /api/v1/cognition-store/store`, JSON body `store_item_body(item)` | `None` (the response body of a 200 is not read) |
| `list_store_items(*, ce_id, namespace, key, session_id)` | `GET /api/v1/cognition-store/store`, query `ce_id`, `namespace`, `key`, `metadata.session_id` | `list[scope.models.cognition_store.StoreItem]` |

`store_item_body(item)` is the one serialization of a write: `None` fields are left out (as the package's "unset"), except inside `value`, which is sent exactly as given (nested `null` values are kept).

Paths, query keys and the body shape were copied from the previous generated client before it was removed, and confirmed against the live SCOPE API (see the migration note). The server validates `start_event_id` as a 64-character lowercase hex id and answers 422 otherwise; an unknown session gets an empty page.

## Errors

- Only a 200 whose body parses as the expected type is a success. Any other status, and a 200 that does not parse, raises `ScopeStatusError(status_code)`, whose text is `HTTP <status>`: no response body, URL, header or credential, and the validation error is not chained (its text quotes event content). An unparseable 200 is reported as 200.
- Store reads drop keys that the package's types do not know before validating, so a server that adds a field does not break them.
- Transport failures propagate as `httpx` exceptions (`TimeoutException`, `HTTPError`) for the callers to map to their reasons: `timeout after Ns`, `connection error: <ClassName>`, `unexpected error: <ClassName>`.
- A 4xx about one session never marks SCOPE unreachable (checker rule, unchanged). A 404 with no cursor means "not indexed yet".

## Test obligations (`tests/unit/test_scope_api.py`, `tests/unit/test_store_item_body_compat.py`)

- Method, path, query keys and body for each call match the table.
- Unset values are omitted, not sent as `null`; nested `null` values inside `value` are preserved.
- A 3xx response is not followed and raises `ScopeStatusError(302)`.
- Error text contains no body, URL, session id or credential.
- Responses parse into the `scope.models` classes; unknown extra fields do not fail parsing.
- The request body equals the body recorded from the previous client (`tests/fixtures/scope/`).
