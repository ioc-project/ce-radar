# Implementation Plan: Experiment as a Compose Service

**Branch**: `feat/023-experiment-compose-service` | **Date**: 2026-12-13 | **Spec**: [spec.md](spec.md)

## Summary

`make stack-experiment` stops running `mad-attack` on the host through `uv` and runs it as a profile-gated, one-shot Compose service (`mad-attack-env`) of the root `ioc-ce` project, built from the existing `mad_attack_env/Dockerfile`. The stack's two experiment configs are mounted into the container and point at the collector and management API by their in-network names. Because it is an ordinary service of the project, it can be mapped as a workload in `identities.yaml` (`WORKLOADS="mad-attack-env=<agent_id>"`) like any other. Details: [research.md](research.md).

## Technical Context

**Language/Version**: Bash 3.2 (`scripts/bash/stack.sh`), Docker Compose 2.24+ YAML, GNU Make; the container runs the existing Python 3.12 image of `mad_attack_env`
**Primary Dependencies**: none new; Docker Compose `include`, `profiles`, `env_file.required: false`
**Storage**: files only: run output bind-mounted to `mad_attack_env/output`
**Testing**: `scripts/bash/test-stack.sh` (stub docker; extended), golden render `tests/golden/stack-config.proxy-off.yaml` (must not change), `docker compose config` checks, `make ci`
**Target Platform**: Docker Desktop on macOS; Linux CI
**Project Type**: deployment tooling in a web-service repository
**Performance Goals**: missing stack or gateway setting reported in < 5 s (SC-005)
**Constraints**: not started by `make stack-up`; proxy off renders as before; no credentials in committed files or image; submodules never edited; the standalone `mad_attack_env` Makefile/CI keep working
**Scale/Scope**: one new Compose file, edits to 2 config YAMLs, `Makefile`, `stack.sh`, `test-stack.sh`, docs, CLAUDE.md constraint line, migration note

## Constitution Check

| Principle | Status |
|---|---|
| I Spec as source of truth | Pass: spec 023 precedes the change |
| III Test-first | Pass: `test-stack.sh` cases (service config, profile, identities mapping, fail-fast) written before `stack.sh` changes |
| V Security | Pass: gateway keys only from git-ignored `mad_attack_env/.env`, injected at run time, never in an image (the Dockerfile allowlist already excludes it); Docker socket not mounted |
| VI Simplicity | Pass: reuses the existing image and the `demo-ce` profile pattern; no new script, no new tool |

Re-check after design: still pass; no Complexity Tracking entries.

## Project Structure

```text
specs/023-experiment-compose-service/
├── plan.md  research.md  data-model.md  quickstart.md
├── contracts/experiment-service.md
└── tasks.md                          # /speckit.tasks

docker-compose.yml                    # + include mad_attack_env/docker-compose.stack.yml
mad_attack_env/docker-compose.stack.yml   # NEW: service mad-attack-env, profile experiment
deploy/mad_attack_env/*.yaml          # otlp_endpoint / mgmt_url -> in-network names
Makefile                              # stack-experiment drops the uv steps
scripts/bash/stack.sh                 # cmd_experiment -> compose run; profiles in proxy paths
scripts/bash/test-stack.sh            # new cases
docs/ , CLAUDE.md, docs/migrations/023-experiment-compose-service.md
```

**Structure Decision**: single project; the service file lives beside the image it builds (`mad_attack_env/`) and is included from the root file like `ioc-radar/docker-compose.yml` and `frontend/docker-compose.yml`. The existing `mad_attack_env/docker-compose.yaml` (standalone `mad` service) is left untouched.

## Risks to verify at implement time (live, not statically checkable)

1. The proxy controller enrolling a `compose run` one-off container of a profile service (needs `COMPOSE_PROFILES=experiment` for its capture step).
2. Protected workloads deny unmatched egress: the LLM gateway, collector and management API routes may need to be allowed by the proxy; if so, document it rather than change submodules.
