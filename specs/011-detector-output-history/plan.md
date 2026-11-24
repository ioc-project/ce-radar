# Implementation Plan: Detector Output History

**Branch**: `feat/011-detector-output-history` | **Date**: 2026-11-23 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/011-detector-output-history/spec.md`

## Summary

Each detector run replaces the session's `output` store item, so only the newest result survives. The CE adds a fourth item kind, `history` (namespace `ioc.ce.security-detections.history`, key = the session id, value = a JSON array of superseded results, oldest first). After the `state` write and before the new `output` write, the detector service reads the session's stored `output` and `history` (two `list_store_items` calls by exact namespace and key), appends the stored `output` to the history, keeps the newest `IOCCE_OUTPUT_HISTORY_LENGTH` entries (default 10, 0 disables), writes the history, then writes the new `output`. Any read or history-write failure is counted under the `history` kind and never blocks the `output` write, replaces a stored history with a partial one, or changes the run outcome. `store.py` generalises the state read into a read-by-kind function; metrics gain the `history` kind; `make stack-store-query` accepts `history`; docs and the feature 010 store contract are extended.

## Technical Context

**Language/Version**: Python 3.13 (unchanged)  
**Primary Dependencies**: unchanged (`oxp-client` `create_store_item` / `list_store_items`)  
**Storage**: the OXP cognition store (owned by OXP). A new namespace in the same table, no schema change; the value column is `JSONB` and the request model types `value` as `JsonValue`, so an array is accepted (verified in `ioc-scaling-oxp`). `db-migration.md` records a no-op migration.  
**Testing**: pytest; `FakeStore` (`tests/detection_fakes.py`) and the fake OXP (`tests/fake_oxp.py`) already replace on `(namespace, key)`; `scripts/bash/test-stack.sh` for the helper  
**Target Platform**: Linux container (`python:3.13-slim-trixie`), developed on macOS (unchanged)  
**Project Type**: web-service (single project) plus the stack helper scripts  
**Performance Goals**: unchanged; at most two extra store reads and one extra write per detector run, each within `IOCCE_CHECK_TIMEOUT_SECONDS`  
**Constraints**: metric labels become four fixed kinds (never the session id); no result, message or question text in logs or metrics; the namespace and `ce_id` rules of features 007 and 010 are unchanged; the existing `input`, `state` and `output` items, their order and their content are unchanged  
**Scale/Scope**: touches `config.py`, `store.py`, `metrics.py`, `detection/service.py`, `scripts/bash/stack.sh`, `Makefile`, `docker-compose.yml`, `.env.example`, about 6 test files, 5 docs

## Constitution Check

`.specify/memory/constitution.md` is a link to `docs/plans/CONSTITUTION.md`, which does not exist (the link is dangling), so the `CLAUDE.md` project constraints are the gates (as in feature 010):

| Constraint | Status |
|------------|--------|
| Event content never logged or put in metrics | Pass: history values are never logged; logs name the kind and session id only |
| Metrics labels bounded | Pass: a fourth fixed kind `history`; tested |
| `ce_id` of feature 007 is the owner of items | Pass: unchanged |
| Cognition store item layout of feature 010 | Pass: extended by one kind, same identity rule |
| No credentials in config or image | Pass: unchanged |
| Submodule tracked files never edited | Pass: OXP source read only |
| Endpoints never trigger an OXP check | Pass: unchanged |
| `/health`, `/metrics`, `/callback` respond < 1 s | Pass: all work happens in the detector loop |

Re-check after Phase 1: still passes.

## Project Structure

### Documentation (this feature)

```text
specs/011-detector-output-history/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── db-migration.md
├── contracts/
│   ├── cognition-store-items.md
│   └── settings.md
├── checklists/requirements.md
└── tasks.md             # /speckit.tasks
```

### Source Code

```text
ioc-ce-security-detections/
├── src/ioc_ce_security_detections/
│   ├── config.py                # output_history_length (IOCCE_OUTPUT_HISTORY_LENGTH, ge=0, default 10)
│   ├── store.py                 # HISTORY_KEY, ITEM_KINDS += history; read_item(kind); append_history()
│   ├── metrics.py               # STORE_KEYS += history
│   └── detection/service.py     # history step between the state write and the output write
├── tests/
│   ├── detection_fakes.py       # by_kind/get already generic; read-failure hook per kind
│   └── unit|integration|contract/...   # multi-round, truncation, disabled, failures, settings
├── docker-compose.yml, .env.example, README.md
scripts/bash/stack.sh, test-stack.sh, Makefile   # store-query accepts history
specs/008-.../contracts/cognition-store-items.md, CLAUDE.md   # layout and settings docs
```

**Structure Decision**: existing single project; no new modules.

## Complexity Tracking

No violations.
