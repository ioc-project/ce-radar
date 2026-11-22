# Implementation Plan: Rogue Detector Session Processing with Persisted Session State

**Branch**: `feat/008-rogue-detector-session-state` | **Date**: 2026-11-17 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/008-rogue-detector-session-state/spec.md`

## Summary

Replace the placeholder output the CE writes when a session ends (`store.example_output_value`) with real detection. Each time the collection loop stores new events for a session, a new `detection` module converts the session's events into a `DetectionInput` (`belief_rogue_detector`), runs one long-lived `Detector.detect` in a worker thread with the previous `SessionState`, writes the transformed input under store key `input`, the returned state under `state` and the `DetectionResult` under `output`, and keeps the state in a memory-bounded LRU cache. A cache miss reads the state back from the cognition store (`list_store_items`). Failures stay per session and are counted without content.

## Technical Context

**Language/Version**: Python 3.13 (unchanged)  
**Primary Dependencies**: existing set plus `belief-rogue-detector` (path dependency on the `ioc-governance-security-detections-techniques/library` submodule; brings `openai>=1.40,<3` and `pydantic>=2`). No new third-party cache library.  
**Storage**: OXP cognition store through `oxp-client` (`create_store_item`, `list_store_items`); in-process state cache. No database owned by the CE, so no `db-migration.md` (see research R7 for the store-item layout).  
**Testing**: pytest, pytest-asyncio, `httpx.MockTransport` for OXP, a fake `Detector` (callable double) plus one test against the real library with its scripted model client (`library/tests/scripted.py` pattern), FastAPI `TestClient`  
**Target Platform**: Linux container (`python:3.13-slim-trixie`), developed on macOS (unchanged)  
**Project Type**: web-service (single project)  
**Performance Goals**: `/health`, `/metrics`, `/callback`, `/notification`, gRPC `Evaluate` stay < 1 s while a detector run is in progress (SC-006); 100 events/s callback throughput unchanged  
**Constraints**: `detect` is synchronous and calls an LLM (up to minutes), so it runs in a worker thread, never on the event loop; message, question, option and explanation text never logged or put in metrics; credentials (`OPENAI_API_KEY`) only from the environment, never in image or config files; per-session failure isolation  
**Scale/Scope**: one instance, one loop, one `Detector`; sessions processed sequentially as today. Cache limit default 256 MiB.

## Constitution Check

`.specify/memory/constitution.md` is empty in this repository, so there are no constitution gates. The project constraints in `CLAUDE.md` are used as gates instead:

| Constraint | Status |
|------------|--------|
| Endpoints never trigger an OXP check | Pass: detection runs only inside the collection loop |
| `input`/`output`/content never logged or echoed | Pass: FR-014, enforced by tests (SC-005) |
| No credentials in config or image | Pass: model credentials come from `OPENAI_*` environment |
| Plain HTTP only; body cap; registration never fatal | Unchanged |
| One instance, one check loop | Pass: detection is a step of the existing loop |
| `/health` `/metrics` `/callback` < 1 s | Pass given the worker thread (R3); verified by a test with a blocking fake detector |
| Failures are status codes or class names only | Pass: R6 |

Re-check after design: no violations.

## Storing the Detector Input

The transformed trace (the `DetectionInput` built from the session's events) is stored in the cognition store under key `input`, so the exact record the detector saw can be inspected and replayed against a later detector version.

- **When**: after `build_input` succeeds and before `detect` is called, on every run. It is written even if the detector then fails, because the input is the evidence needed to diagnose that failure. A session with no complete round (nothing to run) writes nothing.
- **What**: the whole `DetectionInput` as a JSON object (`model_dump(mode="json")`, schema `belief-rogue-detector-input/v4`), replacing the previous `input` item for the session. It is the complete discussion so far, the same payload the detector receives.
- **Where**: same namespace, `ce_id` and metadata as `state` and `output`; written through the existing `create_store_item` path in `store.py`.
- **Failure**: a failed `input` write is counted and logged by reason only and does not stop the run, the `state` write or the `output` write.
- **Privacy**: the item holds message text, so it is written to the store only; it never goes to logs, metrics or endpoint responses (FR-014 unchanged).
- **Size**: the item grows with every round and is rewritten whole each run. Items are bounded by the existing `IOCCE_MAX_EVENTS_PER_SESSION` since they derive from the retained events.

## Project Structure

### Documentation (this feature)

```text
specs/008-rogue-detector-session-state/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── settings.md
│   ├── cognition-store-items.md
│   └── trace-mapping.md
└── tasks.md             # /speckit.tasks
```

### Source Code (repository root)

```text
ioc-ce-security-detections/
├── pyproject.toml                         # + belief-rogue-detector path source
├── Dockerfile                             # copies the library into the build
├── src/ioc_ce_security_detections/
│   ├── config.py                          # + detector and cache settings
│   ├── checker.py                         # _collect calls the detection step; _store_output removed
│   ├── sessions.py                        # Session gains detected_cursor, events_dropped
│   ├── store.py                           # input/output/state items; read of a state item
│   ├── metrics.py                         # + detection and cache metrics
│   ├── main.py                            # builds Detector, cache, passes to the checker
│   └── detection/
│       ├── __init__.py
│       ├── mapping.py                     # events -> DetectionInput (pure)
│       ├── cache.py                       # memory-bounded LRU of SessionState
│       └── service.py                     # state lookup, detect in thread, persist
└── tests/
    ├── unit/test_mapping.py, test_cache.py, test_detection_service.py
    ├── integration/test_checker_detection.py, test_store_state.py
    └── contract/test_settings.py
```

**Structure Decision**: single project; the new behaviour lives in a `detection` package so `checker.py` only gains a call. The mapping is a pure function so it can be corrected against real traffic without touching the loop.

## Complexity Tracking

No constitution violations. Two points need attention rather than justification: research R2 (the event-to-turn mapping is unverified against real traffic) and R10 (sessions whose events were trimmed cannot be detected).
