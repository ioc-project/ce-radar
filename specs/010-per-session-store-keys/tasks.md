# Tasks: Per-Session Cognition Store Items

**Input**: `/specs/010-per-session-store-keys/` (plan.md, spec.md, research.md, data-model.md, contracts/cognition-store-items.md, quickstart.md, db-migration.md)
**Tests**: included. The fake stores must model the real replace-on-same-`(namespace, key)` rule (FR-011, SC-006).
**Format**: `- [x] T### [P?] [US?] Description with file path`. Paths are relative to `ioc-ce-security-detections/` unless they start with `scripts/`, `specs/`, `Makefile`, `README.md` or `CLAUDE.md` (repo root).
**Identity**: namespace `ioc.ce.security-detections.<kind>` (`input`, `state`, `output`), key = the session id (spec, clarified 2026-11-23).

## Phase 1: Setup

- [x] T001 Confirm the baseline on branch `feat/010-per-session-store-keys`: `uv run pytest -q`, `uv run ruff check .`, `uv run mypy src` all pass before any change

## Phase 2: Foundational (blocks all stories)

- [x] T002 In `src/ioc_ce_security_detections/store.py` keep `STORE_NAMESPACE = "ioc.ce.security-detections"` as the base, keep the kind constants (`INPUT_KEY`, `STATE_KEY`, `STORE_KEY`, whose values stay `"input"`, `"state"`, `"output"`) and add `item_namespace(kind: str) -> str` returning `f"{STORE_NAMESPACE}.{kind}"`; raise `ValueError` for a kind outside the three (so a typo can never write to a new namespace); docstring: the kind is the namespace suffix, the key is the session id (research R2)
- [x] T003 [P] Make the test stores model the real store in `tests/detection_fakes.py` (`FakeStore`) and `tests/fake_oxp.py` (the cognition-store branch of the fake OXP): a POST to an existing `(namespace, key)` replaces `ce_id`, `type`, `value` and `metadata`, sets a new timestamp and keeps the original position (like OXP's `ON CONFLICT (namespace, key) DO UPDATE`); GET filters on exact `namespace`, `key`, `ce_id` and `metadata.session_id`; replace the helpers `by_key(key)` / `stored_by_key(key)` with `by_kind(kind)` / `stored_by_kind(kind)` that select on `namespace == item_namespace(kind)`; `FakeStore.order` records the kind (`input`, `state`, `output`, `read:state`) so existing order assertions keep their meaning
- [x] T004 [P] Add `tests/unit/test_fake_store_identity.py`: the fake store replaces on a repeated `(namespace, key)` even when `ce_id` or metadata differ, keeps insertion order, and keeps items of other namespaces or keys (guards the double itself)

**Checkpoint**: `item_namespace` exists and the fakes behave like OXP; the suite is expected to fail on the old assertions until the stories land.

## Phase 3: User Story 1 - Every session keeps its own results (P1) 🎯 MVP

**Goal**: each session's `input`, `state` and `output` live side by side, and a session's state is read with the identity it was written with.
**Independent Test**: three sessions through the service with the replacing fake store leave nine items, each retrievable by session id, and a cache miss reads the session's own state.

- [x] T005 [P] [US1] Add `tests/unit/test_per_session_items.py` (against `FakeStore`): (a) three sessions detected in turn leave three items in each of the namespaces `ioc.ce.security-detections.input|state|output`, keyed by session id, and the first session's three items are byte-identical after the later sessions ran (SC-001, SC-003); (b) detecting a session again replaces only its own three items; (c) every item has `metadata.session_id`, the CFN-issued `ce_id` and the right namespace; (d) metric labels after many sessions are still exactly `input`, `state`, `output` (SC-005); (e) session ids `a:b`, `a/b`, `a b`, `output`, `state:x`, a 300-character id and two ids differing in one character never collide; (f) the store rejects a write with HTTP 422 (for example an over-long key): that item's write fails with a counted `store_<kind>` failure and an HTTP reason, the session's other items are still attempted, and no other session's item changes
- [x] T006 [US1] In `src/ioc_ce_security_detections/store.py` change `build_item(ce_id, session_id, kind, value, trace_id)` to write `namespace=item_namespace(kind)` and `key=session_id` unchanged (FR-001, FR-002, FR-003); keep `metadata.session_id` and `metadata.trace_id`; update the docstring
- [x] T007 [US1] In `src/ioc_ce_security_detections/detection/service.py` rename the `_write` parameter `key` to `kind` and keep passing the kind to `build_item` and to `record_store`. Leave the debug log `Store write: session=%r key=%s ok=%s` as it is: the printed value is the kind, so `tests/integration/test_detection_no_content_logged.py` and the README's description of the log stay valid (FR-008). Update the comments that say "key"
- [x] T008 [US1] In `src/ioc_ce_security_detections/store.py` change `read_state_item` to query `namespace=item_namespace(STATE_KEY)` and `key=session_id`, keeping `ce_id`, `metadata_session_id`, the newest-timestamp rule and the content-free reasons. It changes in the same step as `build_item` (T006), because a session's state is written and read with one identity; update its docstring (research R3)
- [x] T009 [US1] Update the existing tests to the new identity: `tests/unit/test_store_items.py` (items carry the namespace per kind and key = session id; the read asks for the state namespace and the session id), `tests/unit/test_detection_service.py`, `tests/unit/test_detection_failures.py`, `tests/unit/test_collector.py`, `tests/integration/test_state_cache_limit.py`, `tests/integration/test_state_resume.py`, `tests/integration/test_state_upgrade.py`, `tests/integration/test_real_detector.py`: use `by_kind`/`stored_by_kind`, assert namespaces and keys, and keep every existing behavioural assertion; `tests/integration/test_detection_no_content_logged.py` must pass unchanged

**Checkpoint**: US1 passes on its own, including the cache-miss tests, because the read follows the write.

## Phase 4: User Story 2 - A session continues from its own saved state (P1)

**Goal**: a cache miss reads the session's own state, and nothing else.
**Independent Test**: detect A, detect B, clear the cache, detect A again: the detector receives A's state.

- [x] T010 [P] [US2] Add tests to `tests/unit/test_per_session_items.py` and `tests/unit/test_store_items.py`: (a) after A then B ran, a fresh service (empty cache) receives A's state for A and B's for B; (b) the read asks for `namespace=ioc.ce.security-detections.state` and `key=<session id>` with `ce_id` and `metadata.session_id` (FR-004); (c) if the transport returns two items for the state read, the newest timestamp wins; use a raw `httpx.MockTransport` handler for this, not the replacing `FakeStore` (the real store's identity rule makes it impossible, so this is defensive); (d) no item: the detector starts with no state; (e) items seeded in the base namespace under the old fixed keys (`input`, `state`, `output`) are never read, written or deleted and the session starts from its whole trace (FR-005, spec story 2 scenario 4); (f) a read error (HTTP 500, timeout, connection error) still skips the session for that round and does not start from empty state (FR-006)
- [x] T011 [US2] Check `src/ioc_ce_security_detections/detection/service.py` still discards an unsupported or other-configuration state read from the new namespace (feature 009) and add the end-to-end case to `tests/integration/test_state_upgrade.py`: a v12 state in `ioc.ce.security-detections.state` under the session id is discarded and replaced; the old-layout item in the base namespace is ignored

**Checkpoint**: US2 adds the read-side tests and the legacy-item case; the read change itself landed with US1. US1 and US2 together fix the defect (the shippable MVP).

## Phase 5: User Story 3 - Operators find a session's items easily (P2)

**Goal**: `make stack-store-query` follows the new layout.
**Independent Test**: for a stored session it shows its item; for an unknown session it says nothing is stored.

- [x] T012 [P] [US3] Update `scripts/bash/test-stack.sh` `test_60_store_query`: the request carries `namespace=ioc.ce.security-detections.output` and `key=<session id>` by default; `STORE_ITEM=input` and `STORE_ITEM=state` select those namespaces; an invalid `STORE_ITEM` fails naming `input`, `state` and `output`; the empty-result message names the session and the kind and shows no other item; keep the `ce_id` cases (CFN id from the CE log wins, `IOCCE_CE_ID`, default id) and `OXP_URL`
- [x] T013 [US3] In `scripts/bash/stack.sh` `cmd_store_query`: add `STORE_ITEM` (default `output`; validate against `input|state|output`), query `namespace=ioc.ce.security-detections.$STORE_ITEM` with `key=$SESSION_ID` (replacing `key=output` and the fixed namespace), keep `metadata.session_id`; the empty-result message becomes "nothing stored for session $SESSION_ID in $namespace (...)"; update the header comment of the script
- [x] T014 [US3] Update the `stack-store-query` help text in `Makefile` (`SESSION_ID=<id>`, `STORE_ITEM=output[default]|input|state`, `OXP_URL`, `IOCCE_CE_ID` optional)

**Checkpoint**: all three stories work; `scripts/bash/test-stack.sh test_60` passes.

## Phase 6: Polish and cross-cutting

- [x] T015 [P] Update `specs/008-rogue-detector-session-state/contracts/cognition-store-items.md` to the layout of `specs/010-per-session-store-keys/contracts/cognition-store-items.md` (per-kind namespaces, session-id key, v5/v6/v13 schema versions, the read) with a one-line note that feature 010 superseded the fixed keys (FR-010)
- [x] T016 [P] Update `ioc-ce-security-detections/README.md` (the "Cognition store items" paragraph: namespaces per kind, key = session id, replace-on-same-identity reason, old items ignored, breaking change for consumers of `key=output`, growth of three items per session) and the `stack-store-query` row of the root `README.md`; note in the metrics description that the label `key` of `cognition_store_writes` holds the item kind (`input`, `state`, `output`), kept for dashboard compatibility
- [x] T017 [P] Update the Detection line of `CLAUDE.md` (outside the SPECKIT block): "cognition store namespaces `ioc.ce.security-detections.{input,state,output}`, key = session id (feature 010)" in place of "keys `input`, `state`, `output`"
- [x] T018 Run the full checks: `uv run pytest -q`, `uv run ruff check .`, `uv run mypy src` in `ioc-ce-security-detections`; `shellcheck scripts/bash/stack.sh`; `scripts/bash/test-stack.sh`; fix findings; this includes `tests/integration/test_detection_no_content_logged.py` and `tests/unit/test_detection_failures.py` unchanged as the guard for FR-007 and SC-007
- [x] T019 Confirm SC-006 by mutation: temporarily make `build_item` write the old fixed identity (namespace `ioc.ce.security-detections`, key = kind) and confirm `tests/unit/test_per_session_items.py` fails; revert
- [x] T020 Rebuild the CE image and run `ioc-ce-security-detections/scripts/smoke-container.sh`; then run the `quickstart.md` steps 3 to 5 on the stack (two short experiments with the scratch short config, wait for both detector runs, query both sessions with `make stack-store-query`, list the three namespaces with `curl`) and record the result in the PR description

## Dependencies

- T001 first. T002 before T003 (the fakes import `item_namespace`), both before every story. T004 after T003.
- US1: T005 (tests) while T006, T007, T008 are written; T009 after T006, T007 and T008 (it needs the whole new identity, write and read, to pass).
- US2 needs only its tests after T008 (the read change): T010 after T008; T011 after T010.
- US3 depends only on the layout (T002 done): T012 and T013 can start after the Foundational phase; T014 after T013.
- Polish last; T019 needs T005, T018 needs everything.

## Parallel examples

- Foundational: T003 and T004 together after T002.
- US1: T005 while T006, T007 and T008 are written; T009 after.
- US2 and US3 are independent of each other: T010, T012 together.
- Polish: T015, T016, T017 together.

## Implementation strategy

1. MVP: Phases 1 to 4 (US1 and US2). The store identity is per session and the state read follows it; this fixes the overwrite.
2. Then US3 (helper and Makefile), then polish and the stack check.
3. Commit per phase; run the suite at each checkpoint. Ship all of it in one release: the helper still queries the old layout until T013, so a partial release would show "nothing stored".
