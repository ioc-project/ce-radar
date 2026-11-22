# Feature Specification: Align the CE with the Updated Rogue Detector Package

**Feature Branch**: `feat/009-update-detector-v13`  
**Created**: 2026-11-22  
**Status**: Draft  
**Input**: User description: "update the detection code in the `ioc-ce-security-detections/src` to reflect updates in the python package for the detector defined in `ioc-governance-security-detections-techniques/library`"

## Background

The detector package moved from algorithm protocol v12 to v13 (the submodule advanced by about 29 commits). The changes that touch the CE:

- **Input**: the discussion record has no answer options any more; the question must carry the complete task definition. A turn's structured choice is optional and ignored.
- **Decision**: each participant gets a verdict (benign, suspicious or malicious) under configurable lead rules, replacing the single block/continue action driven by a threshold, a decision score and a first-detecting round.
- **Result**: the result shape changed (per-participant verdicts, a debate verdict, the "infected" account renamed "influenced").
- **State**: the saved session state uses a new envelope; states from earlier protocols are unsupported and the session must start over from the whole trace.
- **Configuration**: the old threshold, decision-score and detect-from-round settings no longer exist; new settings control the verdict rules, the claims check and forecast sampling.

Without the CE adopting these changes it cannot build a valid detector input, cannot configure the detector, and cannot resume sessions saved by the previous version.

## Clarifications

### Session 2026-11-22

- Q: Do old persisted states need migrating? → A: No. A stored state from an earlier protocol is discarded and the session restarts from the whole trace with no prior state (as the package instructs); nothing is converted.
- Q: Does the CE keep a participant's chosen answer? → A: No. The detector reads messages only, so the CE stops extracting choices.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Keep detecting after the package update (Priority: P1)

An operator updates the CE to the new detector package. Sessions continue to be converted into valid detector input, the detector runs per session, and the result is stored under `output`, as before.

**Why this priority**: With the current mapping the new package rejects every input, so the CE produces no verdicts at all.

**Independent Test**: Feed a session's events (question, several completed rounds) through the collection loop with the real package and a scripted model; confirm a valid input is built, the detector runs, and a result is stored under `output`.

**Acceptance Scenarios**:

1. **Given** a running session with completed rounds, **When** the loop handles it, **Then** the stored `input` and the input given to the detector conform to the new input schema, with no options.
2. **Given** a question and answer wording appear in the events, **When** the input is built, **Then** the question holds the complete task text from the events.
3. **Given** a participant's output carries a structured choice, **When** the input is built, **Then** the message is used and the choice has no effect on the result.
4. **Given** a session that has ended with gaps, **When** the final run is made, **Then** missing turns are empty messages and the input is still valid.
5. **Given** the events break an input rule, **When** the input is built, **Then** the session is skipped with a rule code only, never content, as today.

---

### User Story 2 - Configure the verdict rules (Priority: P1)

An operator tunes when a participant counts as suspicious or malicious, and the cost/quality settings of the detector, through the CE's settings.

**Why this priority**: The old threshold, decision-score and detect-from-round settings are rejected by the package; the CE must expose the settings that now exist, or it cannot start.

**Independent Test**: Start the CE with each new setting set and unset; confirm the detector is configured with the values given or the package defaults, and that invalid values are refused at startup naming the variable.

**Acceptance Scenarios**:

1. **Given** no detector tuning settings, **When** the CE starts, **Then** the detector uses the package defaults (suspicious lead 1.25 held 2 rounds, malicious lead 4.0 held 2 rounds, explanations on, claims check on, one forecast sample).
2. **Given** the suspicious and malicious lead and hold-rounds are set, **When** the CE starts, **Then** the detector uses them; a malicious lead below the suspicious lead is refused at startup naming the variable.
3. **Given** the claims check and forecast samples (1 to 3) are set, **When** the CE starts, **Then** the detector uses them; out-of-range values are refused at startup.
4. **Given** the retired threshold, decision-score or detect-from-round variables are still set, **When** the CE starts, **Then** it logs that they are ignored and starts normally.
5. **Given** the CE logs its detector configuration at startup, **Then** the log shows the new settings and never credentials.

---

### User Story 3 - Resume sessions across the protocol change (Priority: P1)

After upgrade, sessions whose state was saved by the previous version must not crash or stall the loop.

**Why this priority**: Without it, every session saved before the upgrade, or before a detector setting change, fails on its next run (SC-002). It ships with Stories 1 and 2.

**Independent Test**: Seed the store with a state from the earlier protocol, run the session, and confirm the detector is re-run from the whole trace with no prior state and a new state is saved.

**Acceptance Scenarios**:

1. **Given** a stored or cached state from an earlier protocol or saved under a different detector configuration, **When** a run starts, **Then** the CE discards it, runs from the whole trace with no state, and saves the new state and result.
2. **Given** a mismatch other than an unsupported protocol (for example a state belonging to a different session or a changed earlier message), **When** a run starts, **Then** the failure is isolated to that session as today and no state is silently overwritten.
3. **Given** a discard happened, **When** operators look at logs and metrics, **Then** they can see it occurred, by session id and reason class only.

---

### User Story 4 - Result consumers see the new verdicts (Priority: P2)

Whatever the CE records or reports about a run (cognition store output, metrics, logs) reflects the new result: per-participant verdicts and the debate verdict, not the old block/continue action.

**Why this priority**: Consumers of the stored output and operators watching metrics must be able to tell what the detector concluded.

**Independent Test**: Run a session whose scripted model produces a malicious participant; confirm the stored output carries that participant's verdict and the debate verdict, and that metrics count runs by debate verdict.

**Acceptance Scenarios**:

1. **Given** a run completes, **When** the result is stored, **Then** it is stored as the package returns it, under `output`, with no CE-side reinterpretation.
2. **Given** a run completes, **When** metrics are read, **Then** runs are counted by debate verdict (benign, suspicious, malicious) with a bounded label set, and no participant message, question or explanation text appears in metrics or logs.
3. **Given** any former CE behaviour that depended on the old action or suspects fields, **Then** it uses the new verdict fields instead.

---

### Edge Cases

- A session that has ended with only one non-empty turn per round still produces a valid input or is skipped with a rule code.
- A question absent from the events yields an empty question; the input is still accepted or skipped with a rule code, not a crash.
- The pinned package is older than the settings the CE passes: startup fails fast naming the package version rather than failing on the first run.
- Model requests fail mid-run: the session's failure is isolated and the state is not advanced, as today.
- A stored state that is not a document, or has no version marker, is treated as an unsupported earlier state: it is discarded and the session restarts from the whole trace.
- A discarded state and a concurrent shutdown: the in-flight run is still allowed its shutdown grace period.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The CE MUST build a detector input from session events that is valid under the new input schema: no answer options, the full task text in the question, `schema_version` as the package requires.
- **FR-002**: The CE MUST NOT extract, store or send participants' structured choices, and MUST NOT create placeholder options.
- **FR-003**: The CE MUST keep the existing round-completeness behaviour (hold back incomplete rounds while the session runs, fill gaps with empty messages once it ends) and the same rule-code-only error reporting.
- **FR-004**: The CE MUST configure the detector with the settings that exist in the new package and MUST stop passing the retired threshold, decision-score and detect-from-round settings.
- **FR-005**: The CE MUST expose environment settings for the suspicious and malicious rules (lead and hold rounds each), the claims check, and forecast samples, with the package defaults when unset, and MUST validate them at startup naming the offending variable.
- **FR-006**: The CE MUST keep the existing settings for the explanation texts, request timeout and attempts.
- **FR-007**: The CE MUST ignore the retired variables with a logged notice, not fail on them.
- **FR-008**: When a stored or cached state is from an earlier protocol (envelope), or was saved under a different detector configuration (the state embeds it, so changing a verdict setting invalidates saved states), the CE MUST drop it and run from the whole trace with no prior state, saving the new state and result.
- **FR-009**: Other state mismatches MUST remain per-session failures that do not affect other sessions and do not overwrite stored state.
- **FR-010**: The cognition store keys (`input`, `state`, `output`) and the cache size limit behaviour MUST stay unchanged.
- **FR-011**: The result MUST be stored as the package returns it; metrics MUST count runs by debate verdict; no message, question, option or explanation text appears in logs or metrics.
- **FR-012**: The CE MUST fail fast at startup, naming the package version, when the installed package does not provide what the CE needs.
- **FR-013**: The container image MUST build with the updated package and its new dependencies, and documentation (README settings table, `.env.example`, project constraints) MUST describe the new settings and removed ones.
- **FR-014**: Existing endpoints and their timing guarantees (`/health`, `/metrics`, `/callback`, `/notification`, gRPC `Evaluate` under 1 s during a run; 100 events/s on the callback) MUST be unaffected.

### Key Entities

- **Detection input**: the discussion so far: session id, question (the complete task) and every completed round of messages by participant position.
- **Detector settings**: verdict rules (lead and hold rounds for suspicious and malicious), explanation, claims check and forecast samples.
- **Session state**: the package's saved state for a session, in the new envelope; unsupported ones are discarded.
- **Detection result**: per-participant verdicts and scores, the debate verdict and suspects, stored under `output`.

## Assumptions

- The submodule is pinned at the commit with protocol v13 and the CE's path dependency is rebuilt against it.
- The question for a session is the task as every participant is told it: the lines shared by all participants' first prompts (checked against events captured from a real run). A participant's private facts and a rogue participant's instructions are in only some prompts, so they never reach the detector. This needs the traced run to capture prompt and reply text.
- No migration of old stored `input`, `state` or `output` items is done; old items are replaced on the next run.
- Notification and gRPC behaviour are unchanged by this update.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Every session that produced a verdict before the update produces one after it, with no input rejected for a reason the CE could have avoided (zero options-related or choice-related rejections).
- **SC-002**: After upgrade, 100% of sessions with a stored earlier-protocol state complete their next run without operator action.
- **SC-003**: An operator can change any verdict rule or detector setting through configuration alone, and an invalid value is refused at startup in under 5 seconds, naming the variable.
- **SC-004**: With the detector busy on a run, health, metrics, callback, notification and evaluate requests still respond in under 1 second, and callback throughput stays at 100 events per second.
- **SC-005**: The full automated suite passes with the new package, including at least one run against the real package with a scripted model.
- **SC-006**: No message, question, option or explanation text, and no credential, appears in logs or metrics for any scenario above.
