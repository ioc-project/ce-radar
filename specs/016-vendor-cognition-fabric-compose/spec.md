# Feature Specification: Vendor the Cognition Fabric platform definition

**Feature Branch**: `feat/016-vendor-cognition-fabric-compose`
**Created**: 2026-11-27
**Status**: Draft
**Input**: User description: "Remove the `cognition-fabric` git submodule and vendor what the full-stack environment needs from it: the platform compose definition and the files it references, one merged settings template, and a drift check in the existing GitHub workflow."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Start the full stack without a submodule (Priority: P1)

A developer clones the repository (with or without `--recurse-submodules`) and starts the full-stack environment with the same commands as today. The platform definition is part of the repository, so no submodule has to be initialised, and no submodule is left to go stale.

**Why this priority**: This is the point of the change; everything else supports it.

**Independent Test**: Fresh clone, `make stack-setup`, fill in the single settings file, `make stack-up`: the same services start as before, and `git submodule status` lists nothing.

**Acceptance Scenarios**:

1. **Given** a fresh clone, **When** the developer runs the stack commands, **Then** the platform, the exporter and the CE start as before, with no submodule present.
2. **Given** the repository, **When** the developer lists submodules, **Then** none exist and no tracked gitlink or `.gitmodules` entry remains.
3. **Given** the vendored platform files, **When** the developer reads the lock file and the README, **Then** they name the source repository, the source commit and the mapping from upstream paths to vendored paths.

---

### User Story 2 - One settings file (Priority: P1)

The developer configures the whole stack in one git-ignored `.env`. The platform's settings template and the repo-local template are merged into one `.env.example`, keeping every key, comment and default from both, without credentials and without duplicate keys.

**Why this priority**: The two-file setup (`cognition-fabric/.env` plus `.env`) exists only because of the submodule.

**Independent Test**: `make stack-setup` creates `.env` from the merged template if absent, never overwrites an existing one, and lists the keys still to fill in; `make stack-up` fails fast naming any missing or placeholder value.

**Acceptance Scenarios**:

1. **Given** no `.env`, **When** `make stack-setup` runs, **Then** `.env` is created from the merged template and the required credential keys are listed.
2. **Given** an existing `.env`, **When** `make stack-setup` runs, **Then** it is left unchanged.
3. **Given** a developer with an existing `cognition-fabric/.env`, **When** they read the migration notes, **Then** they find how to back it up and carry its values into `.env`, and a stale `cognition-fabric/.env` is never read or deleted by the tooling.
4. **Given** the merged template, **When** it is checked, **Then** no key appears twice and no credential value is present.

---

### User Story 3 - Know when the vendored copy drifts (Priority: P2)

A maintainer is told automatically when the vendored platform definition no longer matches the upstream repository, so the copy stays a faithful, re-copied one.

**Why this priority**: Vendoring without a check lets the copy rot silently; the earlier rule "submodule files are never edited" is replaced by "the copy changes only by re-copying from upstream".

**Independent Test**: Run the drift check against an unchanged copy (passes) and against a copy with one planted edit (fails and names the file).

**Acceptance Scenarios**:

1. **Given** the vendored files equal the upstream files at the recorded commit, **When** the check runs, **Then** it passes.
2. **Given** a vendored file was edited by hand, **When** the check runs, **Then** it fails and names the file.
3. **Given** upstream `main` changed, **When** the scheduled run happens, **Then** the job reports the difference so a maintainer can re-copy and bump the recorded commit.
4. **Given** the upstream is unreachable, **When** the check runs, **Then** it reports that clearly rather than passing.

### Edge Cases

- Upstream files that reference further files (config, rules, scripts under `deploy/`): all referenced files are vendored; the drift check covers each.
- Upstream settings keys added, renamed or removed: the check compares key sets of the merged template against upstream and reports the difference.
- Same key in both templates with different defaults: this is an error: no key may appear twice, and the check on the template fails on any overlap.
- An existing checkout still has the old submodule directory: tooling ignores a stale `cognition-fabric/` directory and the README says how to remove it.
- Offline or rate-limited developer machines: local commands never need the network; only the drift check does.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The repository MUST contain the platform compose definition and every file it references as verbatim copies in `deploy/`, and the stack commands MUST use only those copies.
- **FR-002**: A lock file (`deploy/cognition-fabric.lock`) and the README MUST record the source repository, the source commit and the file mapping.
- **FR-003**: The `cognition-fabric` submodule MUST be removed (`.gitmodules` entry, gitlink, checkout), and no tracked file outside `specs/` and `docs/migrations/` may refer to it as a submodule or by its old path.
- **FR-004**: There MUST be one settings template, `.env.example`, holding all keys, comments and defaults of both former templates, with no credentials and no duplicate keys.
- **FR-005**: The stack MUST read its settings from a single git-ignored `.env`; setup MUST never overwrite an existing `.env` and MUST never write credentials.
- **FR-006**: Start MUST still fail fast, naming the missing credential, port or login; the check of required keys MUST point at `.env`.
- **FR-007**: Migration notes MUST tell a developer to back up an existing `cognition-fabric/.env` first and how to carry its values over.
- **FR-008**: A drift check MUST fail when a vendored file, or the key set of the settings template, differs from the upstream repository, and MUST have a self-test covering pass, fail and unreachable cases.
- **FR-009**: The drift check MUST run as a job in the existing drift-check GitHub workflow (`schema-drift.yml`, which already has the twice-weekly schedule and the path-filtered push and pull request triggers), and locally next to the schema drift check (not in `make ci`, which has no network).
- **FR-010**: Existing checks (license headers, old-name check, lint, shell lint, stack smoke tests) MUST keep passing, and the checks that police files this repository owns (license headers, old name, lint) MUST skip the verbatim vendored files, since those change only by re-copying; test assertions are re-pointed, never loosened.
- **FR-011**: Project documentation (README, CLAUDE.md constraints) MUST state that the vendored copy changes only by re-copying from upstream.

### Key Entities

- **Vendored platform copy**: the platform compose definition and its referenced files, with a record of source and commit.
- **Settings template**: the merged `.env.example`; the one place that lists every setting.
- **Drift check**: a comparison of the vendored copy and template keys with the upstream repository.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A fresh clone reaches a running full stack with the same commands as before and no submodule step.
- **SC-002**: Zero submodules remain; zero tracked files outside history folders refer to the removed one.
- **SC-003**: A developer configures the stack by editing one file.
- **SC-004**: A planted one-line edit to any vendored file is caught by the drift check in 100% of runs, and an unchanged copy never fails it.
- **SC-005**: A divergence of upstream `main` from the copy is reported within 4 days (the scheduled interval).
- **SC-006**: All existing checks and smoke tests pass with no assertion removed or weakened.

## Assumptions

- Source is `ioc-project/cognition-fabric` at `36ffa6d89c053cd07b3c87d1f6b729a114751d6f`; the drift check compares against `main`, as the schema drift check does, so a failure means "re-copy and bump".
- The upstream licence (Apache-2.0) permits copying; the copied files keep their headers, and the licence-header check is adjusted only if the copied files lack headers, by an explicit documented exception.
- Only `deploy/` content the compose file needs is vendored; the rest of the upstream repository (source, UI, docs) is not.
- Platform services keep their current names and ports, so RADAR's own compose and overrides change only in paths and the `env_file` list.
