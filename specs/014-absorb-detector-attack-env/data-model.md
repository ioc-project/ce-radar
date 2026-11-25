# Data Model: Absorb the Detector Library and Attack Environment

This feature moves code; it adds no runtime data. The entities below are the things the migration has to keep consistent. Stored runtime data is unchanged (see [db-migration.md](db-migration.md)).

## Detector subpackage

| Attribute | Value |
|-----------|-------|
| Old import root | `belief_rogue_detector` (distribution `belief-rogue-detector`, path dependency) |
| New import root | `ioc_radar.belief_rogue_detector` (part of the `ioc-radar` distribution) |
| Public interface | Unchanged names: `Detector`, `DetectorConfig`, `LLMSettings`, `SuspiciousRule`, `MaliciousRule`, `DetectionInput`, `DetectionResult`, `SessionState`, `__version__` |
| Pinned (must not change) | Prompt text, JSON schema files and ids (`detection-input.v5`, `detection-result.v6`, `session-state.v13`), state version string `belief-rogue-detector-state/v13` |
| Owns | Tests, design docs, `simulation` and `scripts` tools, lint configuration |
| Relationships | Imported by `ioc_radar.detection.{service,mapping,cache}` and `ioc_radar.main` only; nothing imports its private modules (enforced by the adapted `test_public_api`) |

**Validation rules**: after the move, `grep -rn "from belief_rogue_detector\|import belief_rogue_detector"` finds nothing outside `specs/`; the package imports from an installed non-editable wheel; the three schema files load.

### File mapping

| Source (in submodule) | Destination |
|-----------------------|-------------|
| `library/belief_rogue_detector/**` | `ioc-radar/src/ioc_radar/belief_rogue_detector/**` |
| `library/tests/**` | `ioc-radar/tests/belief_rogue_detector/**` |
| `library/simulation/**`, `library/scripts/**` | `ioc-radar/tools/detector_tools/**` |
| `library/docs/**`, detector sections of `library/README.md` | `ioc-radar/docs/belief-rogue-detector/**` |
| `library/pyproject.toml` (dependencies, ruff, mypy, vulture) | merged into `ioc-radar/pyproject.toml` and the subtree `ruff.toml` |
| `library/uv.lock`, `library/pyproject.toml` build settings | dropped (not needed once the library is not a distribution) |
| `library/__pycache__`, other untracked files | not copied |

## Attack environment project

| Attribute | Value |
|-----------|-------|
| Old location | `ioc-governance-security-detections-techniques/mad_attack_env/` |
| New location | `mad_attack_env/` at the repository root |
| Identity | Distribution `mad-attack-env`, console command `mad-attack`, Python >=3.12 |
| Content moved | The 369 tracked files (`common`, `debate`, `runtime`, `runners`, `sandbox`, `inputs`, `scripts`, `tests`, `deploy`, `Dockerfile`, `docker-compose.yaml`, `Makefile`, `pyproject.toml`, `uv.lock`, `README.md`, ignore files, `.env.example`) |
| Not moved | Generated `output/**` and `__pycache__` (untracked, about 400 MB locally) |
| Consumers | `scripts/bash/stack.sh` (`experiment`), `deploy/mad_attack_env/*.yaml`, `deploy/mas-onboarding/*` |

## Techniques repository reference

A tracked file line that contains `ioc-governance-security-detections-techniques`.

| Category | Examples (from the inventory) | Action |
|----------|-------------------------------|--------|
| Submodule registration | `.gitmodules` | Remove entry and gitlink |
| Build and packaging | `ioc-radar/pyproject.toml`, `Dockerfile`, `Dockerfile.dockerignore`, `uv.lock` | Remove path dependency, `COPY` lines, allow-list entries; relock |
| Scripts and tests | `scripts/bash/stack.sh`, `scripts/bash/test-stack.sh`, `scripts/bash/check-no-old-name.sh` | Re-point; remove exemption |
| Deploy definitions | `deploy/mad_attack_env/*.yaml`, `deploy/mas-onboarding/*` | Re-point paths and URLs |
| Docs and instructions | `CLAUDE.md`, `README.md`, `ioc-radar/README.md`, comments in `docker-compose.yml`, Makefile help | Update text |
| Source and tests | `ioc-radar/tests/integration/test_real_detector.py` | Use the moved doubles |
| Historical | `specs/**`, `docs/migrations/**` | Left unchanged; exempt from the check (the migration note must name the removed submodule) |

## Migration record

File `docs/migrations/014-absorb-detector-attack-env.md`, containing: source repository and commit (`c607493a`, `belief-rogue-detector-v0.1.0-31-gc607493`) for both trees; the file mapping above; what was left behind; the tests that were adapted rather than moved unchanged (`test_public_api`, `test_distribution`) and why; the lint and type-check settings carried over; the update path for existing clones; the two similarly named `mad_attack_env` folders.
