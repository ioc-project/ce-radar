# Data Model: OXP Health Monitor Service

All state is in memory; nothing is persisted.

## CheckResult (frozen dataclass)

| Field | Type | Notes |
|-------|------|-------|
| `checked_at` | datetime (UTC) | When the check finished |
| `success` | bool | True only if the response was HTTP 200 within the timeout |
| `duration_seconds` | float | Wall time, including a timeout |
| `reason` | str \| None | Set on failure: `HTTP <code>`, `timeout after <n>s`, or `connection error: <ExceptionClass>`; max 200 chars |

## HealthState

Holds `latest: CheckResult | None`, replaced after each check (single writer in one event loop, so no lock). Derived `oxp_status`: `unknown` if `latest is None`, else `reachable` or `unreachable`. Memory is constant regardless of outage length.

## HealthReport (API response)

| Field | Type |
|-------|------|
| `status` | `"alive"` |
| `oxp.status` | `reachable` \| `unreachable` \| `unknown` |
| `oxp.last_check_at` | ISO 8601 UTC \| null |
| `oxp.reason` | string \| null |

## Settings

| Env var (prefix `OXPMON_`) | Type | Default | Validation |
|----------------------------|------|---------|-----------|
| `HOST` | str | `0.0.0.0` | non-empty |
| `PORT` | int | `8080` | 1-65535 |
| `CHECK_INTERVAL_SECONDS` | float | `30` | > 0 |
| `CHECK_TIMEOUT_SECONDS` | float | `10` | > 0 |
| `OXP_API_BASE_URL` | str | required | scheme `http`/`https`, host present, no userinfo, no query or fragment; trailing `/` stripped |
| `OXP_VERIFY_TLS` | bool | `true` | |

No secret settings exist.

## Metrics (dedicated registry)

| Name | Type | Labels |
|------|------|--------|
| `oxp_checks_total` | counter | `outcome` = `success` \| `failure` (both start at 0) |
| `oxp_check_duration_seconds` | histogram | none |
| `oxp_up` | gauge | none; 1 reachable, 0 unreachable; no sample before the first check |
| `oxp_last_success_timestamp_seconds` | gauge | none; unset until the first success |

## State transitions

`unknown` -> `reachable` or `unreachable` after the first check; then flips on each result.
