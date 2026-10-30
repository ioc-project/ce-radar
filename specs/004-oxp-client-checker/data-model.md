# Data Model: OXP Checker Uses the Official OXP Client

No new data. Existing entities are unchanged.

## CheckResult (existing, `state.py`)

| Field | Type | Notes |
|-------|------|-------|
| `checked_at` | datetime (UTC) | when the check finished |
| `success` | bool | true only for HTTP 200 |
| `duration_seconds` | float | monotonic elapsed time |
| `reason` | str or None | set on failure; one of `HTTP <code>`, `timeout after <N>s`, `connection error: <Class>`, `unexpected error: <Class>` |

## OxpChecker (existing, `checker.py`)

| Member | Before | After |
|--------|--------|-------|
| `client` | `httpx.AsyncClient` | `oxp_client.Client`; underlying httpx client reachable via `get_async_httpx_client()` |
| `verify_tls` | from `oxp_verify_tls` | unchanged |
| `run_once` | `client.stream("GET", url)` | `health_check_healthz_get.asyncio_detailed(client=self.client)` |
| `aclose` | `client.aclose()` | `await client.get_async_httpx_client().aclose()` (or the client's async context exit) |

State transitions are unchanged: success or failure is recorded after each check; the loop continues.
