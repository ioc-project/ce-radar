# Data Model: Detector Output History

The CE owns no database; the items live in the OXP cognition store (see [db-migration.md](db-migration.md)).

## History item

| Field | Value |
|-------|-------|
| `ce_id` | the CFN-issued CE id (feature 007) |
| `namespace` | `ioc.ce.security-detections.history` |
| `key` | the session id, unchanged |
| `value` | JSON array of `DetectionResult` documents (`belief-rogue-detector-result/v6`), oldest first, length ≤ `IOCCE_OUTPUT_HISTORY_LENGTH` |
| `metadata` | `session_id`, `trace_id` (newest event with one), as the other kinds |

Identity: `(namespace, key)`; a write replaces the whole item. Absent until a session has been detected twice (the first detection has no superseded result).

## Item kinds (after this feature)

`input`, `state`, `output` (feature 010) and `history`. `ITEM_KINDS` and the metrics `key` label cover exactly these four.

## History update (per detector run)

Given `N = output_history_length`, `old_output` the stored `output` value, `old_history` the stored `history` value:

1. `N == 0`: nothing read or written for history.
2. Read `old_output` and `old_history` by exact namespace and key. Any error other than "not found": skip history, count failure, continue with `output`.
3. `old_output` absent: skip history (first detection).
4. `entries = old_history if it is a list else []`; `entries = (entries + [old_output])[-N:]`.
5. Write `entries` as the `history` item; count the outcome under kind `history`.
6. Write the new `output` (unchanged behaviour).

## Setting

`IOCCE_OUTPUT_HISTORY_LENGTH`: integer, `>= 0`, default `10`.

## State transitions per session

| Run | `output` after | `history` after (N = 3) |
|-----|---------------|-------------------------|
| 1 | r1 | absent |
| 2 | r2 | [r1] |
| 3 | r3 | [r1, r2] |
| 4 | r4 | [r1, r2, r3] |
| 5 | r5 | [r2, r3, r4] |
