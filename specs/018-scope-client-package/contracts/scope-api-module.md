# Contract: `ioc_radar.scope_api`

The module's public surface does not change; only its internals and the model types in signatures do.

## `ScopeApi(base_url, timeout_seconds, *, verify_tls=True, transport=None)`

Builds one `httpx.AsyncClient` (`base_url` without trailing `/`, `httpx.Timeout(timeout_seconds)`, `verify=verify_tls`, `follow_redirects=False`, optional `transport`) and passes it to a `scope_client.Client` (`raise_on_unexpected_status=False`) through `set_async_httpx_client`; requests go through that HTTP client, bodies are read and written with the package models. `is_closed` and `aclose()` act on that HTTP client.

## Calls

| Method | Request | Success | Other outcomes |
|--------|---------|---------|----------------|
| `get_session_events(session_id, *, limit, start_event_id=None)` | `GET /api/v1/realtime/sessions/{id}/events?limit=..[&start_event_id=..]`, id percent-encoded | 200 → `scope_client.models.RealtimeEventPage` | non-200 → `ScopeStatusError(status)` without parsing the body; unparsable 200, or `session_id` not a string or `has_more` not a bool → `ScopeStatusError(200)` |
| `create_store_item(item: StoreItemRequest)` | `POST /api/v1/cognition-store/store`, JSON `item.to_dict()`; no null fields except inside `value` | 200, body not read | non-200 → `ScopeStatusError(status)` |
| `list_store_items(*, ce_id, namespace, key, session_id)` | `GET /api/v1/cognition-store/store?ce_id=..&namespace=..&key=..&metadata.session_id=..` | 200 → `list[StoreItem]` | as for events |

## Guarantees

- Redirects (3xx) are not followed and raise `ScopeStatusError(status)`.
- `ScopeStatusError` text is `HTTP <status>`; no body, URL, header or credential.
- Timeouts and connection failures propagate as `httpx` exceptions.
- Parse failures are raised `from None`; no exception text of the parser (which can quote event content) is chained, logged or counted.
- `raise_on_unexpected_status` stays False; `UnexpectedStatus` is never raised; the generated `asyncio_detailed` functions are not used.
