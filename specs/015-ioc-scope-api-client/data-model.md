# Data Model: ioc-scope-api package and scope submodule

No stored data changes. This lists the types that cross the SCOPE API boundary and the build-time entities of the spec.

## Types at the SCOPE API boundary

Source of truth after this feature: `ioc-scope-api` 1.2.0 (`scope.models.*`). They replace the `oxp_client.models` classes of the same names.

| Type | Module | Fields RADAR uses | Notes |
|---|---|---|---|
| `RealtimeEventPage` | `scope.models.realtime_events` | `session_id: str`, `events: list[dict]`, `has_more: bool` | Events stay plain dicts; the event schema (from the submodule) still validates callbacks. |
| `StoreItemRequest` | `scope.models.cognition_store` | `ce_id: UUID`, `namespace`, `key`, `value: JsonValue`, `type: str \| None`, `metadata: StoreMetadata \| None` | `type` is new to RADAR and stays unset. |
| `StoreItem` | `scope.models.cognition_store` | request fields plus `timestamp: datetime` | `_newest` in `store.py` keeps using `timestamp`. |
| `StoreMetadata` | `scope.models.cognition_store` | `session_id`, `trace_id` (RADAR never sets `mas_id`, `span_id`, `tag`) | "Unset" is `None`; send with `exclude_none`. |

Differences from `oxp-client` to absorb inside `scope_api.py`: no `UNSET` sentinel (use `None` and omit), no `asyncio_detailed` response wrapper (the module returns parsed models or raises `ScopeStatusError`), `limit` is bounded 1 to 1000 by the query model (the existing `IOCCE_EVENTS_PAGE_SIZE` bound must stay within it; checked in config validation).

## Build-time entities

- **SCOPE API client dependency**: `ioc-scope-api==1.2.0`, public index, `requires-python >=3.13`, no extras.
- **Scope submodule**: path `scope/`, URL `https://github.com/ioc-project/scope`, pinned commit recorded in `docs/migrations/015-*.md`.
- **Removed**: registry index `outshift-pypi`, `ARTIFACTORY_USERNAME`, `ARTIFACTORY_PASSWORD`, `UV_INDEX_OUTSHIFT_PYPI_*`, BuildKit secrets of the same ids.
