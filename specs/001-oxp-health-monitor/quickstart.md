# Quickstart: OXP Health Monitor Service

## Prerequisites

- Python 3.13 and `uv`
- A running OXP API (for example `docker compose up` from `ioc-scaling-oxp/`; API listens on port 8000 by default). No submodule checkout or private package index is needed by this service.

## Run

```bash
cd ioc-ce-security-detections
cp .env.example .env        # set IOCCE_OXP_API_BASE_URL, e.g. http://localhost:8000
uv sync
uv run ioc-ce-security-detections
```

## Validation scenarios

| # | Scenario | Steps | Expected | Spec |
|---|----------|-------|----------|------|
| 1 | Unknown before first check | Start with `IOCCE_OXP_API_BASE_URL=http://localhost:9999` and `nc -l 9999` running (accepts, never answers), then request `/health` within the 10 s timeout. Deterministic coverage is also in unit test T010. | HTTP 200, `oxp.status` is `unknown`; after the timeout it becomes `unreachable` with reason `timeout after 10s` | US1.4, SC-001 |
| 2 | Reachable | `curl localhost:8080/health` with the OXP API up | `reachable`, `last_check_at` set | US1.2 |
| 3 | Unreachable | Stop the OXP API, wait one interval plus timeout | `unreachable`, reason `connection error: ...`, HTTP 200 | US1.3, SC-003 |
| 4 | Recovery | Start the OXP API | `reachable` within one interval, no restart | US2.3, SC-004 |
| 5 | Non-200 | Point at a URL returning 500 or a redirect | `unreachable`, reason `HTTP 500` or `HTTP 302` | FR-006 |
| 6 | Metrics | `curl localhost:8080/metrics` | `oxp_checks_total{outcome="success"}` and `{outcome="failure"}`, duration histogram, `oxp_up`, `oxp_last_success_timestamp_seconds` | US3 |
| 7 | Metrics before any check | Scrape right after start | Valid response, zero counts | US3.3 |
| 8 | Invalid config | `IOCCE_CHECK_INTERVAL_SECONDS=0`, a missing `IOCCE_OXP_API_BASE_URL`, and a URL like `http://user:pw@host` | Exit code 2; message names the setting; the password text never appears | SC-007, FR-014 |
| 9 | Only two endpoints | `curl -i localhost:8080/docs` and `/openapi.json` | 404 | FR-015 |
| 10 | Slow API | Point at a host that accepts but never answers (for example `nc -l 9999`) | Failure `timeout after 10s`; `/health` still answers in under 1 s | FR-007, SC-002 |

## Validation results (2026-10-14)

Run against a local fake OXP API (`/healthz` returning 200, 500, 302 or hanging) with interval 2 s and timeout 1 s, using the real `ioc-ce-security-detections` process.

| # | Result |
|---|--------|
| 1 | Pass. With a hanging API, `/health` returned `unknown` (200), then `unreachable` with `timeout after 1s`. |
| 2 | Pass. `reachable`, with `oxp_checks_total{outcome="success"}` 2, `oxp_up` 1 and `oxp_last_success_timestamp_seconds` set. |
| 3 | Pass. After the API stopped: `unreachable`, `connection error: ConnectError`, HTTP 200. |
| 4 | Pass. API restarted: `reachable` within one interval, no service restart. |
| 5 | Pass. `HTTP 500` and `HTTP 302` (redirect not followed). |
| 6 | Pass (see 2). |
| 7 | Pass. Before any check, both outcome counters are 0 and `oxp_up` is absent. |
| 8 | Pass. Interval 0, missing base URL, and a URL with embedded credentials each exit 2 naming the setting; the password never appears in output. |
| 9 | Pass. `/docs`, `/redoc`, `/openapi.json`, `/healthz` and `/` return 404. |
| 10 | Pass. With a hung API, `/health` answered in about 5 ms. |

Graceful shutdown (SIGTERM) logs "Application shutdown complete". SC-001: `/health` answered about half a second after launch.
