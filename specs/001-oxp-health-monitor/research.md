# Research: OXP Health Monitor Service

## R1: How to check the OXP API
- **Decision**: Direct HTTP `GET {base_url}/healthz` with `httpx.AsyncClient`. Do not use `oxp.client`.
- **Rationale**: Verified in the code: `oxp.client` contains only `LocalClient` (direct ClickHouse/Neo4j access) and `GoldenClient` (static mock data); `base.py` mentions a "future `RemoteClient`" that does not exist. The OXP API server (`ioc-analytics-api`) serves `GET /healthz` at the root, plus `/api/v1/healthz` and `/api/v2/healthz`, returning `{"status": "ok"}`. A plain GET is the only way to check the API itself. This also removes the heavy `oxp-api` dependency (numba, umap-learn, private `oxp-ontology` index).
- **Alternatives**: add a `RemoteClient` to `oxp.client` (rejected: client changes out of scope, submodule); `LocalClient` database check (rejected: not what was asked).
- **Limitation (accepted)**: `/healthz` is a liveness probe and does not verify the databases behind the API. Noted in the spec Assumptions.

## R2: Which path
- **Decision**: The root `/healthz`. The URL is `base_url.rstrip("/") + "/healthz"`, so a base URL with a path prefix (reverse proxy) still works.
- **Rationale**: Unversioned, so it survives API version changes. Verified in `oxp/api/__init__.py`.
- **Alternatives**: `/api/v2/healthz` (rejected: couples to API version); configurable path (rejected: YAGNI).

## R3: Scheduling
- **Decision**: One asyncio task in the FastAPI lifespan: `while True: await run_once(); await asyncio.sleep(interval)`. Sequential awaiting prevents overlap (FR-009); exceptions are caught inside `run_once` (FR-008). Cancelled on shutdown.
- **Rationale**: Simplest approach meeting FR-005/009.
- **Alternatives**: APScheduler (rejected: extra dependency); fixed-rate timer (rejected: allows overlap).
- **Note**: The period is the interval plus the check duration. Acceptable for SC-003/004.

## R4: Timeout
- **Decision**: `httpx.Timeout(CHECK_TIMEOUT_SECONDS)` on the client, wrapped in `asyncio.timeout(CHECK_TIMEOUT_SECONDS)` around the request.
- **Rationale**: httpx timeouts apply per phase (connect, read, write, pool), so a server that trickles bytes could exceed the total. The outer `asyncio.timeout` enforces a true total deadline (FR-007). Because the client is async, cancellation actually stops the request; no worker thread is left behind.
- **Alternatives**: httpx timeout alone (rejected: not a total bound); thread plus `wait_for` (rejected: only needed for blocking clients).

## R5: Redirects, TLS, status handling
- **Decision**: `follow_redirects=False`; `verify` comes from `OXPMON_OXP_VERIFY_TLS` (default true); success iff `status_code == 200`. Body not read beyond what httpx buffers (response is tiny).
- **Rationale**: Matches the clarified FR-006. A redirect (for example to a login page) means the health endpoint isn't answering, so it is a failure.
- **Failure reasons**: `HTTP <code>`, `timeout after <n>s`, `connection error: <exception class name>`. Exception class name only, not the full message, to keep reasons short and avoid leaking URLs with odd content. Truncated to 200 chars.

## R6: Metrics
- **Decision**: `prometheus-client` with a dedicated `CollectorRegistry`. Series: `oxp_checks_total{outcome="success|failure"}` (both pre-set to 0), `oxp_check_duration_seconds` (histogram), `oxp_up` (gauge, set after each check, no sample before the first), `oxp_last_success_timestamp_seconds` (gauge, unset until first success). Served as `text/plain; version=0.0.4`.
- **Rationale**: Standard format (FR-003, SC-008); fixed label cardinality bounds memory (SC-005).
- **Alternatives**: OpenTelemetry metrics (rejected: more moving parts).

## R7: Configuration
- **Decision**: `pydantic-settings`, env prefix `OXPMON_`, optional `.env`. Settings: `HOST` (0.0.0.0), `PORT` (8080), `CHECK_INTERVAL_SECONDS` (30, > 0), `CHECK_TIMEOUT_SECONDS` (10, > 0), `OXP_API_BASE_URL` (required), `OXP_VERIFY_TLS` (true). A validator requires scheme `http`/`https`, a host, and no userinfo, query or fragment. Validation errors are caught in `run()`, printed as `<setting>: <message>` without input values, exit code 2.
- **Rationale**: Maps to FR-011/012/013/014. Printing without input values means a mistakenly embedded credential is never echoed.
- **Alternatives**: YAML config file (rejected: not needed).
- **Decision on timeout > interval**: allowed, with a startup warning, since the spec does not forbid it.

## R8: Health semantics
- **Decision**: `/health` always returns HTTP 200 while the process runs (liveness); the body carries `oxp.status` of `reachable`, `unreachable` or `unknown`.
- **Rationale**: Spec US1.3 requires the service to report alive when OXP is down.

## R9: Docs endpoints
- **Decision**: Create the FastAPI app with `docs_url=None, redoc_url=None, openapi_url=None`.
- **Rationale**: FR-015 permits only `/health` and `/metrics`.

## R10: Testing the OXP API
- **Decision**: Use `httpx.MockTransport` injected into the checker to simulate 200, 500, 302, timeouts, connection errors and slow responses. No extra test dependency.
- **Rationale**: Constitution Gate 3 requires external dependencies mocked at the network boundary.
