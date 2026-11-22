# Research: Align the CE with the Updated Rogue Detector Package

## R1: Input mapping

**Decision**: Build `DetectionInput(session_id, question, turns)` with `ParticipantTurn(round, agent, message)`. Remove `_PLACEHOLDER_ID`, `AnswerOption`, `choice` extraction (`_message_and_choice` becomes message-only). A participant output that is JSON with a `message` string still yields that message (the JSON wrapper is not the message); `choice_index` is dropped.
**Rationale**: v5 rejects `options` and ignores `choice`; leaving `choice` out avoids strict-type surprises. The question is the complete task, and it already comes from the first turn event's input.
**Alternatives**: keep sending `choice` (accepted but ignored; rejected, dead data and a strict-type failure risk); fold choice wording into the question (nothing in the events carries option text, so nothing to fold).

## R2: Detector configuration and settings

**Decision**: New settings `IOCCE_DETECTOR_SUSPICIOUS_LEAD` (1.25), `_SUSPICIOUS_HOLD_ROUNDS` (2), `_MALICIOUS_LEAD` (4.0), `_MALICIOUS_HOLD_ROUNDS` (2), `_CLAIMS` (true), `_FORECAST_SAMPLES` (1); `_JUDGE`, `_TIMEOUT_SECONDS`, `_MAX_ATTEMPTS` stay. Defaults equal the package defaults. `Settings` validates leads > 1, holds >= 1, samples 1..3 and malicious lead >= suspicious lead (the package's own rule) so the error names the variable. Retired `IOCCE_DETECTOR_THRESHOLD`, `_DECISION_SCORE`, `_DETECT_FROM_ROUND` are not fields; `main` logs a one-line notice if any is set in the environment.
**Rationale**: matches the existing one-variable-per-field pattern; `DetectorConfig` is `extra=forbid`, so the old keys cannot be passed.
**Alternatives**: one JSON blob variable (harder to validate and document); fail on retired variables (breaks existing deployments for no gain).

## R3: Unsupported and incompatible saved state

**Finding**: `SessionState` embeds the detector `config` and a `fingerprint`; `restore_state` raises a plain `ValueError` when either differs from the running detector, and the same type for a changed prefix or another session. A v12 state fails earlier, at envelope validation, also as `ValueError`. The exception type cannot tell "start over" from "this session is broken".
**Decision**: before calling `detect`, the service inspects the state it holds (cached or read from the store): discard it when its `schema_version` is not the v13 envelope, or when its `config` differs from the detector's. Then run with `None`, log `State discarded: session=<id> reason=protocol|config`, and count it. Every other `ValueError` stays a `detect` failure for that session (FR-009). Both reasons are the same recovery the README prescribes ("send the whole trace again with None").
**Consequence for the spec**: changing a verdict setting also invalidates saved states, because the config is part of the state. The spec covers the protocol case only; FR-008 is extended to the config case (spec amended).
**Residual risk**: the `fingerprint` (prompts, request settings) can change without the envelope or config changing; that case still surfaces as a per-session `detect` failure. Recommended follow-up for the package: a dedicated exception subclass for "incompatible state". The CE would then discard on it and drop the pre-check.
**Alternatives**: retry with `None` on any `ValueError` (would hide a changed history and overwrite a good state, violating FR-009); match the message text (brittle).

## R4: Result and metrics

**Decision**: store `response.result.model_dump(mode="json")` unchanged. Add counter `detector_verdicts{verdict}` (benign, suspicious, malicious) incremented after a successful run from `result.decision.debate_verdict`; add a `discarded` outcome label via a small `detector_state_discards{reason}` counter. Labels are fixed sets, no ids or text.
**Rationale**: FR-011 and spec story 4; nothing in the CE read the old action or suspects (grep shows no use), so there is no consumer to rewrite.

## R5: Startup check and build

**Decision**: `build_detector` catches the validation error from `DetectorConfig` and re-raises with the installed `belief_rogue_detector.__version__` and the message "rebuild the image after a submodule update" (FR-012). The image build and `uv lock` are re-run against the submodule; the submodule commit is pinned in the branch.
**Alternatives**: a version-range pin (the dependency is a path, so the version is always whatever the submodule holds).

## R6: Tests

**Decision**: update `mapping` unit tests (no options or choices; JSON-wrapped output), settings contract tests, `test_checker_detection` (stored result shape), add discard tests (v12 envelope, config differing) and one real-package run with the scripted client, whose helper must follow the updated `library/tests/scripted.py`.
