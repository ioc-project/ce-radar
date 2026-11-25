# Feature Specification: Rename the Project to ioc-radar (RADAR)

**Feature Branch**: `feat/013-rename-to-ioc-radar`  
**Created**: 2026-11-25  
**Status**: Draft  
**Input**: User description: "rename the `ioc-ce-security-detections` project in the repo to `ioc-radar`. Also replace the text in documentation using the acronym RADAR, which stands for "Rogue Agents Detection, Attribution, and Response". Be sure to give the explanation of the acronym in documentation upon first use. Update references in deployment scripting and configuration in `deploy` and `scripts`. You do not need to change previous specs because the renaming is recording in this spec."

## Clarifications

### Session 2026-11-25

- Q: Which external interface names and settings prefixes does the rename touch? → A: Keep them (the `IOCCE_` settings prefix, the `ioc.ce.v1.CognitionEngine` service name, the CE type), except the cognition store namespace, which changes to the pattern `ioc.ce.radar.*`.
- Q: What happens to the `details.schema` value the gRPC service returns, and to the CI workflow name? → A: The schema value becomes `ioc-radar.v1`, with no backward compatibility needed for that interface. The workflow file becomes the generic `ci.yml`, not named after the project.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - One consistent project name everywhere (Priority: P1)

A maintainer or operator working in the repository finds the project under a single name, `ioc-radar`, in its folder, package, build, container image, compose service, CI workflow and tool metadata. No current file, command or configuration refers to the old name `ioc-ce-security-detections`, so nobody has to know that two names mean the same thing.

**Why this priority**: The rename is the core of the feature. Until the name is consistent, the project cannot be built, started or tested under its new name, and half-renamed references break builds.

**Independent Test**: After the change, search the repository, excluding `specs/` and version-control history, for the old name and its variants. No matches remain. Then build the project, run its automated tests, and build the container image under the new name. Every step succeeds.

**Acceptance Scenarios**:

1. **Given** the repository after the rename, **When** a maintainer lists the top-level folders, **Then** the project lives in `ioc-radar` and no `ioc-ce-security-detections` folder exists.
2. **Given** the renamed project, **When** the maintainer runs the project's automated tests and the container smoke check, **Then** they pass with the same results as before the rename.
3. **Given** the renamed project, **When** the container image is built and started, **Then** it is named after `ioc-radar`, and the health, metrics and callback endpoints respond as before.
4. **Given** the CI workflow, **When** a change touches the project, **Then** a generic workflow (`ci.yml`, not named after the project) runs the project's checks with path filters on the renamed folder, and no workflow with the old name remains.

---

### User Story 2 - Deployment and scripting use the new name (Priority: P1)

An operator starting the full stack with the helper scripts and deployment configuration gets the renamed service. This covers the `deploy` folder (compose overrides, event exporter rules), the `scripts` folder (stack start and smoke tests), the top-level compose file, the Makefile and the environment example. Every reference points to `ioc-radar`, so start-up, shutdown, log and status commands work with no manual edits.

**Why this priority**: The full-stack environment is how the project is run and demonstrated. A stale service or path name there makes the stack fail to start or leaves orphaned containers.

**Independent Test**: Start the full stack from a clean checkout with the existing start command, confirm the service comes up healthy, run the stack smoke tests, then stop the stack. Nothing refers to the old name, and the smoke tests pass.

**Acceptance Scenarios**:

1. **Given** the renamed repository, **When** an operator validates the compose configuration of the stack, **Then** validation succeeds and the service, paths and image names use `ioc-radar`.
2. **Given** the stack helper scripts and their smoke tests, **When** the smoke tests run, **Then** they pass, and any fixture or assertion that mentioned the old name now uses the new one.
3. **Given** an operator with an existing `.env` created from the old example, **When** they follow the documented upgrade note, **Then** the stack starts without losing required settings.

---

### User Story 3 - Documentation introduces RADAR (Priority: P2)

A reader of the documentation sees the project presented as RADAR. The first use in each document spells out the acronym: **RADAR** stands for "Rogue Agents Detection, Attribution, and Response". Later uses in the same document can use the short form. Descriptive text that used to say "security detections CE" or similar wording now says RADAR, while still making clear that the project is a Cognition Engine for the CFN integration.

**Why this priority**: The documentation shapes how people understand and talk about the project. It matters less than a working build, but the new name is only communicated once the text reflects it.

**Independent Test**: Read each current documentation file from the top. The first mention of RADAR in each file is followed by the full expansion, no file uses the acronym without it being explained first, and no current documentation names the old project.

**Acceptance Scenarios**:

1. **Given** the top-level README and the project README, **When** a reader reaches the first mention of RADAR in each, **Then** the expansion "Rogue Agents Detection, Attribution, and Response" appears there.
2. **Given** the project instructions file and other current documentation, **When** a reader looks for the old product wording, **Then** it has been replaced by RADAR or `ioc-radar`.
3. **Given** a document that mentions both the project and its detector technique submodule, **When** a reader reads it, **Then** the submodule is still named as it is, because it is a separate project.

---

### User Story 4 - The rename is recorded and history is left alone (Priority: P3)

A future reader who finds an old spec, plan or commit that mentions `ioc-ce-security-detections` can learn from this spec that the project was renamed to `ioc-radar` and why the earlier text was not updated. Specs of earlier features stay as written.

**Why this priority**: It keeps history accurate and the diff small, but it needs no work beyond this spec.

**Independent Test**: Compare the earlier feature spec folders before and after the change. They are byte-for-byte identical, and this spec states the old and new names.

**Acceptance Scenarios**:

1. **Given** the specs of features 001 to 012, **When** the rename is complete, **Then** none of them changed.
2. **Given** this spec, **When** a reader looks up the old name, **Then** the mapping from the old name to the new name is stated.

---

### Edge Cases

- Where a name appears in several spellings (hyphenated folder and image name, underscored package name, upper-case environment variable prefixes), each spelling is considered, and any that is intentionally kept is listed in the assumptions.
- Locked dependency data and generated files that embed the project name are regenerated where possible, so that they stay consistent with the project metadata. If the private package index is unreachable, only the lock's root package name is edited by hand, and the result is proven consistent with the lock check.
- Scripts that matched the old name by pattern, such as container names or log filters, keep matching the new service, and do not accidentally match unrelated services.
- Running containers, images and volumes created under the old name may remain on a developer's machine. The upgrade note tells operators how to remove them, so nothing is left running alongside the renamed service.
- A mention of RADAR inside quoted code, command output or a configuration key is not treated as the first use for acronym purposes. The expansion is given in the surrounding prose.
- Text in earlier specs, which is deliberately not updated, must not make the old-name check fail. That check excludes the earlier specs.
- Documentation of external systems, such as the platform, event exporter or traffic generator, that happens to use similar words is not rewritten.
- The CE registers under the new name, and because the platform identifies a CE by name and version, it gets a new `ce_id`. The old registration remains until an operator removes it, and items written after the upgrade carry the new `ce_id`.
- Items already stored under the old namespaces (`ioc.ce.security-detections` and its `input`, `state`, `output` and `history` kinds) are not read, migrated or deleted after the change. A session that was running during the upgrade finds no saved state under the new namespace and starts over from its whole trace, as it already does when saved state is discarded. Consumers of the old namespaces must switch to the new one.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The project's folder MUST be renamed from `ioc-ce-security-detections` to `ioc-radar`, with its history preserved.
- **FR-002**: The project's package, distribution metadata, container image and compose service MUST carry the new name, and the CI workflow's paths and filters MUST point to the renamed folder. The CI workflow file is the generic `ci.yml`, not named after the project.
- **FR-003**: Every current reference to the old name in the top-level compose file, Makefile, environment example, project instructions file and documentation MUST be updated to the new name.
- **FR-004**: Every reference to the old name in the `deploy` folder and the `scripts` folder, including the stack start script, its smoke tests, compose overrides and event exporter rules, MUST be updated to the new name.
- **FR-005**: Documentation MUST use the term RADAR for the project, and MUST state in each document, at its first use, that RADAR stands for "Rogue Agents Detection, Attribution, and Response".
- **FR-006**: Documentation MUST NOT use RADAR before its expansion in the same document.
- **FR-007**: Specs of features 001 to 012, and their plans, tasks and checklists, MUST NOT be modified.
- **FR-008**: This spec MUST state the old name, the new name and the meaning of RADAR, so the rename is recorded in one place.
- **FR-009**: The renamed project MUST behave as it did before: same endpoints, same settings, same detection results, and the same integration with the platform and the cognition store, except for the store namespace change in FR-014 and the new registered identity in FR-019.
- **FR-010**: Existing automated tests, the container smoke check, the stack smoke tests and the compose configuration checks MUST pass after the rename with no loosening of their assertions.
- **FR-011**: No credentials, setting values or private registry details MAY be added to any file by the rename, and no tracked file inside a submodule MAY be edited.
- **FR-012**: Operators who already have a working checkout and `.env` MUST have a short upgrade note covering the renamed folder, image and service, and the removal of leftovers from the old name.
- **FR-013**: A check MUST exist, or be run and recorded, that finds no occurrence of the old name in any tracked file outside `specs/`, version-control history and submodules.
- **FR-014**: The cognition store items MUST be written and read under the namespaces `ioc.ce.radar.input`, `ioc.ce.radar.state`, `ioc.ce.radar.output` and `ioc.ce.radar.history`, with the key unchanged (the session id). The old namespaces MUST NOT be written or read.
- **FR-015**: Everything that names the store namespace MUST use the new pattern: the stack helper that queries the store, its smoke tests, the automated tests, and the documentation.
- **FR-016**: The `IOCCE_` settings prefix, the `ioc.ce.v1.CognitionEngine` service name and the CE type sent at registration MUST stay unchanged.
- **FR-017**: The upgrade note (FR-012) MUST tell operators that results stored under the old namespaces are no longer read, and that readers of the store must move to the new namespaces.
- **FR-018**: The `details.schema` value returned by the gRPC service MUST be `ioc-radar.v1`. No compatibility with the old value is kept.
- **FR-019**: The CE MUST register under the name `ioc-radar`. Because the platform identifies a CE by name and version, this creates a new platform identity and `ce_id`, and the upgrade note (FR-012) MUST say so.

### Key Entities

- **Project name**: The identifier of the Cognition Engine project in all its spellings. It moves from `ioc-ce-security-detections` to `ioc-radar`.
- **Store namespace**: The label under which the project's per-session items are kept in the cognition store. It moves from `ioc.ce.security-detections.<kind>` to `ioc.ce.radar.<kind>`, where the kind is `input`, `state`, `output` or `history`.
- **RADAR**: The product name used in prose, standing for "Rogue Agents Detection, Attribution, and Response".
- **Reference**: Any place a name appears, such as a folder path, package name, image name, service name, workflow, script, configuration key or sentence of documentation. Each one is either updated or deliberately kept.
- **Earlier specs**: The record of features 001 to 012. They keep the old name as a historical record.

## Assumptions

- "Project" means the `ioc-ce-security-detections` folder and everything that identifies it: its package, image, service, CI workflow and documentation. The detector technique submodule `ioc-governance-security-detections-techniques` is a separate project and keeps its name.
- Interfaces that other systems depend on keep their names, because renaming them would break integrations outside this feature's request. These are the `IOCCE_` settings prefix, the `ioc.ce.v1.CognitionEngine` service name and the CE type sent at registration. The exceptions are the `details.schema` value, which the owner chose to change to `ioc-radar.v1` with no backward compatibility, and the cognition store namespace, which the owner chose to change to `ioc.ce.radar.*` (see Clarifications). A later feature can rename the others with a migration plan.
- The CI workflow is named for its job, not the project, so a later rename does not touch it. A branch-protection rule that requires the old check name is a repository setting and is changed by the owner.
- Items already in the store under the old namespaces are not migrated. This is a default I chose, not something the owner stated. A session in progress at upgrade time restarts from its events, so no detection is lost, only repeated. Say so if a migration is wanted.
- The repository name and its remote location are not changed by this feature. The repository name `ioc-governance-security-detections-ce`, and the root README heading that carries it, stay. Prose that describes the service itself (README text, `CLAUDE.md`, comments in scripts) uses RADAR. The detector techniques submodule keeps its name wherever it is mentioned.
- The new Python package name is the underscored form of the new project name (`ioc_radar`).
- Documentation covers the READMEs, the project instructions file, docs under `docs`, and any other current prose files (Markdown and example settings files). Script comments follow the same wording but the first-use rule is checked on the prose files.
- Where the expansion of RADAR is needed for a very short file, such as the environment example, one comment near the first use is enough.
- Operators run the stack with the existing commands, and no new tooling is needed.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A search of all tracked files outside earlier specs, history and submodules finds 0 occurrences of the old name in any spelling. (`specs/` is excluded because it records the old names as history.) The names kept on purpose (the `IOCCE_` prefix, the `ioc.ce.v1.CognitionEngine` service name and the CE type) do not contain it.
- **SC-002**: 100% of existing automated tests, the container smoke check, the stack smoke tests and the compose configuration checks pass after the rename, with the same number of tests as before.
- **SC-003**: An operator can start the full stack from the renamed repository, and the service is reported healthy within the same time as before the rename, with no manual edits to scripts or configuration.
- **SC-004**: 100% of current documentation files that mention RADAR give its full expansion at the first mention, and 0 files use the acronym before it is explained.
- **SC-005**: The folders of earlier specs (001 to 012) show 0 changed files after the rename.
- **SC-006**: An existing user can follow the upgrade note and have a running renamed stack in under 10 minutes, without losing their settings.
