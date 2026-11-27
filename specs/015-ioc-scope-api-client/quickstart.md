# Quickstart: verifying feature 015

Run on a machine with **no** registry credentials: `unset ARTIFACTORY_USERNAME ARTIFACTORY_PASSWORD UV_INDEX_OUTSHIFT_PYPI_USERNAME UV_INDEX_OUTSHIFT_PYPI_PASSWORD` and move `~/.netrc` aside.

1. **Submodules**: `git submodule update --init` then `git submodule status` lists `scope` and `cognition-fabric`, and no `ioc-scaling-oxp`.
2. **Install**: `cd ioc-radar && uv sync --frozen`; `uv pip show ioc-scope-api` reports 1.2.0; `uv pip show oxp-client` fails.
3. **Tests**: from the repository root run `make ci` (lint, types, tests with the 80% floor, golden equivalence, license headers, no-old-name check, stack script tests).
4. **Image**: `docker build -f ioc-radar/Dockerfile .` from the root, without `--secret`; then `ioc-radar/scripts/smoke-container.sh`.
5. **Stack**: `make stack-up`; wait until `ioc-radar` and `event-exporter` are healthy; run the stack smoke test; confirm RADAR logs show event collection and `ioc.ce.radar.*` items are written.
6. **Old variables are harmless**: repeat step 4 with `ARTIFACTORY_USERNAME=x ARTIFACTORY_PASSWORD=y` set; the build is unchanged.
7. **Search**: `scripts/bash/check-no-old-name.sh` passes; `git grep -i -E "oxp-client|oxp_client|outshift-pypi|ARTIFACTORY_|ioc-scaling-oxp" -- . ':!specs' ':!docs/migrations'` prints nothing.

## Measurements (fill in at implementation; FR-016)

| Metric | Before | After |
|---|---|---|
| Image size | 296 MB | 493 MB |
| Image build time, cold cache | 89 s | 71 s |
| Service start-up to healthy | 0.94 s | 1.09 s |
| Idle resident memory | 57 MiB | 63.5 MiB (54 to 64 MiB across runs) |
| `/health`, `/metrics`, `/callback` p99 | not measured | 4.0 ms, 6.5 ms, 8.1 ms |
| Sustained events/s | load test passing | load test passing (100/s) |

Details and method: `docs/migrations/015-ioc-scope-api-and-scope-submodule.md`.
