# Storage Migration: ioc-scope-client package

**Verdict**: No-op. No namespace, key, schema, index or backfill changes. See [data-model.md](data-model.md).

## Why nothing changes

- Request bodies keep the same fields and values; only the Python class that builds them changes (`scope_client.models.StoreItemRequest`). A contract test serializes the old and new bodies and compares the JSON (`type` and unset metadata omitted, `value` verbatim).
- The detector's pinned prompts, schemas and state version are untouched; the golden test guards them.

## Checks

1. Golden replay byte-equal before and after.
2. Body contract test for the store write and the three query-string shapes.
3. Full stack run: an item written by the old build is read by the new one, and the reverse.

## Rollback

Revert the merge. Items written by either build are valid for the other.
