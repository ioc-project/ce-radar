# Contract: Checker Behaviour

External HTTP contracts (`/health`, `/metrics`, `POST /callback`) are unchanged by this feature.

## Outbound: OXP API

| Aspect | Value |
|--------|-------|
| Request | `GET <IOCCE_OXP_API_BASE_URL>/healthz` made by `oxp-client`, no body, no credentials |
| Redirects | not followed (3xx is a failure, `HTTP 3xx`) |
| Deadline | `IOCCE_CHECK_TIMEOUT_SECONDS` total per check |
| TLS | verified unless `IOCCE_OXP_VERIFY_TLS=false` |
| Overlap | none; checks run sequentially |

## Outcome mapping

| Library/transport outcome | Recorded |
|---------------------------|----------|
| HTTP 200 | success |
| Other HTTP status N | failure, `HTTP N` |
| Timeout (total or per phase) | failure, `timeout after <T>s` |
| Connection or transport error | failure, `connection error: <Class>` |
| Any other exception | failure, `unexpected error: <Class>` |

Reasons never include URLs, bodies, event input/output or credentials.

## Build-time contract

| Variable | Where | Meaning |
|----------|-------|---------|
| `UV_INDEX_OUTSHIFT_PYPI_USERNAME` / `_PASSWORD` | local shell, CI | uv credentials for index `outshift-pypi` |
| `ARTIFACTORY_USERNAME` / `ARTIFACTORY_PASSWORD` | `docker compose build` environment | passed as BuildKit secrets; mapped to the uv variables inside the build step only |

Missing values: `make stack-up` stops before building and names the registry and the two variables.
