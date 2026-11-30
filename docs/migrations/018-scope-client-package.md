# Migration 018: ioc-scope-api replaced by ioc-scope-client

Feature spec: [specs/018-scope-client-package/spec.md](../../specs/018-scope-client-package/spec.md).

## Baseline

Taken on branch `feat/018-scope-client-package` before any change (2026-11-30).

- `cd ioc-radar && uv run pytest -q --cov=ioc_radar`: 1262 passed, 1 skipped, 97% total coverage (`scope_api.py` 95%, `store.py` 92%).
- Dependency: `ioc-scope-api==1.2.0` (models only; its client is database-backed). `uv pip list`: 75 packages in the development environment; `ruff` 0.15.22 and `ioc-scope-ontology` 1.1.0 came with it.
- Image (`docker build --no-cache -f ioc-radar/Dockerfile .`): 493 MB, cold build 23.7 s, 57 installed distributions in the image.
- Wire format to reproduce: unchanged from the table in [015](015-ioc-scope-api-and-scope-submodule.md#baseline) (session events GET with `limit` and optional `start_event_id`; store write POST of the request model as JSON with unset fields omitted; store list GET with `ce_id`, `namespace`, `key`, `metadata.session_id`). `ioc-scope-client` is the same generated-client style as the `oxp-client` whose requests that table records.

## Measurements

| | Before | After |
|---|---|---|
| Tests (passed / skipped) | 1262 / 1 | 1281 / 1 |
| Coverage | 97% | 97% (`scope_api.py` 100%, `store.py` 92%) |
| Installed packages, dev environment | 75 | 60 |
| Installed distributions in image | 57 | 37 |
| Image size | 493 MB | 296 MB |
| Cold build time (`--no-cache`, base layers already pulled) | 23.7 s | 10.4 s |

## Dependency set

`ioc-radar/pyproject.toml`: `ioc-scope-api==1.2.0` replaced by `ioc-scope-client==0.2.0` (public PyPI; `httpx<0.29`, `attrs`). `httpx` stays 0.28.1.

`uv.lock`: 1 package added (`ioc-scope-client`), 21 removed: `ioc-scope-api`, `ioc-scope-ontology`, `clickhouse-connect`, `neo4j`, `numpy`, `redis`, `requests`, `sqlalchemy`, `rdflib`, `owlrl`, `pyshacl`, `html5rdf`, `lz4`, `backports-zstd`, `charset-normalizer`, `prettytable`, `pyparsing`, `pytz`, `tzdata`, `urllib3`, `wcwidth`. Development environment: 75 to 60 packages. `ruff` remains only through the dev group.

Typing: `scope_client` 0.2.0 ships `py.typed`, so the mypy `follow_untyped_imports` override for `scope.models.*` is deleted, not repointed.

## Left behind

- The Dockerfile step that uninstalled `ruff` (needed only by `ioc-scope-api`) is deleted; the container smoke test (`ioc-radar/scripts/smoke-container.sh`) passes and finds no `ruff` in the image.
- Design change from the first plan: `scope_api.py` does not call the generated `asyncio_detailed` functions. They parse inside the call and lose the status of a malformed 422 body. The module checks the status first on the package client's HTTP client and parses with the models' `from_dict`. The generated parsers also cast without checking types (a string `has_more` was accepted), so `session_id` and `has_more` are checked in the module.
- The store write posts `StoreItemRequest.to_dict()`; its body matches the recorded fixtures of the old client byte for byte (`tests/unit/test_store_item_body_compat.py`).
- `scripts/bash/check-no-old-name.sh` covers the previous project name, not package names, so it has no guard for `ioc-scope-api`; the sweep `git grep -n -E "ioc-scope-api|scope\.models"` outside `specs/` and `docs/migrations/` finds only deliberate history in `CLAUDE.md` and a spec path in a test docstring.
- `make ci`: markdown, yaml, python, schema, license, docs and json checks pass; `ci-compose` fails because the upstream `ioc-project/cognition-fabric` `.env.example` and platform files changed (the vendored files are untouched by this feature).
- `pip-audit` finds one issue, `opentelemetry-api` 1.45.1 (CVE-2026-126360, fixed in 1.45.2); the version is the same in the lock before this feature. Not silenced.
- Not run: the full-stack check against the real SCOPE API (`make stack-up`, `make stack-experiment`) and the throughput check, which need the platform images and a model credential.
