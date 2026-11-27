# Migration 015: ioc-scope-api package, scope submodule, OXP renamed to SCOPE

Feature spec: [specs/015-ioc-scope-api-client/spec.md](../../specs/015-ioc-scope-api-client/spec.md).

## Baseline

Taken on branch `feat/015-ioc-scope-api-client` before any change (2026-11-27).

- `cd ioc-radar && uv run --frozen pytest -q`: 1225 passed, 1 skipped.
- Old client: `oxp-client==0.2.0` from the private registry `outshift-pypi`.
- Request facts of the old generated client (what `scope_api.py` must reproduce):

| Call | Method and path | Query keys | Body |
|---|---|---|---|
| session events | `GET /api/v1/realtime/sessions/{session_id}/events` (session id URL-quoted, `safe=""`) | `start_event_id` and `limit` as used by RADAR (also available: `tenant_id`, `mas_id`, `start_time`, `end_event_id`, `categories`, `event_types`); keys with an unset or `None` value are dropped | none |
| create store item | `POST /api/v1/cognition-store/store` | none | `StoreItemRequest.to_dict()` as JSON, `Content-Type: application/json`; unset fields omitted |
| list store items | `GET /api/v1/cognition-store/store` | `key`, `ce_id`, `namespace`, `type`, `metadata.mas_id`, `metadata.session_id`, `metadata.trace_id`, `metadata.span_id`, `metadata.tag`; unset dropped | none |

## Dependency change

`ioc-radar/pyproject.toml`: `oxp-client==0.2.0` (private registry) is replaced by `ioc-scope-api==1.2.0` (public PyPI, no extras). The package is the SCOPE backend: its `scope.client` is database-backed, so RADAR uses only its types (`scope.models.realtime_events`, `scope.models.cognition_store`) and makes the HTTP calls in `ioc_radar/scope_api.py`. Importing those two modules loads only pydantic (about 0.1 s, none of the database drivers).

`uv.lock` after the change: removed `oxp-client`; added `ioc-scope-api`, `ioc-scope-ontology`, `clickhouse-connect`, `neo4j`, `numpy`, `redis`, `requests`, `sqlalchemy`, `rdflib`, `pyshacl`, `owlrl`, `lz4`, `pytz`, `tzdata`, `urllib3`, `charset-normalizer`, `html5rdf`, `prettytable`, `pyparsing`, `wcwidth`, `backports-zstd`; `ruff` in the dev group moved from 0.17.0 to 0.15.22 because the package requires `ruff<=0.15.22` at runtime.

Image: `ioc-scope-api` requires the `ruff` linter at runtime, which put `/app/bin/ruff` in the image and failed the smoke test's "no dev tools" check. RADAR imports only the package's model modules, so the Dockerfile uninstalls `ruff` from the builder's virtual environment after the sync (`uv pip uninstall`); the check itself is unchanged.

Behaviour kept (tests unchanged apart from the renamed names and the client construction): only a 200 with a parseable body is a success, anything else is `HTTP <status>` (an unparseable 200 is reported as `HTTP 200` and marks SCOPE unreachable), redirects are not followed, reasons never hold a body, URL or credential, `None` values inside a stored `value` are sent as given.

Differences absorbed in `scope_api.py`: the package's types reject unknown fields, so store reads drop keys the types do not know instead of failing; events are plain dicts (`RealtimeEventPage.events`).

Test changes that are not a pure rename: `test_library_error_reason_is_class_name_only` now raises a `RuntimeError` carrying a secret (the old test raised the old library's `UnexpectedStatus`); the same property is asserted (`unexpected error: <ClassName>`, no message text). `test_tls_verify_flag_is_passed_to_client` reads `client.verify_tls` instead of the old library's private `_verify_ssl`. The health contract test reads `ioc-radar/tests/contract/health_report.openapi.yaml`, a copy of `specs/001-oxp-health-monitor/contracts/openapi.yaml` with the field renamed, because earlier specs are history and not edited.

## Measurements

Before: measured with the pre-change image (`docker build --no-cache`, registry credentials from `~/.netrc`); start-up is the time until `GET /health` answers on a fresh container, idle memory is `docker stats` after 15 s idle. After: measured the same way on a cold build of the finished tree (T044); none of the package's database drivers is imported at run time (`neo4j`, `clickhouse_connect`, `sqlalchemy`, `numpy`, `redis` are installed but not loaded).

| Metric | Before | After |
|---|---|---|
| Image size | 296 MB | 493 MB (+197 MB, from the package's dependency tree; 529 MB before `ruff` was removed from the image) |
| Image build time, cold cache | 89 s | 71 s (no registry round trips) |
| Start-up until `/health` answers | 0.94 s | 1.09 s (1.18 s in the first run) |
| Idle resident memory | 57 MiB | 63.5 MiB (53.6 MiB in the first run; the spread between runs is about as large as the difference) |
| `/health`, `/metrics`, `/callback` p99 (300 sequential requests each, local container) | not measured with this method | 4.0 ms, 6.5 ms, 8.1 ms (p50 about 2 ms; target < 1 s) |
| Sustained events per second | existing load test `tests/integration/test_collection_under_load.py`, passing | same test, passing (target 100/s) |

## Renamed names

OXP is now SCOPE everywhere RADAR owns a name. No aliases: the old names are not read or exported.

| Old | New | Kind |
|---|---|---|
| `IOCCE_OXP_API_BASE_URL` | `IOCCE_SCOPE_API_BASE_URL` | environment variable (required) |
| `IOCCE_OXP_VERIFY_TLS` | `IOCCE_SCOPE_VERIFY_TLS` | environment variable |
| `oxp_api_base_url`, `oxp_verify_tls` | `scope_api_base_url`, `scope_verify_tls` | settings fields |
| `oxp_up` | `scope_up` | metric |
| `oxp_last_success_timestamp_seconds` | `scope_last_success_timestamp_seconds` | metric |
| `oxp_checks_total` | `scope_checks_total` | metric (label `outcome` unchanged) |
| `oxp_check_duration_seconds_{bucket,count,sum}` | `scope_check_duration_seconds_{bucket,count,sum}` | metric |
| `/health` field `oxp` | `scope` | response field (`status`, `last_check_at`, `reason` unchanged) |
| `OxpStatus`, `OxpHealth`, `HealthState.oxp_status` | `ScopeStatus`, `ScopeHealth`, `HealthState.scope_status` | code |
| `OxpChecker`, task `oxp-checker` | `ScopeChecker`, task `scope-checker` | code |
| start-up log `oxp_api=` | `scope_api=` | log text |
| `tests/fake_oxp.py`, `FakeOxp` | `tests/fake_scope.py`, `FakeScope` | test support |
| `OXP_URL` (stack script and `make stack-store-query`) | `SCOPE_URL` | environment variable |

Not renamed because other projects (or history) own the name: the `oxp-api` service of `cognition-fabric/deploy/docker-compose.yml` (and the host `oxp-api` in the stack files that refer to it), the `OXP_INFRA_PLATFORM` setting of `cognition-fabric/.env`, the `cisco-eti/oxp/...` container image path used in a test fixture, and the folder names of earlier specs. These are the allowlist entries of `scripts/bash/check-no-old-name.sh`.

## Submodule inventory

`ioc-scaling-oxp/` is replaced by `scope/` (`https://github.com/ioc-project/scope`). The exporter lives in `scope/integrations/cognition-fabric/event-exporter`; the old path was `ioc-scaling-oxp/event-exporter`. The old submodule's other content (API and workers) was never used by RADAR; the platform comes from `cognition-fabric`.

Parity of the exporter (old submodule at `a646554` against `scope` at `6f7bab7`, license header lines and blank lines ignored):

- `internal/otlp/realtime-client-event.schema.json` and `go.sum` are byte-identical.
- `config.yaml`, `Dockerfile` and `.env.template` differ only by license header lines.
- Go sources differ only by the module name in import paths (`oxp-event-exporter` became `ioc-event-exporter`, also in `go.mod`); `README.md` differs in wording.
- The image built from the new folder has the same size (35.3 MB) as the previous one, and its Compose build context resolves to the new path.
- `cmd/` and `internal/` of the exporter are unchanged between the `package-v1.2.0` tag and the pinned commit.

References moved (old, new):

| File | What | Old | New |
|---|---|---|---|
| `ioc-radar/src/ioc_radar/config.py` | default schema path | `../ioc-scaling-oxp/event-exporter/internal/otlp/...schema.json` | `../scope/integrations/cognition-fabric/event-exporter/internal/otlp/...schema.json` |
| `ioc-radar/.env.example` | `IOCCE_EVENT_SCHEMA_PATH` | same as config | same as config |
| `ioc-radar/tests/conftest.py` | schema for the tests | `ioc-scaling-oxp/event-exporter/...` | `scope/integrations/cognition-fabric/event-exporter/...` |
| `ioc-radar/Dockerfile`, `Dockerfile.dockerignore` | schema copied into the image, build comment | `ioc-scaling-oxp/event-exporter/...` | `scope/integrations/cognition-fabric/event-exporter/...` |
| `ioc-radar/scripts/smoke-container.sh` | schema path, fetch hint, header | `ioc-scaling-oxp` | `scope` |
| `docker-compose.yml` | exporter build context, comment | `ioc-scaling-oxp/event-exporter` | `scope/integrations/cognition-fabric/event-exporter` |
| `scripts/bash/stack.sh` | submodule file check | `ioc-scaling-oxp/event-exporter/Dockerfile` | `scope/integrations/cognition-fabric/event-exporter/Dockerfile` |
| `scripts/bash/test-stack.sh` | fixtures, new cases for a missing `scope` and a stale old directory | `ioc-scaling-oxp/...` | `scope/integrations/cognition-fabric/event-exporter/...` |
| `scripts/bash/check-no-old-name.sh` | submodule exclusion | `:!ioc-scaling-oxp` (removed) | `:!scope` |
| `deploy/event-exporter-rules.yaml` | link to the exporter readme | `ioc-scaling-oxp/event-exporter/README.md` | `scope/integrations/cognition-fabric/event-exporter/README.md` |
| `.gitmodules` | submodule entry | `ioc-scaling-oxp` (`cisco-eti/ioc-scaling-oxp`) | `scope` (`ioc-project/scope`) |
| `README.md`, `ioc-radar/README.md`, `CLAUDE.md` | statements about the submodule | `ioc-scaling-oxp` | `scope` |
| `.github/workflows/ci.yml` | the `test` job reads the schema | no submodule step (the job checked out without submodules) | `git submodule update --init --depth 1 scope` before the install; only `scope` is fetched (public repository, no token) |

The CI step was checked only as far as it can be from a workstation: the workflow parses and a depth-1 fetch of the pinned commit by SHA works. It first runs on the pull request.

## Pinned scope commit

`6f7bab7df6e0f1f06fa9146b6d97b086f5435acc` (2026-11-26, `feat(ontology): neurosymbolic layer ontology (#47)`), the head of `main` when the submodule was added; `git describe` reads `package-v1.2.0-1-g6f7bab7`, one commit after the tag of the `ioc-scope-api` 1.2.0 release. Chosen because the exporter folder is identical at the tag and at this commit, and `main` is what the other submodule (`cognition-fabric`) follows. The submodule is read only; its tracked files are never edited here.

## Operator actions

1. Replace `IOCCE_OXP_API_BASE_URL` with `IOCCE_SCOPE_API_BASE_URL` (and `IOCCE_OXP_VERIFY_TLS` with `IOCCE_SCOPE_VERIFY_TLS`) in every `.env`, compose override and orchestrator manifest. With only the old name set, RADAR exits at start-up naming `scope_api_base_url`.
2. Update Prometheus rules, dashboards and alerts that use the `oxp_*` metrics to the `scope_*` names in the table above. The old series disappear; there is no overlap period.
3. Update anything that reads `GET /health`: the `oxp` field is now `scope`.
4. `make stack-store-query` takes `SCOPE_URL` instead of `OXP_URL`.
5. Registry credentials (`ARTIFACTORY_*`) are no longer needed or read (feature 015, user story 2).

## Verification results

Quickstart steps, run on a machine with no registry variables and `~/.netrc` not read by anything in the repository:

| Step | Result |
|---|---|
| 1. Submodules | `git submodule status` lists `scope` (`6f7bab7`) and `cognition-fabric`; no `ioc-scaling-oxp`. Done. |
| 2. Install | `uv sync --frozen` works; `uv pip show ioc-scope-api` reports 1.2.0; `oxp-client` is not installed. Done. |
| 3. Tests and lint | `uv run ruff check .`, `ruff format --check .`, `mypy` (strict), `pytest --cov=ioc_radar --cov-fail-under=80`: 1262 passed, 1 skipped, coverage 96.5%. `make ci`: all lint checks passed. `scripts/bash/test-stack.sh`: 235 passed. Naming check and its self-test pass. Done. |
| 4. Image | `docker build -f ioc-radar/Dockerfile .` with no `--secret`; `ioc-radar/scripts/smoke-container.sh`: all 14 checks ok. Done. |
| 5. Full stack | Not done as written. The stack on the machine was already running (platform plus the previous RADAR build), so it was not recreated. Instead the new `scope_api.py` was run read-only against the live SCOPE API (`localhost:8081`): it read the items the previous build had written (`input`, `state`, `output`), paged 231 real events (64-hex ids, inclusive resume from a real cursor, `has_more`), got an empty page for an unknown session and a 422 for a malformed `start_event_id`. The exporter builds from `scope/integrations/cognition-fabric/event-exporter` (35.3 MB, as before). Still to do: `make stack-up` with the new build and a traced run (`make stack-experiment`, which calls the model gateway). |
| 6. Old variables harmless | `scripts/bash/test-stack.sh` cases `test_36` and `test_37` (retired registry variables and a `.netrc` set: no error, not mentioned, not read). The retired `IOCCE_OXP_*` names fail fast naming the new variable (`tests/unit/test_config.py`). Done. |
| 7. Search | `scripts/bash/check-no-old-name.sh` prints nothing; the only matches of the registry names are in the check script and its self-test, which are excluded by design. Done. |

Also not exercised: a write by the new build read back by the previous build. The request body is byte-equal to the one the previous client sent (`tests/unit/test_store_item_body_compat.py` against recordings made from the previous client), so the store sees the same request.

## Left behind

- `cognition-fabric` is untouched (its tracked files are never edited). Its own legacy names (the `oxp_*` volume keys, `OXP_API_URL` in the demo CE) are not referenced here, so the naming check needs no allowlist entry for them.
- The folder names and contents of earlier specs and this migration note still say OXP (history).
- The running stack on the developer machine still runs the previous RADAR build until `make stack-up` rebuilds it. After that, update dashboards and alerts as listed under "Operator actions".
- CI: the removal of the registry settings and the new `schema-drift` workflow are untested until the pull request runs.
- The package's other capabilities (its database-backed `LocalClient`, the backend API) are not used; if a remote client appears in a later `ioc-scope-api`, `ioc_radar/scope_api.py` is the one place to change.

## cognition-fabric bump (`a5d8370` to `36ffa6d`)

The platform renamed its stack from OXP to SCOPE, so this repository followed it:

| Upstream change | Done here |
|---|---|
| Service `oxp-api` is now `ioc-analytics-api` (still host port 8081) | `IOCCE_SCOPE_API_BASE_URL` is `http://ioc-analytics-api:8000` in `deploy/docker-compose.cf-overrides.yml` and both `.env.example` files; `scripts/bash/stack.sh` (required services, port table, 404 message) and `scripts/bash/test-stack.sh` use the new name. Anyone with an `.env` that sets the old host must change it. |
| The platform compose defines the event exporter (published image) and puts it on the collector's logs pipeline | Our own `event-exporter` service, its `build:` and `deploy/otel-collector-config.yaml` (with the collector mount) are removed. `stack.sh` still points the exporter at `deploy/event-exporter-rules.yaml` through `EVENT_EXPORTER_CONFIG_FILE`. |
| Platform variables `OXP_INFRA_PLATFORM`, `CLARIS_WORKER_PLATFORM` are now `SCOPE_INFRA_PLATFORM`, `SCOPE_WORKER_PLATFORM` | README names the new ones; the allowlist entries for the old names are removed. |
| Removed upstream: the extra workers, `noa-trip-planner`, the enforcement proxy; added `ioc-scale-db-init` | Comments and the "sample app is not started" assertion removed. |

Consequence: the exporter now follows `SCOPE_EVENT_EXPORTER_IMG_TAG` (default `latest`), not the pinned `scope` commit, while the CE validates against its vendored copy of the schema (see the next section). Pin the tag in `cognition-fabric/.env` if the two must not drift.

## Schema vendored, `scope` submodule removed

The only file RADAR used from the `scope` submodule was the event schema
(`integrations/cognition-fabric/event-exporter/internal/otlp/realtime-client-event.schema.json`, 9 KB, byte-identical to the one the exporter validates against). The submodule is gone; the file lives in `ioc-radar/schema/` (source commit in `ioc-radar/schema/README.md`).

| Where | Change |
|---|---|
| `ioc-radar/src/ioc_radar/config.py`, `.env.example`, `README.md` | `IOCCE_EVENT_SCHEMA_PATH` default is `schema/realtime-client-event.schema.json` |
| `ioc-radar/Dockerfile`, `Dockerfile.dockerignore` | copy `ioc-radar/schema/...`; no submodule in the build context |
| `ioc-radar/tests/conftest.py`, `scripts/smoke-container.sh` | read the vendored file |
| `scripts/bash/stack.sh`, `test-stack.sh` | `SUBMODULE_FILES` lists only `cognition-fabric`; tests 32b/32c adjusted |
| `.github/workflows/ci.yml` | the `fetch the scope submodule` step is removed |
| `scripts/bash/check-no-old-name.sh` | the `:!scope` exclusion is removed |
| `.gitmodules` | only `cognition-fabric` remains |

Drift: `scripts/bash/check-schema-drift.sh` compares the copy with the `main` branch of `ioc-project/scope` and exits 1 on a difference (2 if the upstream cannot be fetched). It runs in `.github/workflows/schema-drift.yml` twice a week (Monday and Thursday) and on pull requests touching the schema, and as `make ci-schema`. A red run means the SCOPE repository changed the schema: copy the new file, update the source commit and re-run the callback tests.
