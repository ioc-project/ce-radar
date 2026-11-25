# Implementation Plan: Absorb the Detector Library and Attack Environment

**Branch**: `feat/014-absorb-detector-attack-env` | **Date**: 2026-11-25 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/014-absorb-detector-attack-env/spec.md`

## Summary

Move two trees out of the `ioc-governance-security-detections-techniques` submodule (pinned at `c607493a`, `belief-rogue-detector-v0.1.0-31-gc607493`) into this repository and remove the submodule:

1. `library/belief_rogue_detector/` becomes the subpackage `ioc_radar.belief_rogue_detector` of the `ioc-radar` project. Its 233 absolute `belief_rogue_detector.` references are rewritten to the new path; prompt text, schema identifiers and the state version string (`belief-rogue-detector-state/v13`) are not touched, so behaviour and stored state stay the same. Its tests, design docs, JSON schemas and the `simulation/` and `scripts/` tools move with it. The path dependency, the Dockerfile `COPY` lines and the dockerignore entries are deleted.
2. `mad_attack_env/` (369 tracked files, 7 MB) is copied to the top level of this repository as its own project, with its own dependencies. `scripts/bash/stack.sh`, `scripts/bash/test-stack.sh`, the two `deploy/mad_attack_env/*.yaml` configs, the four `deploy/mas-onboarding/*.json` files, the Makefile and the docs are pointed at it.
3. `scripts/bash/check-no-old-name.sh` is extended to fail on any mention of the techniques repository outside `specs/`, `docs/migrations/` (the migration note has to name the removed submodule) and the remaining submodules, and CI runs it.

Approach, trade-offs and rejected alternatives are in [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.13 for `ioc-radar` (the detector's `>=3.11` is satisfied); `mad_attack_env` stays at Python >=3.12 as its own project; Bash (macOS bash 3.2 compatible) and YAML for the stack  
**Primary Dependencies**: No new library for RADAR beyond the detector's own two: `openai>=1.40,<3` and `pydantic>=2,<3` (the second is already pulled in by `pydantic-settings`; declared explicitly). `mad_attack_env` keeps its dependency set (`openai`, `python-dotenv`, `numpy`, `pandas`, `tqdm`, `pyyaml`, `pydantic`, `langdetect`; optional `ioa_observe_sdk`) and its `hatchling` build. `belief-rogue-detector` and its `[tool.uv.sources]` path entry are removed.  
**Storage**: Unchanged: cognition store items `ioc.ce.radar.{input,state,output,history}`, key = session id; state schema string `belief-rogue-detector-state/v13`. No migration (see [db-migration.md](db-migration.md)).  
**Testing**: `pytest` for `ioc-radar` with the 80% coverage floor (the detector's tests join `ioc-radar/tests/belief_rogue_detector/`, using its own scripted model doubles); `pytest` for `mad_attack_env/tests`; `scripts/bash/test-stack.sh` with updated fixtures; `scripts/bash/check-no-old-name.sh`; `ioc-radar/scripts/smoke-container.sh`; a golden before/after replay of a recorded session for SC-002  
**Target Platform**: Linux container (`python:3.13-slim-trixie`); developed on macOS with Docker Desktop  
**Project Type**: web-service (`ioc-radar`) plus a second standalone project (`mad_attack_env`) and the stack helper scripts  
**Performance Goals**: None new. Existing targets hold (`/health`, `/metrics`, `/callback` under 1 s; 100 events/s sustained). The image gets smaller or equal (no second copy of the library layout)  
**Constraints**: Remaining submodule tracked files never edited; earlier specs not edited; no committed credentials; every `.env` git-ignored; no generated output committed; assertions renamed or re-pointed, never loosened; prompt bytes and schema ids unchanged; the detector's lint rules are kept for its subtree  
**Scale/Scope**: 108 + 369 tracked files moved (about 480 KB of detector source, 384 KB of detector tests, 7 MB of attack environment); about 35 existing files edited for references (`ioc-radar` source and tests, Dockerfile, dockerignore, `pyproject.toml`, `uv.lock`, `stack.sh`, `test-stack.sh`, `docker-compose.yml`, Makefile, `deploy/`, README files, `CLAUDE.md`, CI, linter config)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Result |
|-----------|-------|--------|
| I. Specifications as the source of truth | Work starts from `specs/014-.../spec.md`; no ratified spec is contradicted. Earlier specs under `specs/` keep their old mentions. `docs/plans/ARCHITECTURE.md` is updated if it names the submodule (task). | Pass |
| II. Agentic-first | The move is mechanical and scripted (copy, rewrite imports, update paths) with automated verification. | Pass |
| III. Test-First Quality Gates | Acceptance scenarios map to tests: moved detector tests, a golden-replay equivalence test, the extended reference check (written first and failing while references remain), updated `test-stack.sh`, container smoke check. CI gates on all of them. | Pass |
| IV. Structured Documentation | `CLAUDE.md`, READMEs, `docs/plans/ARCHITECTURE.md` and a migration note are updated in the same change. | Pass |
| V. Security and Compliance by Default | No secrets move; `.env.example` only; generated output and `.env` stay ignored; gitleaks job unchanged. Removing a submodule reduces supply-chain surface. | Pass |
| VI. Simplicity | Smallest change that satisfies the spec: no import alias shim, no re-export of the old top-level name, no merge of the attack environment into RADAR, and no migration of unrelated techniques folders. Dead references are deleted. | Pass |

No violations; Complexity Tracking is empty.

**Post-design re-check**: unchanged after Phase 1. The one added moving part (a nested `ruff.toml` in the detector subtree to keep its lint rules) is the simpler of the two options considered and is justified in research.md R4.

## Project Structure

### Documentation (this feature)

```text
specs/014-absorb-detector-attack-env/
├── plan.md              # This file
├── research.md          # Phase 0: decisions and alternatives
├── data-model.md        # Phase 1: entities, mapping tables
├── quickstart.md        # Phase 1: how to verify the result
├── db-migration.md      # Phase 1: store layout is unchanged (no-op)
├── contracts/
│   └── module-layout.md # Phase 1: import path, layout and command contracts
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit.tasks)
```

### Source Code (repository root)

```text
.gitmodules                          # techniques entry removed
ioc-governance-security-detections-techniques/   # removed (submodule gitlink and checkout)

ioc-radar/
├── pyproject.toml                   # + openai, pydantic; - belief-rogue-detector and its source; mypy/pytest/vulture settings
├── uv.lock                          # regenerated
├── Dockerfile                       # detector COPY lines removed
├── Dockerfile.dockerignore          # three techniques entries removed
├── src/ioc_radar/
│   ├── belief_rogue_detector/       # moved from library/belief_rogue_detector (same layout)
│   │   ├── __init__.py              # __version__ taken from ioc-radar's version
│   │   ├── ruff.toml                # the library's lint rules, kept for this subtree
│   │   ├── algorithm/  contracts/  detector.py  py.typed
│   │   └── contracts/schemas/*.json # package data, shipped by the wheel
│   ├── detection/                   # imports updated
│   └── main.py                      # imports and error text updated
├── tests/
│   ├── belief_rogue_detector/       # moved from library/tests (conftest, scripted, assertions, test_*.py)
│   ├── integration/test_real_detector.py   # uses the moved test doubles, no techniques path
│   └── unit/ ...                    # imports updated
├── tools/detector_tools/     # moved from library/simulation and library/scripts
└── docs/belief-rogue-detector/      # moved from library/docs (ARCHITECTURE.md, PIPELINE.md, index.html), plus README content

mad_attack_env/                      # moved from the submodule, tracked content only
├── common/ debate/ runtime/ runners/ sandbox/ inputs/ scripts/ tests/ deploy/
├── pyproject.toml  uv.lock  Makefile  Dockerfile  docker-compose.yaml  README.md
└── .gitignore  .dockerignore  .env.example

deploy/
├── mad_attack_env/*.yaml            # dataset.input and header comments re-pointed
└── mas-onboarding/*                 # source_url values and README re-pointed

scripts/bash/
├── stack.sh                         # env_dir = mad_attack_env; submodule hint removed
├── test-stack.sh                    # fixture paths and assertion text
└── check-no-old-name.sh             # adds the techniques name; removes its exemption

.github/workflows/ci.yml             # + mad_attack_env job, + reference check step, paths filter
.github/linters/ and lint.yml        # filter for moved trees (see research R9)
docker-compose.yml  Makefile  README.md  CLAUDE.md  docs/plans/ARCHITECTURE.md   # text and path updates
docs/migrations/014-absorb-detector-attack-env.md   # source revisions, file decisions, update path for clones
```

**Structure Decision**: Single web-service project (`ioc-radar`) that now contains the detector as a subpackage, plus one standalone sibling project (`mad_attack_env`) at the repository root. The attack environment is not merged into RADAR: it has its own dependency set, a different minimum Python, generic top-level package names (`common`, `debate`, `runtime`, `runners`) and is not part of the service image. The detector's supporting tools sit under `ioc-radar/tools/` (not in the shipped wheel) and its tests under `ioc-radar/tests/belief_rogue_detector/`.

## Complexity Tracking

No constitution violations to justify.
