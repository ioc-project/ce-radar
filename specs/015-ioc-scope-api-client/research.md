# Research: ioc-scope-api package and scope submodule

Findings come from the published wheel `ioc-scope-api` 1.2.0 (inspected locally), the upstream repository `ioc-project/scope` (read through `gh`), and the current tree.

## R1 — What `ioc-scope-api` 1.2.0 actually is

- **Finding**: the wheel is the SCOPE **backend service** (FastAPI app, connectors for ClickHouse, Neo4j and SQL, query builders, models). Its `scope.client` package holds `LocalClient`, an in-process client that runs queries through a database `Connector`; `SCOPEAPIClient` is the abstract base ("a future `RemoteClient`" is mentioned, none exists). There is no HTTP client for the OXP API in it.
- **Consequence**: `oxp-client` (a generated HTTP client with `Client`, `asyncio_detailed` calls, `UNSET`, `UnexpectedStatus`) has no drop-in equivalent. The spec's FR-001 ("only client for the OXP API") and Assumption 1 do not hold literally.
- **What it does give**: pydantic models for exactly the data RADAR exchanges: `scope.models.realtime_events` (`RealtimeEventPage`, `RealtimeEventQuery`) and `scope.models.cognition_store` (`StoreItemRequest`, `StoreItem`, `StoreMetadata`, `StoreFilter`). The HTTP routes those models serve are in the wheel: `GET /api/v1/realtime/sessions/{session_id}/events`, `POST` and `GET /api/v1/cognition-store/store` (router prefixes in `scope/api/cognition_fabric.py`).

## R2 — How RADAR uses the package

- **Decision**: depend on `ioc-scope-api==1.2.0` for its **models**, and call the OXP/SCOPE HTTP API with `httpx` (already a dependency) through one small module, `ioc_radar/scope_api.py`, that replaces the `oxp_client` imports in `checker.py`, `store.py` and `detection/service.py`.
- **Rationale**: it honors the request (the public package replaces `oxp-client`, no private registry), keeps RADAR a pure HTTP consumer with its existing deadline, no-redirect and failure-reason rules, and keeps every test's `httpx.MockTransport` injection. The shared models give the request and response shapes from the service's own source of truth.
- **Alternatives rejected**:
  - `LocalClient`: needs ClickHouse and Neo4j connection settings and credentials inside RADAR, bypasses the OXP API, breaks "endpoints never trigger an OXP check" isolation and the "no credentials in config" constraint.
  - Hand-written models and no package: ignores the request.
  - `uv pip install --no-deps` to avoid the heavy tree: breaks `uv sync --frozen` and the lock-file guarantee.
- **Open for the user**: if a `RemoteClient` is expected in a later `ioc-scope-api`, this module is the single place to swap. Flagged in the report.

## R3 — Dependency weight

- Runtime requires of the package: `clickhouse-connect`, `fastapi>=0.129`, `ioc-scope-ontology[models,verify]>=1.1.0`, `neo4j`, `numpy`, `packaging`, `pydantic-settings>=2.13.1`, `python-dotenv`, `redis`, `requests`, `ruff<=0.15.22`, `sqlalchemy`, `uvicorn>=0.41`. Extras (`cognition-fabric`, `latent-space`, `clickhouse-sqlalchemy`) are not requested.
- `scope/__init__.py` loads lazily and `scope/models` has no package `__init__`, so importing the two model modules pulls only pydantic.
- **Decision**: accept the weight (the spec asks for it) and **measure** it (FR-016): image size, build time, start-up, idle memory, before and after. Record in `quickstart.md` results table at implementation.
- **Risks to check at lock time**: `ruff<=0.15.22` against the dev group's `ruff>=0.6` (compatible); `fastapi`, `uvicorn` and `pydantic-settings` floors rising (RADAR's own floors are lower, so only the lock changes); `pip-audit` now sees the whole tree (FR-017).
- Import name `scope` must not collide with anything in RADAR (checked: no `scope` module in `ioc-radar/src`).

## R4 — Request and error mapping from `oxp-client`

| `oxp-client` | Replacement in `scope_api.py` |
|---|---|
| `Client(base_url, timeout, follow_redirects, httpx_args)` | `ScopeApi` wrapping `httpx.AsyncClient`, redirects off, same timeout rule, `transport` injectable for tests |
| `session_events.asyncio_detailed(...)` → `RealtimeEventPage` | `get_session_events(session_id, start_event_id=None, limit)` → `scope.models.realtime_events.RealtimeEventPage` |
| `create_store_item.asyncio_detailed(body=StoreItemRequest)` | `create_store_item(StoreItemRequest)` → `StoreItem` or status |
| `list_store_items.asyncio_detailed(ce_id, namespace, key, metadata_session_id)` | `list_store_items(...)` → `list[StoreItem]`, query keys `ce_id`, `namespace`, `key`, `metadata.session_id` |
| `UNSET` | `None`, with the parameter left out of the query |
| `UnexpectedStatus` / `response.status_code` | `ScopeStatusError(status_code)`; reasons stay `HTTP <code>` or class name |

The exact paths, query parameter names and body shapes are copied from the generated `oxp_client` code **before** it is removed, then asserted in tests and confirmed in the full stack (R7).

## R5 — Removing Artifactory support

Everything found by `git grep` outside `specs/` and `docs/migrations/`:

- `ioc-radar/pyproject.toml`: the `[[tool.uv.index]] outshift-pypi` block and `[tool.uv.sources]`; `uv.lock` regenerated.
- `ioc-radar/Dockerfile`: two `--mount=type=secret` pairs, header comment; builder stays `uv==0.5.26`.
- `ioc-radar/docker-compose.yml` and root `docker-compose.yml` (if present): `build.secrets` and the top-level `secrets` entries.
- `scripts/bash/stack.sh`: the `~/.netrc` reader, the credential preflight and export, the help text; `scripts/bash/test-stack.sh`: the cases at lines ~518-570 and the stub log of `ARTIFACTORY_USERNAME`; replaced by one case proving `up` needs no registry credentials.
- `ioc-radar/scripts/smoke-container.sh`: lines ~50-67.
- `.github/workflows/ci.yml`: `UV_INDEX_OUTSHIFT_PYPI_*` env and the `pip-audit` comment.
- `.env.example` and `ioc-radar/.env.example`: `ARTIFACTORY_*`.
- Docs: `ioc-radar/README.md` registry section, `CLAUDE.md` "Registry access" line.
- **Decision**: ignore leftover `ARTIFACTORY_*` variables silently (nothing reads them). Add the old names to the naming check so tracked files cannot bring them back.

## R6 — Submodule replacement

- Upstream `ioc-project/scope` is public, default branch `main`, HEAD `6f7bab7df6e0f1f06fa9146b6d97b086f5435acc` at the time of research. The pinned commit is re-read at implementation.
- Exporter path confirmed: `integrations/cognition-fabric/event-exporter` (`Dockerfile`, `config.yaml`, `cmd`, `internal`, `go.mod`, `README.md`, `.env.template`).
- **Parity with the old exporter**: the event schema `internal/otlp/realtime-client-event.schema.json` is **byte-identical**. `Dockerfile`, `config.yaml` and `.env.template` differ only by license header lines; `go.mod` differs by the license header and the module name (`oxp-event-exporter` → `ioc-event-exporter`). No interface change. Source under `cmd` and `internal` is compared again at the pinned commit (task in plan).
- **Decision**: submodule path `scope/`, so the exporter is `scope/integrations/cognition-fabric/event-exporter` and the schema `scope/integrations/cognition-fabric/event-exporter/internal/otlp/realtime-client-event.schema.json`.
- **Cost note**: the `scope` repository is much larger than the old submodule; a shallow submodule (`shallow = true` in `.gitmodules`) is used if the existing ones allow it. The Docker build context stays the exporter folder only.
- The old submodule's other content (OXP API, workers) was never used by RADAR; the platform comes from `cognition-fabric`.

## R7 — Verification strategy

1. Unit and integration tests keep their assertions; imports and client construction are re-pointed (FR-005). New contract tests pin the paths, query keys and bodies of `scope_api.py` against the models.
2. A model-compatibility test loads a recorded OXP page and store item through the `scope.models` classes (catches field differences from `oxp-client`'s models).
3. `scripts/bash/test-stack.sh` fixtures follow the new submodule path; the registry cases are removed.
4. Full stack (`make stack-up`, Docker Desktop): RADAR reads events from the platform's API and writes `ioc.ce.radar.*` items. This is the only check that the routes match the deployed platform; if the platform serves different paths, record them and adjust `scope_api.py`.
5. Measurements for FR-016.
6. New check `scripts/bash/check-no-old-name.sh` entries: `oxp-client`, `oxp_client`, `outshift-pypi`, `ARTIFACTORY_`, `UV_INDEX_OUTSHIFT_PYPI`, `ioc-scaling-oxp` (self-test updated).

## R8 — OXP renamed to SCOPE (clarification 2026-11-27)

- **Decision**: full rename now, no aliases (spec FR-018 to FR-021). Chosen over terminology-only (keeps old external names) and over rename with a transition period.
- **Names RADAR owns that change**: `IOCCE_OXP_API_BASE_URL`, `IOCCE_OXP_VERIFY_TLS` (and any other `IOCCE_OXP_*`), metrics `oxp_up`, `oxp_last_success_timestamp_seconds`, `oxp_checks`, `oxp_check_duration_seconds`, health field `oxp` / `OxpHealth` / `OxpStatus`, `OxpChecker`, task name `oxp-checker`, `FakeOxp` and `tests/fake_oxp.py`, stack script `OXP_URL`, compose and `.env.example` entries, docs.
- **Names that stay**: the platform's `oxp-api` service host (`deploy/docker-compose.cf-overrides.yml`, defined by `cognition-fabric`) and anything inside submodules; historical `specs/` and `docs/migrations/`. The old submodule and its package names go away by the other parts of this feature.
- **Fail-fast rule**: with `IOCCE_SCOPE_API_BASE_URL` unset, the required-setting error names the new variable; the old name is never read.
- **Operator impact**: dashboards, alerts and any reader of the health `oxp` field must be updated; listed in the migration note. The generated `StoreItem` and event contents do not mention OXP, so stored data is unaffected (db-migration stays a no-op).
- **Guard**: the naming check forbids the old names with an explicit allowlist, so the rename cannot regress.
