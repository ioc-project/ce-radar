# Research: OXP Checker Uses the Official OXP Client

## R1. What `oxp-client` is and how the checker calls it

- **Decision**: Use `oxp_client.Client` (unauthenticated) with `oxp_client.api.health.health_check_healthz_get.asyncio_detailed(client=...)`, which is the `GET /healthz` operation the checker already targets.
- **Rationale**: Source in `ioc-scaling-oxp/ioc-analytics-api/api/clients/` (an `openapi-python-client` package; the generated code is built in CI, not committed). The OXP CLI's `health` command uses the same operation. Generated clients expose `asyncio_detailed`, so no thread offloading is needed.
- **Alternatives**: `/api/v1/healthz` (changes what is probed, rejected); keeping raw httpx (violates FR-001).
- **Verify at implementation**: install the pinned wheel and confirm module path, `asyncio_detailed` and `Client` options before coding (the generated files are not in the repo).

## R2. Timeout, redirects, TLS and test seam

- **Decision**: Construct `Client(base_url=..., timeout=httpx.Timeout(t), verify_ssl=settings.oxp_verify_tls, follow_redirects=False, raise_on_unexpected_status=False)` and keep the `asyncio.timeout(check_timeout_seconds)` wrapper for the total deadline. For tests, pass the mock transport via the client's `httpx_args={"transport": ...}` and keep the `transport=` parameter on `OxpChecker`.
- **Rationale**: `Client` accepts `httpx_args` that are forwarded to the underlying `httpx.AsyncClient`, so existing `MockTransport` tests keep working with small edits. `raise_on_unexpected_status=False` keeps non-200 as a status code, preserving the `HTTP <code>` reason.
- **Alternatives**: patching the generated function in tests (hides transport behaviour, rejected).
- **Open item**: confirm the pinned version's `Client` supports `verify_ssl`, `follow_redirects`, `httpx_args`. If `follow_redirects` is not exposed, pass it through `httpx_args`.

## R3. Preserving failure reasons

- **Decision**: Map results exactly as today: status != 200 -> `HTTP <code>`; `TimeoutError`/`httpx.TimeoutException` -> `timeout after Ns`; `httpx.HTTPError` -> `connection error: <Class>`; any other exception (including `oxp_client.errors.UnexpectedStatus`) -> `unexpected error: <Class>`.
- **Rationale**: FR-004/FR-005; `/health` and metrics contracts stay unchanged. Class names only, never messages.

## R4. Registry, index and version pin

- **Decision**: Add to `pyproject.toml`:
  `[[tool.uv.index]] name = "outshift-pypi"`, `url = "https://artifactory.devhub-cloud.cisco.com/artifactory/api/pypi/outshift-pypi/simple"`, `explicit = true`; `[tool.uv.sources] oxp-client = { index = "outshift-pypi" }`; dependency `oxp-client==<latest stable>` (exact pin; `uv.lock` also records hashes).
- **Rationale**: `explicit = true` stops other packages resolving from the private index (dependency-confusion safe) and leaves PyPI as the default. This is the same index name, URL and repository (`outshift-pypi`) that the OXP repo uses in `ioc-analytics-api/api/pyproject.toml` and in its `oxp-client-python-publish.yaml` workflow (`PYTHON_ARTIFACTORY_REPO`), so the package is resolved from the repo it is published to. The earlier `outshift-pypi-local` name is dropped.
- **Risk**: none known; confirm with the first `uv lock`.
- **Alternatives**: `pip --extra-index-url` (unsafe resolution order); vendoring the wheel (secrets-free but violates "from the registry").

## R5. Credentials

- **Decision**: uv reads `UV_INDEX_OUTSHIFT_PYPI_USERNAME` / `_PASSWORD` (derived from the index name). Local developers export them (or use `~/.netrc`); documented in README and `.env.example` as blank placeholders. Image builds receive them as BuildKit secrets (`ARTIFACTORY_USERNAME`, `ARTIFACTORY_PASSWORD`, matching the OXP Dockerfile) mounted with `env=` on the two `uv sync` steps only, so they never enter a layer or the runner stage.
- **Rationale**: Same pattern as `ioc-scaling-oxp/ioc-analytics-api/api/Dockerfile`; satisfies FR-011/SC-005.
- **Alternatives**: build args (leak into image history, rejected); committed `.netrc`/`pip.conf` (forbidden).

## R6. Missing-credential experience

- **Decision**: `stack.sh` preflight checks both values are set (env or `.env`) before `docker compose build` and names the registry and the variables. The Dockerfile uses `uv sync --frozen`, whose 401 error is passed through; the smoke script and README tell the developer to export the same two variables. Compose `build.secrets` reads them from the environment.
- **Rationale**: FR-012/SC-006; mirrors the existing "start fails fast naming the missing credential" constraint.

## R7. CI

- **Decision**: CI job supplies the two values from repository secrets, exported as the uv index variables for `uv sync`, and passes them as BuildKit secrets for any image build.
- **Open item**: confirm secret names with the repo owners; the plan assumes the same `ARTIFACTORY_USERNAME`/`ARTIFACTORY_PASSWORD` names as the OXP repo.

## Verified findings (T001, T002; 2026-10-29)

- Only `oxp-client` **0.1.0** is published in `outshift-pypi`; it is the pin. It ships `py.typed`, so no mypy override is needed.
- `outshift-pypi` does not proxy PyPI (resolving `httpx` against it alone fails), which confirms the index must be `explicit = true` with PyPI as the default.
- `oxp_client.Client(base_url, *, raise_on_unexpected_status=False, cookies, headers, timeout: httpx.Timeout | None, verify_ssl, follow_redirects=False, httpx_args)`: all R2 options exist. `httpx_args` is forwarded to the httpx client, so `{"transport": ...}` works for tests.
- `oxp_client.api.health.health_check_healthz_get.asyncio_detailed(*, client) -> Response[Any]`. It has `status_code`.
- Close with `await client.get_async_httpx_client().aclose()`; `Client` has `__aexit__` that delegates to the same client. `oxp_client.errors` exposes `UnexpectedStatus` only.
- Retries: no retry logic was seen in the generated client; the only timeout is the one passed to `Client`.
- Local credentials: `~/.netrc` has an entry for the registry host, which uv uses, so exported variables are optional locally.
