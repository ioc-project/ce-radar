# Contract: Module Layout, Imports and Commands

The service's network interfaces (`/health`, `/metrics`, `POST /callback`, `POST /notification`, gRPC `ioc.ce.v1.CognitionEngine`) and the store layout do not change and are not restated here. This contract covers what other code and people rely on after the move.

## 1. Detector import path

- Public entry points are imported from `ioc_radar.belief_rogue_detector` (package root) with unchanged names, for example:
  - `from ioc_radar.belief_rogue_detector import Detector, DetectorConfig`
  - `from ioc_radar.belief_rogue_detector.contracts.configuration import LLMSettings, SuspiciousRule, MaliciousRule`
  - `from ioc_radar.belief_rogue_detector.contracts.input_trace import DetectionInput`
- The old top-level name `belief_rogue_detector` MUST NOT be importable from an installed RADAR (no shim).
- Callers outside the subpackage MUST NOT import its private modules (`algorithm.*`); `ioc_radar.detection.*` uses the `contracts.*` modules and `detector.Detector` only, as today. The adapted `test_public_api` enforces this for `src/ioc_radar` and `tools/`.
- `ioc_radar.belief_rogue_detector.__version__` is the installed `ioc-radar` version, or `"0+unknown"` when metadata is unavailable.

## 2. Pinned wire and stored formats (unchanged)

| Item | Value |
|------|-------|
| State version string | `belief-rogue-detector-state/v13` |
| Schemas | `contracts/schemas/detection-input.v5.schema.json`, `detection-result.v6.schema.json`, `session-state.v13.schema.json`, shipped inside the package |
| Prompts | Byte-identical to the pre-move text |
| Store | Namespaces `ioc.ce.radar.{input,state,output,history}`, key = session id |

## 3. Repository layout

| Path | Contract |
|------|----------|
| `ioc-radar/` | Python 3.13 service project; includes the detector, its tests, tools and docs |
| `mad_attack_env/` | Standalone project; `uv run --project mad_attack_env mad-attack …` works from the repository root |
| `deploy/mad_attack_env/*.yaml` | Stack configs; `dataset.input` is resolved relative to the file and points to `../../mad_attack_env/inputs/data_qa/final_14102026/…` |
| `.gitmodules` | Lists exactly `ioc-scaling-oxp` and `cognition-fabric` |

## 4. Commands (names unchanged; behaviour as before)

| Command | Contract after the move |
|---------|-------------------------|
| `make stack-experiment` (`EXPERIMENT_APP=colluding-hiddenbench\|colluding-mmlupro`) | Runs `uv run --project mad_attack_env mad-attack mad --config "$PWD/deploy/mad_attack_env/<name>-colluding.yaml" --log_level …`; fails fast with a message naming `mad_attack_env/pyproject.toml` if it is missing; no mention of submodules for this path |
| `uv run pytest` in `ioc-radar/` | Runs RADAR tests and the moved detector tests; coverage floor 80% |
| `uv run pytest` in `mad_attack_env/` | Runs the attack environment tests |
| `scripts/bash/test-stack.sh` | Same test names and assertion intent; fixture path `mad_attack_env/` |
| `scripts/bash/check-no-old-name.sh` | Exit 0 and no output when no tracked file outside `specs/`, `docs/migrations/`, `cognition-fabric`, `ioc-scaling-oxp` and the script itself contains the previous project name or `ioc-governance-security-detections-techniques`; otherwise prints `file:line` per match and exits 1 |
| `docker build -f ioc-radar/Dockerfile …` (from the repository root) | Succeeds with no techniques path in the context; credentials still passed as BuildKit secrets |

## 5. Migration note for existing clones

Documented in `docs/migrations/014-absorb-detector-attack-env.md` and tried on a real clone: copy untracked local files (`mad_attack_env/.env`, run output) out of the old folder, pull (git warns that it cannot remove the old folder), then delete `.git/modules/ioc-governance-security-detections-techniques` and the stale folder and update the remaining submodules. `git submodule deinit` is not needed after the pull.
