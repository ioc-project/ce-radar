# Implementation Plan: Per-Session Cognition Store Items

**Branch**: `feat/010-per-session-store-keys` | **Date**: 2026-11-23 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/010-per-session-store-keys/spec.md`

## Summary

The OXP cognition store identifies an item by `(namespace, key)` only (`UNIQUE (namespace, key)` and `ON CONFLICT (namespace, key) DO UPDATE`), so the CE's fixed keys `input`, `state` and `output` let each session replace the previous one. The CE puts the kind in the namespace (`ioc.ce.security-detections.input`, `.state`, `.output`) and uses the session id as the key: `store.py` gets one namespace function, `item_namespace(kind)`, used by both writes (`build_item`) and the state read (`read_state_item`); the service keeps passing the kind, so metrics and logs still count by kind. `make stack-store-query` builds the same namespace and key and can show `input`, `state` or `output`. The test doubles for the store are changed to replace an item on a repeated `(namespace, key)` like the real store, so a regression to fixed keys fails a test. Docs and the feature 008 store contract are updated.

## Technical Context

**Language/Version**: Python 3.13 (unchanged)  
**Primary Dependencies**: unchanged (`oxp-client` `create_store_item` / `list_store_items`)  
**Storage**: the OXP cognition store (owned by OXP, not by the CE); only the namespace and key shape change, no schema change and no CE-side database, so `db-migration.md` records the layout change as a no-op migration with coexistence and rollback notes.  
**Testing**: pytest; the `FakeStore` (`tests/detection_fakes.py`) and the fake OXP (`tests/fake_oxp.py`) become replace-on-same-`(namespace, key)`; `scripts/bash/test-stack.sh` for the helper  
**Target Platform**: Linux container (`python:3.13-slim-trixie`), developed on macOS (unchanged)  
**Project Type**: web-service (single project) plus the stack helper scripts  
**Performance Goals**: unchanged (< 1 s endpoints, 100 events/s)  
**Constraints**: metric labels stay the three kinds (never the session id); no content in logs or metrics; the namespace and `ce_id` rules of feature 007 are unchanged; old fixed-key items are never read, written or deleted  
**Scale/Scope**: touches `store.py`, `detection/service.py` (kind passed through, no behaviour change), `scripts/bash/stack.sh`, `Makefile`, about 8 test files, 4 docs

## Constitution Check

`.specify/memory/constitution.md` is empty, so the `CLAUDE.md` project constraints are the gates:

| Constraint | Status |
|------------|--------|
| Event content never logged or put in metrics | Pass: the key is the session id (already logged) and the namespace holds a kind, no content; metrics keep kind labels |
| Metrics labels bounded | Pass: FR-008, tested (labels stay the kind, never the session id) |
| `ce_id` of feature 007 is the owner of items | Pass: unchanged |
| Submodule tracked files never edited | Pass: the OXP source is read, not changed |
| Endpoints never trigger an OXP check | Pass: unchanged |

Re-check after Phase 1: still passes.

## Project Structure

### Documentation (this feature)

```text
specs/010-per-session-store-keys/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── db-migration.md
├── contracts/
│   └── cognition-store-items.md
└── tasks.md             # /speckit.tasks
```

### Source Code

```text
ioc-ce-security-detections/
├── src/ioc_ce_security_detections/
│   ├── store.py                 # item_namespace(kind), build_item(kind, ...), read_state_item() by namespace and key
│   └── detection/service.py     # unchanged logic; kind constants kept
├── tests/
│   ├── detection_fakes.py       # FakeStore replaces on (namespace, key); by_kind()
│   ├── fake_oxp.py              # same rule
│   └── unit|integration/...     # keys asserted by kind; new multi-session tests
└── README.md
scripts/bash/stack.sh, test-stack.sh, Makefile   # store-query by key and kind
specs/008-.../contracts/cognition-store-items.md, CLAUDE.md, README.md   # layout docs
```

**Structure Decision**: existing single project; no new modules.

## Complexity Tracking

No violations.
