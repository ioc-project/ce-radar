# Feature Specification: Absorb the Detector Library and Attack Environment

**Feature Branch**: `feat/014-absorb-detector-attack-env`  
**Created**: 2026-11-25  
**Status**: Draft  
**Input**: User description: "Migrate the package `ioc-governance-security-detections-techniques/library/belief_rogue_detector/` to be a subpackage of the `ioc-radar/` project. Also, migrate the `ioc-governance-security-detections-techniques/mad_attack_env` project to this repo. Check for any remaining references to the `ioc-governance-security-detections-techniques` module."

## Clarifications

### Session 2026-11-25

- Q: Should this feature also move RADAR from the private `oxp-client` package to the public `ioc-scope-api` package? → A: No. Out of scope for now: the functions RADAR needs are to be added in a later `ioc-scope-api` release, so `oxp-client` stays as is.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - RADAR builds and runs without the techniques repository (Priority: P1)

A RADAR maintainer clones this repository and builds, tests and runs the service. The rogue-agent detector that RADAR calls is part of the RADAR project itself, so no second repository has to be checked out, kept at a matching revision, or rebuilt after an update. Behaviour of the running service is the same as before the move.

**Why this priority**: This is the core of the request. The detector is the heart of RADAR, and today it can only be obtained through a separate repository, which complicates every build, image and review.

**Independent Test**: Delete (or never fetch) the techniques repository checkout, then build the service image, run the RADAR test suite and run a session through the service. Everything succeeds, and detection results for a fixed recorded session are identical to those produced before the move.

**Acceptance Scenarios**:

1. **Given** a fresh clone with the techniques repository not fetched, **When** a maintainer installs RADAR's dependencies and runs its tests, **Then** installation and all tests succeed without any path outside this repository.
2. **Given** the same fresh clone, **When** the service image is built, **Then** the build succeeds and the image contains the detector as part of the RADAR package.
3. **Given** a recorded session replayed before and after the move with the same settings, **When** the detector runs, **Then** verdicts, scores and stored outputs are equal.
4. **Given** the detector's own test suite from the techniques repository, **When** it runs in its new location, **Then** it passes with no assertion loosened.

---

### User Story 2 - Attack environment lives in this repository (Priority: P2)

A user who generates benign and attacked multi-agent debate traffic for the full-stack environment uses the attack environment from this repository. Its commands, configuration and container definition work from here, and the full-stack scripts and the platform deployment definitions point at it instead of at a submodule.

**Why this priority**: The attack environment feeds the full-stack environment with the traffic RADAR is meant to detect. It must move so that the techniques repository can be dropped, but RADAR itself runs without it, so it ranks below Story 1.

**Independent Test**: From a fresh clone, start the full-stack environment with the attack scenarios and confirm that debate traffic is generated, reaches the platform and is picked up by RADAR, and that the attack environment's own tests pass.

**Acceptance Scenarios**:

1. **Given** a fresh clone, **When** a user runs the attack environment's test suite from its new location, **Then** all tests pass.
2. **Given** a fresh clone, **When** a user starts the full-stack environment with an attack scenario (for example the colluding hidden-bench or MMLU-Pro scenarios), **Then** traffic is generated from the in-repository attack environment and the existing stack smoke tests pass.
3. **Given** the onboarding definitions for the benign and colluding scenarios, **When** they are used, **Then** they refer to the attack environment's new location and work without edits by the user.

---

### User Story 3 - No remaining dependence on the techniques repository (Priority: P3)

A maintainer searches the repository for any remaining mention of the techniques repository. Every hit is either removed or deliberately kept and explained (historical specifications). The submodule entry is gone, and a repeatable check keeps it that way.

**Why this priority**: It closes the migration and prevents regressions, but only has meaning once Stories 1 and 2 are done.

**Independent Test**: Run the repository-wide reference check. It reports no tracked file outside the historical-spec exemption that mentions the techniques repository, its detector library path or its attack-environment path as an external location.

**Acceptance Scenarios**:

1. **Given** the finished migration, **When** the maintainer lists the repository's submodules, **Then** the techniques repository is not among them and its folder is absent from a fresh clone.
2. **Given** the finished migration, **When** the reference check runs, **Then** it passes, and it fails if a reference to the techniques repository is reintroduced.
3. **Given** project documentation and instruction files, **When** they are read, **Then** they describe the detector and attack environment as part of this repository, with correct paths and commands.

---

### Edge Cases

- A reference to the techniques repository sits in a historical specification: earlier specifications are not edited, and the check exempts them.
- Other parts of the techniques repository (data quality, detection, evaluation, shared code) are not migrated; nothing migrated may depend on them. If a migrated file does depend on one, the dependency is surfaced and resolved, not silently dropped.
- The attack environment has large locally generated output and input data; only tracked content is migrated, and generated output stays out of version control.
- The attack environment targets a newer minimum language version than RADAR and has its own dependency set; it stays a separate project so it does not constrain RADAR.
- A saved session state or stored output created by the old layout must still be readable or be discarded safely (no crash), since stored state records which detector produced it.
- Image builds that previously copied files from the submodule path must not break, including when the build context is cached.
- Names exported by the detector (public interface) may be imported by RADAR code and tests under the old top-level name; all such imports are updated, and none keep working through a leftover alias unless intentionally kept.
- A developer with an existing clone still has the old submodule checked out; the migration notes say how to update cleanly.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The detector package MUST be part of the RADAR project as a subpackage, installed and shipped with RADAR, and RADAR MUST NOT depend on any file outside this repository to import it.
- **FR-002**: The detector's behaviour MUST NOT change: for the same inputs and settings, its verdicts, scores, explanations and saved state are the same as before the move.
- **FR-003**: All RADAR imports, tests, type checks and lint settings that referred to the detector under its old location or name MUST be updated; the 80% coverage floor and all existing assertions MUST stay as they are.
- **FR-004**: The detector's own tests, and the documentation that describes its design, MUST move with it, run in the normal RADAR test run, and pass.
- **FR-005**: The detector's supporting command-line tools (simulation, trace conversion, audit replay) MUST be kept working from their new location, or each omission MUST be listed in the migration notes with the reason.
- **FR-006**: The detector's own dependencies MUST be added to RADAR's dependencies at compatible versions, and the lock file MUST be refreshed so a fresh install is reproducible.
- **FR-007**: The attack environment MUST be moved into this repository as its own project (tracked content only), with its commands, configuration, container definition, tests and documentation working from the new location.
- **FR-008**: The full-stack scripts, root container definitions, Makefile targets, scenario definitions and onboarding definitions that referred to the attack environment under the submodule path MUST point at the new location, and the stack smoke tests MUST keep passing.
- **FR-009**: The service image build MUST no longer copy anything from the techniques repository path, and MUST stay below the existing container smoke-check limits.
- **FR-010**: The techniques repository submodule MUST be removed from the repository (registration, configuration entry and checkout), without editing the tracked files of the other submodules.
- **FR-011**: A repository-wide check MUST fail when any tracked file outside the historical specifications, the migration notes under `docs/migrations/` and the other submodules mentions the techniques repository, and MUST be run in CI alongside the existing name check.
- **FR-012**: The existing naming check MUST be updated so that it no longer treats the techniques repository name as an allowed exception.
- **FR-013**: Project instructions (`CLAUDE.md`), README files and other docs MUST be updated so paths, commands and the statement of what is kept from earlier naming are correct; earlier specifications MUST NOT be edited.
- **FR-014**: Stored detector state and outputs written before the migration MUST either load correctly or be discarded cleanly with the session restarting, and MUST NOT cause a failure; the key and namespace layout used in the store MUST NOT change.
- **FR-015**: The migration MUST leave a short record of the source repository revision that each migrated tree was taken from, and a note on how existing clones update (including removing the old submodule checkout).
- **FR-016**: No credentials, generated output or local environment files MAY be committed as part of the move; every `.env` stays git-ignored.

### Key Entities

- **Detector subpackage**: The rogue-agent detection logic, its configuration and its public interface, now part of the RADAR package; it has its own tests, docs and supporting tools.
- **Attack environment project**: The multi-agent debate generator and attack runner that produces benign and attacked traces for the full-stack environment; a separate project in this repository with its own dependencies and tests.
- **Techniques repository reference**: Any mention in a tracked file of that repository, its detector or attack-environment paths, its submodule entry, or its name in documentation, scripts, container and CI definitions.
- **Migration record**: The note of source revisions, file-set decisions (what moved, what was left behind) and the update path for existing clones.

## Assumptions

- Only the detector package (with its tests, docs and supporting tools) and the attack environment are migrated; the remaining parts of the techniques repository are out of scope and stay in their repository.
- Commit history of the moved files is not carried over; the source revision of each tree is recorded instead.
- The detector subpackage keeps its current name inside RADAR's package; the attack environment keeps its project name and sits at the top level of this repository next to the other projects.
- The attack environment stays a separate project with its own dependencies rather than being merged into RADAR, because its dependency set and minimum language version differ and it is not part of the service image.
- "Remaining references" means tracked files in this repository; the techniques repository's own contents and other submodules are not edited.
- Historical specifications under `specs/` keep their old mentions, as for earlier features.
- The OXP client dependency (`oxp-client`, private registry, its credentials and build secrets) is not changed by this feature; replacing it with a public package is a separate later change.
- Container, CI and local development setups stay as today (same base image, same registry access); no new external service is introduced.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A fresh clone with no submodule for the techniques repository installs, tests and builds RADAR successfully with zero files read from outside the repository.
- **SC-002**: For a fixed recorded session, 100% of detector verdicts and scores match those produced before the migration.
- **SC-003**: 100% of the detector's moved tests and of the existing RADAR tests pass, with the 80% coverage floor still met and no assertion loosened.
- **SC-004**: The attack environment's tests pass, and a full-stack run with an attack scenario completes and passes the existing stack smoke tests, with no manual edit by the user.
- **SC-005**: The repository-wide reference check finds 0 mentions of the techniques repository outside historical specifications and other submodules, and fails when one is reintroduced.
- **SC-006**: The list of the repository's submodules no longer contains the techniques repository, and a fresh clone no longer fetches it.
- **SC-007**: A maintainer following the migration notes can move an existing clone to the new layout in under 5 minutes without losing local work.
