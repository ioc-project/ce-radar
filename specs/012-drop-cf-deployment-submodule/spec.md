# Feature Specification: Drop the ioc-scale-cf-deployment submodule

**Feature Branch**: `feat/012-drop-cf-deployment-submodule`  
**Created**: 2026-11-24  
**Status**: Draft  
**Input**: User description: "the deployment configs used in the stack.sh scripting for docker compose have moved from the `ioc-scale-cf-deployment` submodule to the `cognition-fabric` submodule in the `deploy` subdir. Update the repo to remove any dependencies on the `ioc-scale-cf-deployment` submodule and remove the submodule."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Start the full stack from the new platform source (Priority: P1)

A developer clones the repo, initializes the submodules and runs the usual stack commands (`make stack-setup`, `make stack-up`). The platform (Cognition Fabric services, OXP, databases, collector) now comes from the `cognition-fabric` submodule's `deploy` directory. The environment starts and behaves as it did before: same services, same published ports, same CE registration with CFN, same event flow.

**Why this priority**: The old platform source is going away. Without this, the stack cannot start for anyone who no longer has the old submodule.

**Independent Test**: On a clean clone with only the remaining submodules initialized, run `make stack-up` and confirm every required service is healthy and the CE has registered with CFN.

**Acceptance Scenarios**:

1. **Given** a clean clone with the `cognition-fabric` submodule initialized and no `ioc-scale-cf-deployment` directory, **When** the developer runs `make stack-setup` then `make stack-up`, **Then** the full stack starts and all services this repo depends on are healthy.
2. **Given** the stack is running, **When** traffic is generated, **Then** events reach the CE callback and the CE is registered with CFN exactly as before.
3. **Given** the merged configuration, **When** it is rendered without starting anything, **Then** it contains every service the repo requires and no reference to the old submodule path.

---

### User Story 2 - Settings and credentials come from the new location (Priority: P1)

The developer is told, by setup and by start-up checks, which settings file holds the platform settings (model gateway keys and URL, UI secret, image tags and platforms) in the new submodule's layout. Setup creates the file from its template without overwriting existing content or writing credentials, and start-up fails fast naming the file and the missing or placeholder values.

**Why this priority**: The platform's settings file is in a different place than before; a stale instruction sends developers to a file that no longer exists.

**Independent Test**: With a missing or placeholder settings file, run setup and start; both name the new file and the keys to fill in, and neither mentions the old path.

**Acceptance Scenarios**:

1. **Given** no platform settings file, **When** the developer runs `make stack-setup`, **Then** it is created from the new submodule's template, existing files are never overwritten, and the developer is told which values to fill in.
2. **Given** blank or placeholder gateway values, **When** the developer runs `make stack-up`, **Then** start fails before launching anything and names the file and each value to fix.
3. **Given** the `cognition-fabric` submodule is not initialized, **When** the developer runs setup or start, **Then** it fails fast naming the missing submodule and the command to initialize it.

---

### User Story 3 - The old submodule is gone from the repo (Priority: P2)

A maintainer finds no trace of `ioc-scale-cf-deployment`: not as a submodule entry, a tracked directory, a path in scripts, compose files, tests, config templates, or current documentation. Historical feature specs keep their original wording, as a record.

**Why this priority**: Leaves the repo consistent and prevents a half-removed dependency, but only matters once the stack works.

**Independent Test**: Search tracked files outside `specs/` for the old name and find none; confirm the submodule is absent from the module list and the working tree.

**Acceptance Scenarios**:

1. **Given** the change is applied, **When** the submodule list is shown, **Then** `ioc-scale-cf-deployment` is not in it and its directory and git metadata are removed.
2. **Given** the change is applied, **When** tracked files outside `specs/` are searched for `ioc-scale-cf-deployment`, **Then** there are no matches.
3. **Given** the smoke tests for the stack scripts, **When** they run, **Then** they pass using the new layout.

---

### Edge Cases

- A developer who already has an `ioc-scale-cf-deployment/.env` with real credentials: the old file is not read or migrated automatically, and the README migration section tells the developer to place the values in the new settings file; setup output names only the new file.
- A stale local `ioc-scale-cf-deployment/` directory left over after pulling the change: it is ignored by the stack and does not break start or submodule checks.
- The new submodule's settings file is shared with other tooling in that repo: setup must not clobber existing settings.
- A submodule update in `cognition-fabric` renames or removes a service this repo requires: start fails fast naming the missing service (existing behavior is kept).
- Relative paths in the new platform compose file resolve against its own directory, so this repo's overrides and mounted files must still reach the right host files.
- The demo CE in the new compose file must stay off by default, as before.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The repo MUST take the platform compose definition from the `deploy` directory of the `cognition-fabric` submodule instead of from `ioc-scale-cf-deployment`.
- **FR-002**: The repo's own overrides (collector config mount, CE registration settings, demo CE off by default) MUST apply to the new platform definition and produce the same running stack as before.
- **FR-003**: The platform settings file (gateway keys and URL, UI secret, image tags and platforms) MUST be located, created from its template and checked at the location the new submodule defines, and every message, doc and example MUST name that location.
- **FR-004**: Setup MUST create any missing settings file from its template, never overwrite an existing one and never write credentials; the secrets directory MUST be created wherever the new platform expects it.
- **FR-005**: Start-up MUST fail fast, before launching anything, when the `cognition-fabric` submodule or the files needed from it are missing, naming the submodule and the command to initialize it.
- **FR-006**: Start-up MUST fail fast, naming file and key, when a required platform setting is blank or still a placeholder.
- **FR-007**: The set of required services, published ports and port-conflict checks MUST remain valid against the new platform definition; any difference MUST be reflected in those checks.
- **FR-008**: The `ioc-scale-cf-deployment` submodule MUST be removed: its `.gitmodules` entry, its tracked gitlink, its local configuration and its working directory.
- **FR-009**: No tracked file outside `specs/` (scripts, compose files, overrides, tests, templates, `CLAUDE.md`, README, docs) MAY reference `ioc-scale-cf-deployment`. Earlier feature specs are left unchanged as history.
- **FR-010**: The smoke tests for the stack scripts MUST be updated to the new layout and pass, including the missing-submodule, missing-file and placeholder-value cases.
- **FR-011**: The `cognition-fabric` submodule MUST be tracked read-only like the other submodules: no tracked file inside it is edited by this repo, and no committed credentials are introduced.
- **FR-012**: Documentation MUST describe the new platform source, the new settings location and the steps for a developer migrating from the old layout.

### Key Entities

- **Platform source**: The submodule whose compose definition provides the Cognition Fabric platform services (was `ioc-scale-cf-deployment`, now `cognition-fabric` `deploy`).
- **Platform settings file**: The untracked file holding gateway keys and URL, UI secret, tags and platforms for the platform services; created from a template shipped in the platform source.
- **Repo overrides**: This repo's compose override and variables that adapt the platform source (collector config, CE registration, demo CE off).
- **Stack checks**: The setup and start-up validations (submodule present, files present, settings filled, services present, ports free).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a clean clone without the old submodule, a developer reaches a healthy full stack with the same documented commands, and the number of manual steps is no greater than before.
- **SC-002**: 100% of the services the repo requires, and 100% of the ports it checks, are present in the rendered configuration with the new platform source.
- **SC-003**: A search of tracked files outside `specs/` for `ioc-scale-cf-deployment` returns zero matches.
- **SC-004**: The stack script smoke tests pass, and each failure case (missing submodule, missing file, missing or placeholder setting) names the new location in its message.
- **SC-005**: A developer with the old layout can migrate by following the documented steps in under 5 minutes.

## Assumptions

- The `cognition-fabric` submodule is already added (staged on this branch) and is the intended replacement; its pinned commit is the one to use.
- Its `deploy` directory carries the same platform services and names this repo relies on (CFN, management plane and UI, OXP API and workers, databases, queue, collector, demo CE). Differences found during planning are handled under FR-007.
- The new platform reads its settings from a single settings file at the submodule root (template `.env.example`), not from a file inside `deploy`. Planning confirms this and decides how it relates to this repo's own `.env`.
- The old per-submodule settings file is not migrated automatically; credentials are never copied by scripts.
- The event exporter still comes from `ioc-scaling-oxp` and traffic from `mad_attack_env`; neither is part of this change.
- Behavior of the CE service itself is unchanged; this feature touches the full-stack environment, its tests and its documentation.
