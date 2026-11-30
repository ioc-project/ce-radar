# Data Model: ioc-scope-client package

No RADAR data changes. Only the Python types RADAR uses to build and read SCOPE API messages change. Source of truth after this feature: `ioc-scope-client` 0.2.0 (`scope_client.models.*`, `attrs` classes).

| Entity | New type | Fields RADAR uses | Notes |
|--------|----------|-------------------|-------|
| Session events page | `RealtimeEventPage` | `session_id`, `events`, `has_more` | `events` items are `RealtimeEventPageEventsItem`; RADAR converts each with `.to_dict()` to the same dict as before |
| Store item (read) | `StoreItem` | `ce_id`, `namespace`, `key`, `value`, `timestamp`, `metadata` | `type_` and `metadata` may be `UNSET` |
| Store item (write) | `StoreItemRequest` | `ce_id` (UUID), `namespace`, `key`, `value`, `metadata` | `type_` left `UNSET` (omitted from body) |
| Store metadata | `StoreMetadata` | `session_id`, `trace_id` | `trace_id` is `UNSET` when empty, never `None`-sent |
| Status error | `ioc_radar.scope_api.ScopeStatusError` (unchanged) | `status_code` | Text `HTTP <code>` only |

Validation rules: a 200 whose body fails to parse is `ScopeStatusError(200)`; unknown server fields land in `additional_properties` and are ignored; `value` is sent exactly as given.

State transitions: none.
