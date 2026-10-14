# Upstream contract: OXP API `/healthz`

The service consumes this endpoint; it does not define it. Source: `ioc-scaling-oxp/ioc-analytics-api/api/oxp/api/__init__.py` and `oxp/health.py`.

| Item | Value |
|------|-------|
| Request | `GET {OXPMON_OXP_API_BASE_URL}/healthz`, no auth, no body |
| Success | HTTP 200 (body `{"status": "ok"}` is not inspected) |
| Failure | Any other status (including 3xx, redirects not followed), timeout, or connection error |
| Scope | Liveness only; does not verify the OXP databases |

Versioned equivalents `/api/v1/healthz` and `/api/v2/healthz` exist but are not used.
