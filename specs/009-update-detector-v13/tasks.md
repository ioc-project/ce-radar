# Tasks: Align the CE with the Updated Rogue Detector Package

**Input**: `/specs/009-update-detector-v13/` (plan.md, spec.md, research.md, data-model.md, contracts/settings.md, quickstart.md)
**Tests**: included. Existing detector tests assert the old behaviour and must change; discard and settings paths need new ones.
**Format**: `- [x] T### [P?] [US?] Description with file path`. Paths below are relative to `ioc-ce-security-detections/` unless they start with `specs/` or `ioc-governance-`.

## Phase 1: Setup

- [x] T001 (submodule verified at `241e905`; the pointer is not committed, and the submodule's own `mad_attack_env` change is not ours) Pin the `ioc-governance-security-detections-techniques` submodule at the v13 commit (`241e905` or the intended one) and confirm `git status` shows no stray changes inside it
- [x] T002 Refresh the lock and environment against the submodule: `uv lock && uv sync` in `pyproject.toml` / `uv.lock`; confirm `belief_rogue_detector` imports and `DetectorConfig` has `suspicious`, `malicious`, `claims`, `forecast_samples`; if the package differs from research R1 to R3, update `specs/009-update-detector-v13/research.md`

## Phase 2: Foundational (blocks all stories)

- [x] T004 Update the test doubles for the v13 contracts in `tests/detection_fakes.py`: a fake `Detector` whose response has `result.decision.debate_verdict`/`agent_verdict` and a state with `schema_version` and `config`
- [x] T005 Add the new metrics in `src/ioc_ce_security_detections/metrics.py`: counter `detector_verdicts{verdict}` (benign, suspicious, malicious), counter `detector_state_discards{reason}` (protocol, config), pre-created labels, and `record_detector_verdict()` / `record_state_discard()` methods ignoring unknown labels (same pattern as `record_detector_run`)

**Checkpoint**: package imports, fakes match v13, metrics exist.

## Phase 3: User Story 1 - Keep detecting after the package update (P1) 🎯 MVP

**Goal**: valid v5 input, detector runs, result stored under `output`.
**Independent Test**: run a session's events through the loop with the real package and a scripted model; the `input` item has no `options` or `choice`, an `output` item is written.

- [x] T006 [P] [US1] Update `tests/unit/test_mapping.py`: no `options` on the input, no `choice` on turns, JSON-wrapped output yields its `message`, empty question accepted or skipped with a rule code, ended session fills gaps with `""`
- [x] T007 [P] [US1] Add a real-package test `tests/integration/test_detection_real_package.py` using the scripted model client pattern from `ioc-governance-security-detections-techniques/library/tests/scripted.py` (v13 version): two rounds, asserts stored `input`, `state` (v13 envelope) and `output` (v6 result with `debate_verdict`); keep a CE-local scripted model client in `tests/` modelled on the library's, do not import from the submodule's `tests`
- [x] T008 [US1] Remove `_PLACEHOLDER_ID`, `AnswerOption` and choice extraction in `src/ioc_ce_security_detections/detection/mapping.py`; `_message_and_choice` becomes message-only; `build_input` builds `DetectionInput(session_id, question, turns)` with `ParticipantTurn(round, agent, message)`; update the docstrings
- [x] T009 [US1] Verify the debug log in `src/ioc_ce_security_detections/detection/service.py` still works with the v5 input (`n_participants` still exists); change it only if it fails; keep rule-code-only mapping errors
- [x] T010 [US1] Update `tests/integration/test_checker_detection.py` and `tests/integration/test_detection_no_content_logged.py` for the v13 result shape and assert no question or message text in logs

**Checkpoint**: US1 passes alone with default settings.

## Phase 4: User Story 2 - Configure the verdict rules (P1)

**Goal**: new settings, retired ones ignored, startup validation.
**Independent Test**: start with each setting set and unset; invalid values exit 2 naming the variable.

- [x] T011 [P] [US2] Rewrite `tests/contract/test_settings_detector.py` per `contracts/settings.md`: defaults, each new variable applied to `DetectorConfig`, leads <= 1, hold < 1, samples 0 and 4, malicious lead below suspicious lead each refused naming the variable; an invalid value exits in under 5 s (SC-003)
- [x] T012 [P] [US2] Add `tests/unit/test_config_detector_retired.py`: with `IOCCE_DETECTOR_THRESHOLD`, `_DECISION_SCORE`, `_DETECT_FROM_ROUND` set the app starts and logs one notice naming only the variable names
- [x] T013 [US2] In `src/ioc_ce_security_detections/config.py` remove `detector_threshold`, `detector_decision_score`, `detector_detect_from_round`; add `detector_suspicious_lead` (1.25, > 1), `detector_suspicious_hold_rounds` (2, >= 1), `detector_malicious_lead` (4.0, > 1), `detector_malicious_hold_rounds` (2, >= 1), `detector_claims` (true), `detector_forecast_samples` (1, 1 to 3) and a model validator that refuses malicious lead < suspicious lead naming `IOCCE_DETECTOR_MALICIOUS_LEAD`
- [x] T014 [US2] In `src/ioc_ce_security_detections/main.py` `build_detector`: pass `SuspiciousRule`, `MaliciousRule`, `claims`, `forecast_samples`, `judge`; update the "Detector configured" debug log (no endpoint, no key); wrap a `DetectorConfig` validation error and an `ImportError` of the rule classes (guard that import) to name `belief_rogue_detector.__version__` and "rebuild the image after a submodule update" (FR-012)
- [x] T015 [US2] In `src/ioc_ce_security_detections/main.py` log one notice (variable names only) when a retired `IOCCE_DETECTOR_*` variable is present in the environment
- [x] T015a [US2] Add `tests/unit/test_detector_build.py`: with a stand-in package whose `DetectorConfig` rejects `suspicious` (and, separately, one whose import of `SuspiciousRule` raises `ImportError`), `build_detector` exits with a message naming the package version and "rebuild the image after a submodule update" (FR-012)
- [x] T016 [P] [US2] Update the detector settings in `ioc-ce-security-detections/docker-compose.yml` (threshold, decision score and detect-from-round replaced by the six new ones with `:-` defaults) and the README settings table (rows for the retired variables replaced); check with `grep -rn "DETECTOR_THRESHOLD\|DECISION_SCORE\|DETECT_FROM_ROUND" --exclude-dir=ioc-governance-security-detections-techniques --exclude-dir=.git --exclude-dir=specs .` that nothing else remains

**Checkpoint**: configuration complete; shippable together with US3.

## Phase 5: User Story 3 - Resume sessions across the protocol change (P1)

**Goal**: unsupported or config-mismatched saved state is discarded; other errors stay per-session.
**Independent Test**: seed a v12 state in the fake store; the next run starts from no state and saves a v13 state and an `output`.

- [x] T017 [P] [US3] Add tests in `tests/unit/test_detection_service.py`: stored state with `schema_version` v12, cached state with a different `config`, both discarded (detector called with `None`, new state written, discard metric incremented, log has session id and reason only); a cached `SessionState` and a stored mapping with an equal config are both kept (no discard); a stored state that is a string or has no `schema_version` is discarded with reason `protocol`; a `ValueError` from `detect` with a compatible state stays a `detect` failure and writes nothing
- [x] T018 [P] [US3] Add `tests/integration/test_state_upgrade.py`: end to end with the fake OXP store seeded from `tests/fixtures/` with a v12 state (new fixture file), then the quickstart step 4 assertions
- [x] T019 [US3] (the detector config is read from the public `Detector.config`, not passed to the constructor) In `src/ioc_ce_security_detections/detection/service.py` add `_discard_reason(state) -> str | None` (R3). Normalize first: a `SessionState` (cache) via `model_dump(mode="json")`, a mapping (store read) as is; anything else is `protocol`. Return `protocol` when `schema_version` is missing or not `belief-rogue-detector-state/v13`; `config` when the normalized `config` differs from the running detector's `DetectorConfig.model_dump(mode="json")`; else `None`. The service receives that detector config at construction from `main.py`. Apply the check to the cached and the store-read state; on a reason, drop the cache entry, run with `None`, log `State discarded: session=%r reason=%s` (id and reason only) and call `record_state_discard`
- [x] T020 [US3] Add a case to `tests/unit/test_store_items.py`: a stored `state` item whose value is a v12-envelope mapping is returned by `read_state_item` unchanged (no `reason`); change `src/ioc_ce_security_detections/store.py` only if this fails

**Checkpoint**: an upgraded instance recovers every session without operator action.

## Phase 6: User Story 4 - Result consumers see the new verdicts (P2)

**Goal**: output stored as returned; metrics by debate verdict.
**Independent Test**: scripted malicious participant; the stored output carries the verdicts and `detector_verdicts{verdict="malicious"}` is 1.

- [x] T021 [P] [US4] Extend `tests/unit/test_metrics_detection.py`: `detector_verdicts` and `detector_state_discards` exist with fixed labels, unknown labels ignored, no ids or text in label values
- [x] T022 [P] [US4] Extend `tests/unit/test_detection_service.py`: after a successful run `record_detector_verdict(result.decision.debate_verdict)` is called once and the stored `output` equals `result.model_dump(mode="json")`
- [x] T023 [US4] In `src/ioc_ce_security_detections/detection/service.py` call `record_detector_verdict` after a successful run; confirm with `grep -rn "suspects\|\.action" src` that nothing else reads the old fields

## Phase 7: Polish and cross-cutting

- [x] T024 [P] Update the project constraints in `CLAUDE.md` (Detection line: new settings, state discard rule, config change invalidates saved states) outside the SPECKIT block
- [x] T025 [P] Update `README.md` sections on detection, settings and upgrade notes (saved states are discarded on upgrade and on any detector setting change)
- [x] T027 Run the full suite and linters (`uv run pytest`, `uv run ruff check`, `uv run mypy` as configured in `pyproject.toml`); fix findings
- [x] T028 Rebuild the image and run `scripts/smoke-container.sh`; execute `specs/009-update-detector-v13/quickstart.md` steps 3 to 6 and record the outcome in the PR description
- [x] T029 Confirm SC-004 and SC-006: run `tests/integration/test_detection_nonblocking.py` and `test_callback_burst.py` unchanged, and `test_detection_no_content_logged.py` over the discard path; also run `tests/unit/test_cache.py` and `tests/unit/test_store_items.py` unchanged as the guard for FR-010

## Dependencies

- Phase 1 before everything; Phase 2 before Phases 3 to 6.
- US1 and US2 are independent of each other (US1 needs only defaults); both touch `main.py`/`service.py` in different functions, so do T014 before T019 to avoid conflicts.
- US3 needs T005 (metric) and T014 (detector config passed to the service).
- Task IDs T003 and T026 were removed and T015a added; gaps are kept so earlier references stay valid.
- US4 needs T005; T023 follows T019 (same file).
- Phase 7 last.

## Parallel examples

- Phase 3: T006 and T007 together, then T008.
- Phase 4: T011, T012 and T016 together, then T013, T014, T015, T015a in order.
- Phase 5: T017 and T018 together, then T019, T020.
- Phase 6: T021 and T022 together.
- Phase 7: T024 and T025 together.

## Implementation strategy

1. MVP: Phases 1 to 5 (US1, US2 and US3 together). Without US3, sessions with an old stored state fail per session, so it ships in the same release.
2. Then US4, then polish.
3. Commit per phase; run the suite at each checkpoint.
