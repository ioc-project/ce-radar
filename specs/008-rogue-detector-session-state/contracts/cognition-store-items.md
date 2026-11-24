# Cognition store items

> Updated by feature 010 (`specs/010-per-session-store-keys`): the fixed keys `input`, `state` and `output` of feature 008 let each session overwrite the previous one, so the kind moved into the namespace and the key is now the session id. The copy in that feature is the same.

Common: `ce_id` (feature 007 rules), namespaces under the CE-specific base `ioc.ce.security-detections` (one per kind, below), `metadata.session_id`, `metadata.trace_id` (newest event with one); `metadata.mas_id` is not set.

**Identity**: the OXP store identifies an item by `(namespace, key)` and replaces an existing item on a repeated pair, whatever its `ce_id` or metadata. The identity therefore carries the kind and the session: the namespace is `ioc.ce.security-detections.<kind>` and the key is the session id.

| Namespace | Key | `value` | When |
|-----------|-----|---------|------|
| `ioc.ce.security-detections.input` | `<session_id>` | `DetectionInput` JSON (`belief-rogue-detector-input/v5`), the transformed trace | before each run, once mapping succeeded; also kept when the run then fails |
| `ioc.ce.security-detections.output` | `<session_id>` | `DetectionResult` JSON (`belief-rogue-detector-result/v6`) | after each successful run |
| `ioc.ce.security-detections.state` | `<session_id>` | `SessionState` JSON (`belief-rogue-detector-state/v13`) | after each successful run, before `output` |

Each run of a session replaces that session's three items; no other session's item changes. A consumer can read or subscribe to one kind by its namespace (exact match), for example all results: `namespace=ioc.ce.security-detections.output`.

Read (cache miss): `list_store_items` with `ce_id`, `namespace=ioc.ce.security-detections.state`, `key=<session_id>`, `metadata_session_id`. Empty result: no prior state. Several results: newest `timestamp`. Any non-200 or transport error: the session is skipped this round. A stored `value` the detector cannot continue (earlier protocol, other configuration, not a state document) is discarded and the session starts from its whole trace (feature 009).

Items in the base namespace `ioc.ce.security-detections` under the old fixed keys `input`, `state` and `output` (written by versions before feature 010) are not read, written or deleted. Consumers must read `ioc.ce.security-detections.output` with the session id as key.

Helper: `make stack-store-query SESSION_ID=<id> [STORE_ITEM=input|state|output|history]`.

Feature 011 adds a fourth kind, `history` (namespace `ioc.ce.security-detections.history`, key `<session_id>`, a JSON array of superseded `output` values, newest last): see `specs/011-detector-output-history/contracts/cognition-store-items.md`.
