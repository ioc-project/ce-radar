# IoC CE Security Detections

A small FastAPI service. Today it periodically checks the OXP API and exposes the result; it is expected to grow beyond health monitoring (formerly named `oxp-health-monitor`).

- `GET /health` returns service liveness plus the latest OXP check result. The HTTP status is always 200 while the process runs; OXP availability is in the body (`reachable`, `unreachable` or `unknown`).
- `GET /metrics` returns Prometheus metrics.
- Nothing else is served (no `/docs`, no `/openapi.json`).

Every `IOCCE_CHECK_INTERVAL_SECONDS` the service sends `GET <IOCCE_OXP_API_BASE_URL>/healthz` and treats HTTP 200 within `IOCCE_CHECK_TIMEOUT_SECONDS` as success. Any other status, a timeout, a connection error, or a redirect (not followed) is a failure.

**Limitation:** the OXP API's `/healthz` is a liveness probe. It does not verify the databases behind the API, so an API that is up with its databases down still reports `reachable`.

The service does not use `oxp.client` (it has no HTTP client) and has no dependency on the OXP code.

## Run

```bash
cd ioc-ce-security-detections
cp .env.example .env     # set IOCCE_OXP_API_BASE_URL
uv sync
uv run ioc-ce-security-detections
```

## Configuration

All settings are environment variables (or `.env`). Invalid configuration exits with code 2 and names the setting, never its value.

| Variable | Default | Notes |
|----------|---------|-------|
| `IOCCE_OXP_API_BASE_URL` | required | `http` or `https`, with a host. No credentials, query or fragment. A path prefix is allowed. |
| `IOCCE_OXP_VERIFY_TLS` | `true` | Verify the OXP API's TLS certificate |
| `IOCCE_CHECK_INTERVAL_SECONDS` | `30` | Pause between checks; must be > 0 |
| `IOCCE_CHECK_TIMEOUT_SECONDS` | `10` | Total deadline per check; must be > 0. A value above the interval logs a warning. |
| `IOCCE_HOST` | `0.0.0.0` | Listen address |
| `IOCCE_PORT` | `8080` | Listen port, 1-65535 |

## Metrics

| Series | Meaning |
|--------|---------|
| `oxp_checks_total{outcome="success\|failure"}` | Checks by outcome (both start at 0) |
| `oxp_check_duration_seconds` | Histogram of check durations |
| `oxp_up` | 1 if the latest check succeeded, else 0. Absent until the first check. |
| `oxp_last_success_timestamp_seconds` | Unix time of the last success. Absent until the first success. |

## Develop

```bash
uv run pytest --cov=ioc_ce_security_detections
uv run ruff check . && uv run ruff format --check .
uv run mypy
```

Design documents: `specs/001-oxp-health-monitor/`.
