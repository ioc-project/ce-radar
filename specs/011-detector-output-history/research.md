# Research: Detector Output History

## R1. Does the store accept an array as an item value?

**Finding** (`ioc-scaling-oxp`, `ioc-analytics-api/api/oxp/models/cognition_store.py`, `query_builders/cognition.py`): the request field `value` is typed `JsonValue` and stored with `CAST(:value AS JSONB)`. Any JSON value, an array included, is accepted and returned unchanged.

**Decision**: store the history as a plain JSON array of `DetectionResult` documents.
**Alternatives considered**: an object `{"entries": [...]}` (extensible, but the request was an array and consumers gain nothing from the wrapper).

## R2. Where does the "current output" come from?

**Decision**: read it from the store (`list_store_items`, namespace `.output`, key = session id) at each run, not from memory.
**Rationale**: the CE keeps no result cache (only a state cache), a restart or eviction would otherwise lose the superseded result, and the store is the source of truth for what a consumer sees. One read costs far less than a detector (model) call.
**Alternatives considered**: keep the last result in the state cache (lost on restart, adds memory, duplicates the store); keep the new result in history instead (not what was asked; history would duplicate `output`).

## R3. Read-modify-write safety

**Decision**: no locking. The CE runs one detection at a time (one worker, one check loop) and is the only writer of a session's items, so the read, append and write of one session cannot interleave.
**Alternatives considered**: a store-side compare-and-swap (the OXP API has none).

## R4. Order and failure semantics

**Decision**: `input` → detector → `state` → `history` → `output`. History is written before `output` so a failure after it can duplicate (history holds a result that is still `output`) but never lose a result. A failed read of `output` or `history` skips the history step entirely (never writes a shortened array); a failed history write is counted and `output` is still written. A non-array history is treated as empty. History failures never change the run outcome: the checker re-runs the detector for any outcome other than `ok`, and each re-run would append the same superseded result again.
**Rationale**: `output` and `state` are what the CE exists to deliver; the history is secondary (spec US3).
**Alternatives considered**: write `output` first then history (a crash between would lose the superseded result, which only existed in the replaced item); fail the whole run on a history error (a secondary item would cost the primary).

## R5. The setting

**Decision**: `IOCCE_OUTPUT_HISTORY_LENGTH`, integer ≥ 0, default 10, 0 disables (no read, no write). Validated by pydantic-settings like the other `IOCCE_*` settings (fail fast naming the setting).
**Rationale**: matches the `IOCCE_` family; 10 entries bounds the item while showing a trend. A lowered setting trims on the next write (spec US2.3).
**Alternatives considered**: a size limit in bytes (results vary little in size; a count is simpler to explain and test).

## R6. Metrics and logs

**Decision**: `history` joins `STORE_KEYS` (four fixed values of the existing `key` label), so series are pre-created and stay bounded. Failures use new `detection_failures` stages `history_read` and `store_history`; no value is logged. Reads of `output` and `history` log only the session id and the outcome at debug level.
**Alternatives considered**: a separate counter for reads (the failure stage already says which step failed).

## R7. The array is replaced, never patched

**Decision**: the OXP store has no append or patch; the CE writes the whole array each run (bounded by R5).
