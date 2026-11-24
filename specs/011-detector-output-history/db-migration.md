# Store layout migration: output history

The cognition store belongs to OXP; the CE owns no database. See [data-model.md](data-model.md).

**Required migration**: none. No schema, index or backfill: `namespace` and `key` are free text and `value` is `JSONB`, so the new namespace `ioc.ce.security-detections.history` and an array value are created by the first write.

**Coexistence**: existing `input`, `state` and `output` items are untouched. Sessions detected before the upgrade have no history; their first re-detection after it writes `[previous output]`.

**Effect on running sessions at upgrade**: none beyond the extra reads and write per run.

**Rollback**: deploy the previous CE. It ignores `history` items, which stay in the store unchanged (the store has no per-item delete; `make stack-clean` removes the volumes). Setting `IOCCE_OUTPUT_HISTORY_LENGTH=0` stops the feature without a redeploy of code.

**Consumers**: no existing consumer is affected; new consumers read `ioc.ce.security-detections.history` with the session id as key.
