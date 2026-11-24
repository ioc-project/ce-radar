# Contract: Cognition store items (extends feature 010)

The layout of [feature 010](../../010-per-session-store-keys/contracts/cognition-store-items.md) is unchanged; one kind is added.

| Namespace | Key | `value` | When |
|-----------|-----|---------|------|
| `ioc.ce.security-detections.history` | `<session_id>` | JSON array of `DetectionResult` (`belief-rogue-detector-result/v6`), oldest first, newest last, at most `IOCCE_OUTPUT_HISTORY_LENGTH` entries | after each successful detector run that replaces an existing `output`, after `state` and before `output` |

Common fields as for the other kinds: `ce_id` (feature 007), `metadata.session_id`, `metadata.trace_id`.

**Meaning**: `output` is the session's newest result; `history` holds the results `output` held before, each superseded by a later run. The newest result is therefore never in `history` until the next run replaces it.

**Update rule**: read the stored `output` and `history` (exact namespace and key). Stored `output` absent: write no history. Otherwise write `(history + [output])[-N:]`, then write the new `output`. A stored history that is not an array counts as empty.

**Failures**: a failed read of `output` or `history` leaves the stored history untouched; a failed history write leaves it as it was; in both cases `output` and `state` are still written and the failure is counted under kind `history` (`detection_failures` stages `history_read` and `store_history`). A history failure does not change the run outcome, so the session is marked detected and the detector is not re-run for it.

**Disabled**: `IOCCE_OUTPUT_HISTORY_LENGTH=0` reads and writes no history. Items written earlier stay and are not changed.

**Reading**: `list_store_items` with `namespace=ioc.ce.security-detections.history` and `key=<session_id>`; a consumer may also list or subscribe by namespace for every session's history.

Helper: `make stack-store-query SESSION_ID=<id> STORE_ITEM=history`.
