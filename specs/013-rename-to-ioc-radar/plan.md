# Implementation Plan: Rename the project to ioc-radar (RADAR)

**Branch**: `feat/013-rename-to-ioc-radar` | **Date**: 2026-11-25 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/013-rename-to-ioc-radar/spec.md`

## Summary

Rename the `ioc-ce-security-detections` project to `ioc-radar`: folder, distribution, console script, Python package (`ioc_radar`), compose service and hostname, default CE name, the gRPC `details.schema` value (`ioc-radar.v1`), the CI workflow (now the generic `ci.yml`), and the cognition store namespace (`ioc.ce.radar.*`). Replace the product wording in current documentation with RADAR, expanded at first use as "Rogue Agents Detection, Attribution, and Response". Update `deploy/`, `scripts/` and the root files that point at the old name. Keep the `IOCCE_` prefix, the `ioc.ce.v1.CognitionEngine` service, the `DETECTIVE` CE type, the detector submodule name and the repository name. Earlier specs are not edited.

Research ([research.md](research.md)) inventoried every occurrence and found these points beyond a text replace:

1. The distribution name is read at run time (`metadata.version(DEFAULT_CE_NAME)`), so `pyproject.toml`, `uv.lock`, the console script, the Dockerfile and the default CE name must change together.
2. The gRPC `details.schema` value embeds the old name. The owner chose `ioc-radar.v1` with no backward compatibility, so there is no kept exception and the zero-leftover check needs no allowlist.
3. A CE registering under a new name may show up next to the old registration. The upgrade steps start from a stopped stack, and the real stack start verifies it.
4. A stack started before the rename leaves containers under the old service name, so the quickstart stops the stack first.
5. The CI workflow becomes the generic `ci.yml`. A branch-protection rule naming the old check is outside the tree, so the PR description tells the owner.

## Technical Context

**Language/Version**: Python 3.13 for the CE (unchanged); Bash (macOS bash 3.2 compatible) and YAML for the stack  
**Primary Dependencies**: no new dependency; `uv`, Docker Compose 2.24+, GNU Make, shellcheck, `git mv`  
**Storage**: N/A for schema; the cognition store namespace changes but no value format does (no `db-migration.md`; old items are left in place and not migrated, see data-model.md)  
**Testing**: existing pytest suite under `ioc-radar/tests` with the 80% coverage floor, the container smoke check, `scripts/bash/test-stack.sh`, `docker compose config`, and a new `scripts/bash/check-no-old-name.sh`  
**Target Platform**: Linux container (`python:3.13-slim-trixie`); developed on macOS with Docker Desktop  
**Project Type**: web-service (single project) plus the stack helper scripts  
**Performance Goals**: N/A; endpoint latency and throughput are unaffected (SC-003 and SC-004 of earlier features still hold)  
**Constraints**: submodule tracked files never edited; earlier specs not edited; no committed credentials; every `.env` git-ignored; start fails fast naming the missing item; assertions renamed, never loosened; history preserved with `git mv`  
**Scale/Scope**: about 100 tracked files plus the moved tree (one folder rename, ~70 files import the package, plus scripts, deploy, CI, docs); no behaviour change except the store namespace

## Constitution Check

Checked against `.specify/memory/constitution.md` and the gates in `docs/plans/TESTING.md`.

| Principle | Status |
|-----------|--------|
| I. Specifications as the source of truth | Pass: spec, clarification and plan exist before any change; earlier specs are left as history |
| II. Agentic-first development | Pass: mechanical renames are scripted; the owner is needed only for the required check name in repository settings |
| III. Test-first quality gates | Pass if ordered correctly: the new `check-no-old-name.sh` and the updated namespace assertions are written first and fail (red) before the rename, then pass. The package rename is covered by the existing suite, which must keep its test count. Tasks must keep this order |
| IV. Structured documentation | Pass: README files, `CLAUDE.md`, quickstart and contract updated; `docs/plans/ARCHITECTURE.md` has no mentions, so nothing to update there |
| V. Security and compliance by default | Pass: no secrets added, nothing printed; the secret scan (Gate 6) runs before the PR |
| VI. Simplicity | Pass: one new script, no new abstraction; kept names are not renamed speculatively |

Re-checked after design: no violations.

## Project Structure

### Documentation (this feature)

```text
specs/013-rename-to-ioc-radar/
├── plan.md
├── research.md
├── data-model.md        # identifier mapping and the store transition
├── quickstart.md        # upgrade and verification steps
├── contracts/
│   └── names.md         # what changes and what stays for other systems
├── checklists/requirements.md
└── tasks.md             # /speckit.tasks, not created here
```

### Source Code (repository root)

```text
ioc-radar/                                  # was ioc-ce-security-detections/ (git mv)
├── src/ioc_radar/                          # was src/ioc_ce_security_detections/ (git mv)
├── tests/                                  # imports and namespace assertions updated
├── scripts/                                # smoke-container.sh, generate_proto.py paths
├── Dockerfile, Dockerfile.dockerignore     # paths, --reinstall-package, CMD
├── docker-compose.yml                      # name, service, dockerfile path, CE host and name defaults
├── pyproject.toml, uv.lock                 # distribution name, console script, lock root entry
└── README.md                               # title, RADAR expansion, namespace, upgrade note
docker-compose.yml                          # include path, comment (root project name unchanged)
Makefile                                    # ce-build help text
.env.example                                # IOCCE_CE_HOST, RADAR expansion in a comment
deploy/docker-compose.cf-overrides.yml      # service key
deploy/event-exporter-rules.yaml            # callback URLs (service host)
scripts/bash/stack.sh                       # REQUIRED_SERVICES, container filter, build-ce, namespace
scripts/bash/test-stack.sh                  # fixtures, stubs, assertions
scripts/bash/check-no-old-name.sh           # new: the zero-leftover check (FR-013)
.github/workflows/ci.yml                    # was ioc-ce-security-detections.yml (git mv); generic name, path filters on ioc-radar/**
README.md, CLAUDE.md                        # RADAR wording, paths, feature 013 amendment line
```

**Structure Decision**: single project, renamed in place. No new source modules; one new check script beside the existing stack scripts.

## Design decisions

- **Order**: write the failing checks first (`check-no-old-name.sh`, with no allowlist but excluding itself because it must contain the patterns, and the namespace assertions in tests and `test-stack.sh`), then `git mv` the folder and package, then the text replacements, then the lock and docs. Commit the moves separately from the content edits so git detects the renames.
- **Replacement rules** (applied outside `specs/` and submodules):
  - `ioc_ce_security_detections` to `ioc_radar`
  - `ioc-ce-security-detections` to `ioc-radar`, with no exceptions (this covers `ioc-ce-security-detections.v1`, which becomes `ioc-radar.v1`)
  - `ioc.ce.security-detections` to `ioc.ce.radar`
  - names that merely contain `security-detections` (the techniques submodule, the repository name) are never touched; the replacement uses exact old-name patterns, not `security-detections` alone.
- **Namespace**: the store module's namespace constant, `stack.sh` and every assertion change together (spec FR-014 and FR-015). `history` keeps its place in the set of kinds.
- **gRPC schema string**: `DETAILS_SCHEMA` in `grpc_server.py` and its assertion in `test_grpc_servicer.py` change to `ioc-radar.v1`. No dual value and no fallback.
- **Lock**: `uv lock` through the private index if reachable; otherwise change the single root entry and prove it with `uv lock --check` (research D5).
- **Docs**: the expansion is written once per document at first use (research D6); a reader is told the service is `ioc-radar` right there. The README upgrade note is the quickstart's upgrade section, condensed.
- **CLAUDE.md**: update the paths, add the feature 013 amendment line (name, package, namespace, schema value, kept names), and let `update-agent-context.sh` refresh the generated Tech Stack block.
- **Verification**: run the order in quickstart.md, including a real `make stack-up` to confirm health and registration under the new name, then `make stack-down`.

## Complexity Tracking

No violations to justify.
