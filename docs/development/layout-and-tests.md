# Layout and tests

## Repository layout

| Path | Contents |
|------|----------|
| `ioc-radar/` | The service: Python package, tests, Dockerfile, Compose file, event schema, protobuf definitions |
| `mad_attack_env/` | Standalone project that generates attack and benign debates; see [Attack experiments](../operations/experiments.md) |
| `deploy/` | The full stack's platform files (vendored), the lock file, RADAR's overrides, experiment configs in `deploy/mad_attack_env/` |
| `scripts/bash/` | Stack, drift-check, license-header and old-name scripts, with their self-tests |
| `docs/` | This site's pages; `mkdocs.yml` at the root configures it |
| `docker-compose.yml` | Root Compose project (`ioc-ce`) that includes the platform and the service |
| `specs/` | Feature specifications, plans and task lists (Speckit workflow) |
| `.github/` | Workflows and linter configuration |

## The service package

The Python package is `ioc_radar`, in `ioc-radar/src/ioc_radar/`. Its modules by job:

| Module | Job |
|--------|-----|
| `main.py` | Startup, wiring, the console script `ioc-radar` |
| `config.py` | Settings (`IOCCE_` variables) and their validation |
| `routes.py`, `callback.py`, `notification.py` | HTTP endpoints |
| `grpc_server.py`, `generated/` | The gRPC service `ioc.ce.v1.CognitionEngine` and its generated code (definitions in `ioc-radar/proto/`) |
| `registration.py` | Registration with the Cognition Fabric |
| `checker.py`, `scope_api.py` | The check loop and the SCOPE API calls |
| `sessions.py`, `events.py` | Session tracking and event validation |
| `store.py`, `state.py` | Cognition store writes and health state |
| `detection/` | Runs the detector once per due session |
| `belief_rogue_detector/` | The detector itself |
| `metrics.py` | Prometheus metrics |

For how these parts work together see [Sessions and the check loop](../detection/sessions.md).

## Absorbed projects

The detector (`belief_rogue_detector`) and the attack environment (`mad_attack_env`) used to live in a separate repository. They are now part of this one, with no submodule. The detector's tests are in `ioc-radar/tests/belief_rogue_detector`, its command-line tools in `ioc-radar/tools/detector_tools` and its documents in `ioc-radar/docs/belief-rogue-detector`. The source commit and the file mapping are in `docs/migrations/014-absorb-detector-attack-env.md`.

## Run the service tests

From `ioc-radar/`, run what the `test` job of `.github/workflows/ci.yml` runs. It needs `uv`:

```bash
cd ioc-radar
uv sync --frozen
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov=ioc_radar --cov-fail-under=80
```

The coverage floor is 80 percent. Tests are under `ioc-radar/tests/`:

| Directory | Tests |
|-----------|-------|
| `unit/` | Single modules: configuration, callback handling, the checker, the detection service |
| `contract/` | HTTP and gRPC contracts: callback, notification, health report, metrics, protobuf bindings |
| `integration/` | The service as a whole: lifecycle, burst load, outage handling, startup validation, real detector runs |
| `belief_rogue_detector/` | The detector package |

The SCOPE API is faked with `httpx.MockTransport`, so the tests need no network and no credentials.

The `mad_attack_env` project is tested separately, from its own directory: `uv sync --frozen`, `uv run ruff check .`, `uv run pytest` (the `attack-env` job).

## Golden equivalence test

`ioc-radar/tests/integration/test_golden_equivalence.py` compares the detector's output with fixtures captured before it moved into this repository (`ioc-radar/tests/belief_rogue_detector/golden`). Each session is rebuilt with a scripted model and compared as exact text, so a changed prompt, score, verdict, stored state field or state version string fails the test. The detector's prompts, schemas and state version string are pinned for this reason. Change them only on purpose, and update the fixtures together with the change.
