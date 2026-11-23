# Implementation Plan: Align the CE with the Updated Rogue Detector Package

**Branch**: `feat/009-update-detector-v13` | **Date**: 2026-11-22 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/009-update-detector-v13/spec.md`

## Summary

The detector package is at protocol v13 (input v5, result v6, state v13). The CE changes in four places: `detection/mapping.py` builds an options-free, choice-free input; `config.py` and `main.build_detector` swap the retired threshold, decision-score and detect-from-round settings for the verdict rules, claims check and forecast samples; `detection/service.py` discards a saved state the new detector cannot accept (earlier protocol, or a configuration that differs) and restarts the session from the whole trace; `metrics.py` counts runs by debate verdict. Store keys, cache, loop, endpoints and timing are untouched.

## Technical Context

**Language/Version**: Python 3.13 (unchanged)  
**Primary Dependencies**: unchanged set; `belief-rogue-detector` path dependency now resolves to the v13 submodule commit (`0.2.0.dev0`); the image is rebuilt, `uv.lock` refreshed.  
**Storage**: OXP cognition store keys `input`, `state`, `output` (unchanged), in-process state cache (unchanged). No CE-owned database, so no `db-migration.md`: old stored items are replaced on the next run (see research R3).  
**Testing**: pytest, pytest-asyncio, `httpx.MockTransport` for OXP, fake `Detector` double plus the real-package test with its scripted model client; the existing detector tests are updated, not duplicated.  
**Target Platform**: Linux container (`python:3.13-slim-trixie`), developed on macOS (unchanged)  
**Project Type**: web-service (single project)  
**Performance Goals**: unchanged (< 1 s endpoints during a run, 100 events/s callback)  
**Constraints**: unchanged; plus no question, message or explanation text in logs or metrics, including on the new discard path.  
**Scale/Scope**: touches 5 source files, `.env.example`, README settings table, CLAUDE.md constraints, about 8 test files.

## Constitution Check

`.specify/memory/constitution.md` is empty, so the `CLAUDE.md` project constraints are the gates:

| Constraint | Status |
|------------|--------|
| Endpoints never trigger an OXP check | Pass: nothing changes in the endpoints |
| Event content never logged or echoed | Pass: the discard path logs session id and reason class only (FR-011) |
| No credentials in config or image | Pass: settings add tuning values only; `OPENAI_*` stays in the environment |
| One instance, one loop, one `Detector` | Pass |
| Detect off the event loop, per-session failure isolation | Pass: unchanged; discard happens before the thread call |

Re-check after Phase 1: still passes.

## Project Structure

### Documentation (this feature)

```text
specs/009-update-detector-v13/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── settings.md
└── tasks.md             # /speckit.tasks
```

### Source Code

```text
ioc-ce-security-detections/
├── src/ioc_ce_security_detections/
│   ├── config.py               # retired settings out, new ones in
│   ├── main.py                 # build_detector, retired-variable notice, startup check
│   ├── metrics.py              # detector_verdicts counter
│   └── detection/
│       ├── mapping.py          # no options, no choices
│       └── service.py          # state compatibility check and discard, verdict metric
├── tests/                      # unit, contract and integration updates
├── .env.example, README.md     # settings tables
└── pyproject.toml / uv.lock    # refreshed against the submodule
```

**Structure Decision**: existing single project; no new modules.

## Complexity Tracking

No violations.
