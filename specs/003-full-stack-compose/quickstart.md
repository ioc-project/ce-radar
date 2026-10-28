# Quickstart and Validation: Full-Stack Local Environment

## Prerequisites

- Docker Desktop on macOS with Compose 2.24 or newer and about 8 GiB of memory for Docker (see research R12)
- `docker login ghcr.io` done once (OXP images are private)
- Model gateway key and base URL

## Steps (SC-004: five steps)

```sh
git clone --recurse-submodules <repo-url> && cd ioc-governance-security-detections-ce   # 1
make stack-setup                                                                        # 2
$EDITOR ioc-scaling-oxp/.env oxp-sample-apps/noa-trip-planner/.env                      # 3
make stack-up                                                                           # 4
curl -s localhost:9100/health                                                           # 5
```

## Validation scenarios

| # | Scenario | Spec | Check |
|---|----------|------|-------|
| 1 | Config is valid | FR-001..003 | `docker compose --env-file .env config -q` exits 0 with no warnings; the merged config has no duplicate services and one publisher per host port. |
| 2 | Wiring | FR-004..006 | In merged config: sample app `OTLP_HTTP_ENDPOINT` is `http://host.docker.internal:4318`; exporter mounts the absolute path of `deploy/event-exporter-rules.yaml`; CE has `IOCCE_PORT=9100` and `IOCCE_OXP_API_BASE_URL=http://host.docker.internal:8081`; `CLICKHOUSE_DATABASE=default` everywhere. |
| 3 | Start | US1.1, SC-001 | `make stack-up` returns 0 within 10 minutes (images cached); all services running, those with healthchecks healthy. |
| 4 | CE sees OXP | US1.4 | `curl localhost:9100/health` reports the OXP API reachable. |
| 5 | Events flow | US2.1, US2.2, SC-003 | Sum `callback_events_total` (all `type` labels) from `localhost:9100/metrics`, then run `curl -s -X POST localhost:8000/ask -H 'Content-Type: application/json' -d '{"question":"Plan a 2-day trip to Lisbon","thread_id":"quickstart"}'`; the sum rises within 60 s. `docker compose logs ioc-ce-security-detections` shows accepted events. |
| 6 | CE down | US2.3 | `docker compose stop ioc-ce-security-detections`, use the app: the other services stay up and `docker compose logs event-exporter` shows failed callbacks. |
| 7 | Stop | US1.2, SC-002 | `make stack-down`: `docker ps` shows no stack containers; none of the published ports is bound (`lsof -iTCP -sTCP:LISTEN`). |
| 8 | Restart loop | US1.3, SC-006 | Run `make stack-down && make stack-up` five times; every run succeeds. |
| 9 | Persistence | US4 | Generate telemetry, `make stack-down && make stack-up`, query `SELECT count() FROM default.normalized_events` through `localhost:8123`: count preserved. `make stack-clean`, then `stack-up`: count is zero, and `$HOME/neo4j` is untouched. |
| 10 | Setup | US3 | In a fresh clone `make stack-setup` creates three files and lists blank keys; a second run changes nothing and `git status` shows no new tracked or untracked-but-unignored files in any submodule. |
| 11 | Preflight failures | US3.3, US3.4, SC-005 | Rename a submodule directory: message names it. Blank a credential: message names file and key before any container starts. Occupy port 9100 (`nc -l 9100`): message names port 9100 and the CE; no container remains. |
| 12 | Secrets | FR-011, SC-007 | `gitleaks detect` passes; `git check-ignore .env ioc-scaling-oxp/.env oxp-sample-apps/noa-trip-planner/.env` lists all three. |
| 13 | Submodules untouched | FR-013 | `git submodule status` shows no `+` or modified marker; `git -C <submodule> status --porcelain` is empty. |

## Items to verify first during implementation (from research)

1. `--env-file .env` interpolation reaches variables in included files (R6).
2. The Neo4j volume override replaces the `$HOME/neo4j` bind mounts instead of adding to them (R7).
3. `claris-api` answers `GET /healthz` on its published port 8081 (R4).
4. Collector → exporter delivery works over `host.docker.internal:4417` from the collector container (R3).

## Verification log (first implementation run, 2026-10-27, macOS, Docker Desktop 2 GiB / 2 CPUs)

| # | Scenario | Result | How |
|---|----------|--------|-----|
| 1 | Config is valid | Pass | `make test-stack` (`test_10`), no warnings |
| 2 | Wiring | Pass | `make test-stack` (`test_11`, `test_12`, `test_13`) |
| 3 | Start | Pass for the command, **not stable at 2 GiB** | `make stack-up` returned 0 in 18 s to 49 s (images cached) with 17 containers running. ClickHouse was OOM-killed (exit 137) within 1 to 3 minutes on two separate runs, RabbitMQ on one, and Neo4j kept restarting. See research R12. Re-run on a VM with about 8 GiB. |
| 4 | CE sees OXP | Pass (partial run) | CE reported `"oxp": {"status": "reachable"}` once `claris-api` had finished starting, with the 8 workers stopped to free memory. |
| 5 | Events flow | Pass (partial run) | `scripts/bash/verify-events.sh`: `callback_events_total` 0 to 2 (`llm.started`, `llm.completed`) within seconds. Run with the workers stopped and ClickHouse restarted. The app had no valid gateway key; it still emitted LLM events. |
| 6 | CE down | Pass | Other services stayed up; exporter logged `callback to http://host.docker.internal:9100/callback failed: ... connection refused`. |
| 7 | Stop | Pass | 0 containers, none of the 13 ports bound, networks removed, volumes kept. |
| 8 | Restart loop | Pass | Five `stack-down` + `stack-up` cycles, 48 to 49 s each. Not checked for stability after each start. |
| 9 | Persistence | Pass | 14 rows before and after `stack-down` + `stack-up`; `stack-clean` removed 5 volumes, count went 21 to 0; `$HOME/neo4j` unchanged (mtime and tree). |
| 10 | Setup | Pass (fixture) | `make test-stack` (`test_30`, `test_31`). Live: a second `make stack-setup` reported `kept` for all three files. Creation from templates on the real tree was not run because the files already existed. |
| 11 | Preflight failures | Pass | Live: blank credentials (names each `file: KEY`, no values), port 9100 occupied (names port and CE, no containers started). Missing submodule: fixture tests only; the real submodule directory was not renamed. |
| 12 | Secrets | Partial | `git check-ignore` confirms all three `.env` paths are ignored. `gitleaks` over the working tree: 2 `generic-api-key` findings, both in `ioc-governance-security-detections-techniques/detection/detectors/tom_iter/pipeline.py` (existing submodule file, not part of this feature); no findings in this feature's files. The PR's Legit scan has not run. |
| 13 | Submodules untouched | Pass | `git submodule status` has no modified marker; `git status --porcelain` is empty in each submodule. |

Not run: the fresh-clone run with `--recurse-submodules` (T037), so SC-001 and SC-004 are not timed end to end.
