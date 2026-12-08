# Research: ioc-scope-client package

Findings come from the published wheel `ioc-scope-client` 0.2.0 (PyPI, uploaded 2026-11-27, inspected locally), the current RADAR tree, and feature 015's research.

## R1 — What `ioc-scope-client` 0.2.0 is

- **Decision**: depend on `ioc-scope-client==0.2.0` (exact pin); user-confirmed official successor of `ioc-scope-api` for RADAR.
- A generated OpenAPI client (`scope_client`): `Client` / `AuthenticatedClient` (attrs), one module per endpoint under `scope_client.api.v1`, models under `scope_client.models`. Requires Python `>=3.11,<4`; dependencies `httpx<0.29,>=0.23.1` and `attrs>=22.2` only.
- Endpoints RADAR needs exist: `get_session_events_api_v1_realtime_sessions_session_id_events_get` (`start_event_id`, `limit`), `create_store_item_api_v1_cognition_store_store_post`, `list_store_items_api_v1_cognition_store_store_get` (`key`, `ce_id`, `namespace`, `metadata_session_id`). Paths match the ones RADAR calls today.
- **Rejected**: keep `ioc-scope-api` (heavy tree, runtime `ruff`, models only).

## R2 — Error handling must not leak (FR-004, FR-008)

- With `raise_on_unexpected_status=True` the client raises `UnexpectedStatus(status_code, response.content)` whose text includes the body.
- **Decision**: leave it False and do not use the generated call functions. RADAR makes the request on the package client's HTTP client, checks the status first and raises `ScopeStatusError(status_code)` for any status other than 200, then parses the body with the model's `from_dict`.
- **Why not `asyncio_detailed`** (the first plan): it parses a 200 or a 422 body inside the call, so a malformed 422 body raises a parse error with the status lost, which RADAR would have to report as 200 and misclassify (a 4xx about one session must not mark SCOPE unreachable).
- **Rejected**: strict mode, catching `UnexpectedStatus` (the body would sit in the exception object even if not printed).

## R3 — Parsing happens inside the call

- `_parse_response` runs `Model.from_dict(response.json())` for a 200 inside `asyncio_detailed`; malformed data raises `KeyError`, `TypeError`, `ValueError` or a JSON decode error, and `ValueError` text can quote the value.
- **Decision**: a `from_dict` failure on a 200 body becomes `ScopeStatusError(200)` raised `from None`, so no parse text is chained (same as today's `ValidationError` handling); `httpx` errors propagate unchanged.
- The generated parsers cast without checking types (a string `has_more` was accepted), so `get_session_events` also checks that `session_id` is a string and `has_more` a bool, which the old pydantic models enforced and the check loop depends on.
- Unknown fields are kept in `additional_properties`, so `_known_fields` is deleted.

## R4 — Store write does not read the response (FR-003)

- Today `create_store_item` ignores a 200's body. `asyncio_detailed` would parse it into `StoreItem`, so a body parse failure after a successful write would be reported as a failure and cause a retry.
- **Decision**: write with `StoreItemRequest.to_dict()` to `/api/v1/cognition-store/store` (the path the generated function uses), check the status only.
- **To verify in tasks**: `to_dict()` omits `UNSET` fields and sends `value` untouched, including `None` or nested nulls (contract test T-wire).
- **Rejected**: `asyncio_detailed` for the write (behavior change above); catching and ignoring its parse error (cannot tell a parse error from a bad status).

## R5 — Client construction and the mock transport

- The package client builds its `httpx.AsyncClient` lazily from `base_url`, `timeout`, `verify_ssl`, `follow_redirects` (default False), `httpx_args`; `set_async_httpx_client()` accepts a prepared one.
- **Decision**: keep building RADAR's own `httpx.AsyncClient` exactly as today (base URL, `httpx.Timeout`, `verify`, `follow_redirects=False`, optional test transport) and hand it over with `set_async_httpx_client`. Closing stays `aclose()` on that client. Tests keep `httpx.MockTransport`.

## R6 — Models differ (attrs, not pydantic)

| Aspect | `ioc-scope-api` (pydantic) | `ioc-scope-client` (attrs) |
|--------|---------------------------|----------------------------|
| Optional fields | `None` | `UNSET` or `None` |
| Serialize / parse | `model_dump`, `model_validate` | `to_dict`, `from_dict` |
| Unknown fields | rejected | kept in `additional_properties` |
| Store `type` field | `type` | `type_` |
| Event items | mapping-like (`dict(item)`) | `RealtimeEventPageEventsItem`; use `.to_dict()` |

`store.py` reads `StoreItem.timestamp`, `.value`; `build_item` builds `StoreItemRequest(ce_id, namespace, key, value, metadata=StoreMetadata(session_id=..., trace_id=...))` where `trace_id=None` must stay omitted (use `UNSET` when empty). `checker._usable_events` uses `item.to_dict()`.

## R7 — Typing and image

- `scope_client` ships typed models (generated); confirm it has `py.typed`. If yes, delete the mypy `follow_untyped_imports` override; if not, repoint it to `scope_client.*`.
- The Dockerfile's `uv pip uninstall ruff` exists because `ioc-scope-api` required `ruff`; delete the step and comment when `uv.lock` no longer contains `ruff` as a runtime dependency (the dev group keeps it, not installed in the image).
- `httpx<0.29` must be compatible with RADAR's `httpx>=0.27` and with `mad_attack_env`/other pins; `uv lock` decides, recorded in the migration note.

## R8 — Risk

0.2.0 is a young release. Mitigation: exact pin, wire-format contract tests, golden replay, a full-stack smoke run against the real API, and `pip-audit` in CI.
