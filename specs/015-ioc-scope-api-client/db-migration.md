# Storage Migration: ioc-scope-api package and scope submodule

**Verdict**: No-op. No namespace, key, schema, index or backfill changes. See [data-model.md](data-model.md).

## What is stored

Cognition store items per session in namespaces `ioc.ce.radar.{input,state,output,history}`, key = session id, written through the SCOPE API. Detector state carries `belief-rogue-detector-state/v13`.

## Why nothing changes

- The request bodies keep the same fields and values; only the Python class that builds them changes (`scope.models.cognition_store.StoreItemRequest`). A test serializes both and compares the JSON.
- The detector's pinned prompts, schemas and state version string are untouched; the golden test guards them.
- The event schema is byte-identical in the new submodule (research R6).

## Checks

1. Golden replay is byte-equal before and after.
2. Request body contract test for `create_store_item` (no field added, `type` and unset metadata omitted).
3. Full stack run: an item written by the old build is read back by the new one, and the reverse.

## Rollback

Revert the merge. Items written by either build are valid for the other.
