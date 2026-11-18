# Cognition store items

Common: `ce_id` (existing 007 rules), `namespace` `ioc.ce.security-detections`, `metadata.session_id`, `metadata.trace_id` (newest event with one); `metadata.mas_id` is not set.

| Key | `value` | When |
|-----|---------|------|
| `input` | `DetectionInput` JSON (`belief-rogue-detector-input/v4`), the transformed trace | before each run, once mapping succeeded; also kept when the run then fails |
| `output` | `DetectionResult` JSON (`belief-rogue-detector-result/v3`) | after each successful run |
| `state` | `SessionState` JSON (`belief-rogue-detector-state/v10`) | after each successful run, before `output` |

Read (cache miss): `list_store_items` with `ce_id`, `namespace`, `key=state`, `metadata_session_id`. Empty result: no prior state. Several results: newest `timestamp`. Any non-200 or transport error: the session is skipped this round. A stored `value` that fails `SessionState` validation is treated like a detector refusal (counted, not overwritten).
