# Implementation Plan: Experiment HTTP Service

**Branch**: `feat/024-experiment-http-service` | **Date**: 2026-12-14 | **Spec**: [spec.md](spec.md)
**Builds on**: feature 023 (the one-shot `mad-attack-env` service and its limits with the enforcement proxy).

## Summary

Add a small HTTP service package to `mad_attack_env` (`experiment_service/`, console script `mad-attack-service`). It is a long-lived server that reports `/ready`, lists experiments, and starts a run by name. Each run is the CLI itself, started as a child process (`python -m runners.cli mad ...`), so behaviour, artifacts and traces are identical by construction, and cancel and stop are plain signals. A new image target `service` runs it read-only, with no volumes, on tmpfs scratch space, with a readiness healthcheck, matching the shape of the NOA demo services. In the stack the experiment service replaces the one-shot container: `make stack-experiment` starts it on demand, runs the experiment through it with a small in-container client, and copies the artifacts back to `mad_attack_env/output`. Whether the enforcement proxy can then enroll it is a bounded live spike at the end. Details: [research.md](research.md), [contracts/http-api.md](contracts/http-api.md).

## Technical Context

**Language/Version**: Python 3.12 (the `mad_attack_env` project; `requires-python >=3.12`), Bash 3.2 for `scripts/bash/stack.sh`, Docker Compose 2.24+
**Primary Dependencies**: standard library only for the server and client (`http.server`, `subprocess`, `threading`, `tarfile`, `hmac`, `json`); no new package, so `uv.lock` does not change
**Storage**: none durable; run records as small JSON files in scratch space (`/tmp`), artifacts under the experiment's own output folder (a tmpfs in the governed form)
**Testing**: pytest in `mad_attack_env/tests/` (server on an ephemeral port, a fake child command for run tests, no model calls); `scripts/bash/test-stack.sh` for the stack flow; a live 2-sample run and the proxy spike
**Target Platform**: Linux container (`python:3.12-slim`), developed on macOS (Docker Desktop)
**Project Type**: library/service inside a standalone project (own `pyproject.toml`, tests, CI job) plus stack tooling
**Performance Goals**: `/ready` and start reply < 1 s; ready within 15 s of start (SC-001, SC-002)
**Constraints**: one run at a time; cancel within 30 s; no prompt/reply text or credentials in the service's own logs or responses; request body cap 16 KiB; named experiments only; the CLI and its image target stay unchanged
**Scale/Scope**: one caller at a time, a handful of runs of history; about 6 endpoints, 5 modules, one Dockerfile stage, one Compose file, one `stack.sh` flow

## Constitution Check

| Principle | Status |
|---|---|
| I Specs as source of truth | Pass: spec 024 precedes code; plan amends two spec points found while planning (artifact download protected; restart behaviour) |
| III Test-first | Pass: each module's tests are written first (tasks order) |
| V Security | Pass: token (constant-time compare) on start, cancel and artifacts; named experiments only, no path or config from callers; artifacts (prompt text) protected; no secrets in image or logs; no Docker socket; non-root |
| VI Simplicity | Pass with one note: standard library instead of a web framework (research R2), child process instead of an in-process runner refactor (R1); no dependency added |

Re-check after design: pass; no Complexity Tracking entries.

## Project Structure

```text
specs/024-experiment-http-service/
├── plan.md  research.md  data-model.md  quickstart.md
├── contracts/http-api.md
└── tasks.md                              # /speckit.tasks

mad_attack_env/
├── experiment_service/                   # NEW package
│   ├── __init__.py
│   ├── __main__.py                       # python -m experiment_service  (console script mad-attack-service)
│   ├── app.py                            # HTTP routing, auth, limits, JSON errors
│   ├── runs.py                           # RunManager: one active run, child process, states, signals, records
│   ├── experiments.py                    # name -> config path (bundled + baked stack configs)
│   ├── artifacts.py                      # tar stream of a run's files, path-safe
│   ├── client.py                         # in-container client used by stack.sh (start/follow/cancel/artifacts)
│   └── settings.py                       # env settings, readiness checks
├── tests/test_service_*.py               # NEW
├── Dockerfile                            # stages: deps, runtime, service (new), cli (last, = today's image)
├── docker-compose.service.yml            # NEW (replaces docker-compose.stack.yml): no include, no volumes
└── pyproject.toml                        # + package "experiment_service", + script mad-attack-service

docker-compose.yml                        # include the service file (as docker-compose.stack.yml today)
scripts/bash/stack.sh, test-stack.sh      # experiment via the service; artifacts fetch; token
Makefile, docs/, CLAUDE.md, docs/migrations/024-experiment-http-service.md
```

**Structure Decision**: the package sits next to `runners/` in the standalone project so the project's own CI (ruff, mypy, vulture, pytest) covers it; stack-specific wiring stays in the repository root files, as in feature 023.

## Spike (last phase, go/no-go)

Enrollment by the proxy: the service file has no `include`, no `volumes`, a healthcheck and is long-lived, which are the constraints feature 023 found. Open points: the operator's handling of the root project (`include`), egress routes for the model gateway, collector and management API, and whether the operator creates or adopts the container. The spike runs the launcher with the service file as the application, records what it accepts and stops at the first blocker that needs an upstream change. Its result goes to the migration note either way (SC-007).
