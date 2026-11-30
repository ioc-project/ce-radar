# Storage Migration: Absorb the Detector Library and Attack Environment

**Verdict**: No-op. No store schema, namespace, key, index or backfill changes. See [data-model.md](data-model.md).

## What is stored

Cognition store items per session, as set by features 008 to 011: namespaces `ioc.ce.radar.input`, `ioc.ce.radar.state`, `ioc.ce.radar.output`, `ioc.ce.radar.history`; key = session id. Detector state is a JSON document carrying `schema_version = "belief-rogue-detector-state/v13"` and data fields only (no Python module path), plus RADAR's in-memory LRU read back from the store on a miss.

## Why nothing changes

- The state version string and the three JSON schemas are pinned and not touched (research R1).
- The move changes the Python import path only; serialized documents contain no import paths.
- The detector configuration used to decide whether a saved state still applies is derived from settings, not from the module location.

## Checks

1. Golden replay: the same scripted session gives byte-equal result and state JSON before and after (research R14).
2. A state document saved before the move (fixture) is read back and used by the moved code; an earlier-protocol document (`/v12`) is still discarded with the session restarting (existing tests `test_state_upgrade`, `test_store_items`, `test_detection_service`).

## Rollback

Revert the merge. Because nothing in the store changed, items written by the new code are valid for the old code.
