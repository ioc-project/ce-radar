# Research: Per-Session Cognition Store Items

## R1: What identifies a store item

**Finding** (OXP source in the `ioc-scaling-oxp` submodule): `cognition_store_items` has `UNIQUE (namespace, key)` (`ioc-analytics-api/api/oxp/api/__init__.py`); `STORE_ITEM` is `INSERT … ON CONFLICT (namespace, key) DO UPDATE SET ce_id, type, value, metadata, timestamp` (`query_builders/cognition.py`); `docs/cognition_store.md`: "An existing (namespace, key) is replaced, even if its ce_id differs." `metadata.session_id` is a filterable attribute only. Reads return items in insertion order without pagination; filters are exact-match and ANDed.
**Consequence**: the key must carry everything that should coexist: the kind and the session. `ce_id` and metadata cannot.

## R2: Where the kind goes (clarified 2026-11-23)

**Decision**: the kind is part of the namespace, `ioc.ce.security-detections.<kind>` with `<kind>` one of `input`, `state`, `output`, built by one function, `item_namespace(kind)`; the key is the session id exactly as received.
**Rationale**: the user's decision. The identity `(namespace, key)` is then `(kind, session_id)` with no encoding at all, so it is injective by construction: two sessions never share a key within a namespace, and the three kinds of one session never share a namespace. The namespace is an exact-match filter and the scope of subscriptions in OXP, so a consumer can read or subscribe to one kind (for example only results) without listing keys. The base `ioc.ce.security-detections` stays the CE-specific prefix.
**Alternatives**: `<kind>:<session_id>` keys in one namespace (earlier draft; needed an argument for unambiguity and a prefix match to list one kind); `<session_id>:<kind>` (ambiguous when the id holds `:`); hashing the session id (unreadable).
**Note**: a session id must be non-empty (the store requires a non-empty key); ids come from the event schema, which requires one.

## R3: Keep the metadata filter on the state read

**Decision**: read the state with `namespace=ioc.ce.security-detections.state`, `key=<session_id>` and keep `metadata.session_id` as a second filter.
**Rationale**: the namespace and key already identify the session, so the filter is redundant; keeping it is a safeguard if a foreign writer ever used the same key with other metadata, and costs nothing. The newest-timestamp rule for several results stays.

## R4: Old fixed-key items

**Decision**: neither read, written nor deleted (FR-005). They sit in the base namespace under the keys `input`, `state` and `output`, which no new read or write touches. A session whose state was only under the old `state` key restarts from its whole trace, which the detector supports and feature 009 already does for unsupported states.
**Rationale**: the old items belong to arbitrary sessions (the last writer), so reading them could only mislead; the store has no per-item delete in the API, so cleanup is not possible from the CE anyway.

## R5: Metrics and logs

**Decision**: `record_store(success, key=kind)` and the `Store write: … key=<kind>` debug log keep the kind, not the session id. The failure stages `store_input|state|output` are unchanged.
**Rationale**: FR-008 and the bounded label set (`STORE_KEYS`).

## R6: Helper

**Decision**: `stack.sh store-query` builds `namespace=ioc.ce.security-detections.<kind>` and `key=<SESSION_ID>`; the kind comes from `STORE_ITEM` (`input|state|output`, default `output`, an invalid value fails naming the valid ones); `ce_id` and `metadata.session_id` filters stay. The "nothing stored" message names the session and kind and never falls back to another session's item. The Makefile target's help text names `STORE_ITEM`.
**Alternatives**: a positional argument (the make target takes variables everywhere else).

## R7: Tests must model the real store

**Finding**: `FakeStore` and the fake OXP append items, so they cannot show the overwrite and hid this defect.
**Decision**: both replace an item on a repeated `(namespace, key)`, keep the original insertion position and set a new timestamp, as the real store does. New tests: three sessions keep all nine items; a state read for A after B ran returns A's state; ids with `:`, `/`, spaces and key-like ids never collide; legacy fixed-key items are ignored; and a test that fails if the identity stops carrying the session or the kind.

## R8: Growth

**Decision**: accepted and documented (spec edge case). Three items per session accumulate; retention is a follow-up because the API has no delete for items.
