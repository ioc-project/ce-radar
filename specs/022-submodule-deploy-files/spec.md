# Feature Specification: Platform and enforcement-proxy files from git submodules

**Feature Branch**: `feat/022-submodule-deploy-files`
**Created**: 2026-12-12
**Status**: Draft
**Input**: User description: "Convert the vendored cognition-fabric files in deploy/ to a git submodule at deploy/cognition-fabric, and convert the vendored enforcement-proxy files to a git submodule at deploy/enforcement-proxy, so make stack-up uses the files from the submodules instead of byte-for-byte copies. Same pinned commits as today (cognition-fabric 7835cab, enforcement-proxy 39d6e87). The single root .env stays: the platform's ../.env resolves to it through a symlink made by make stack-setup. The .env and .env.proxy settings templates are generated at setup by appending the submodules' own templates (.env.example, integration.env.sample) to this repo's keys. The copy drift check, lock files and ci-compose are removed; CI checkouts fetch submodules and Dependabot bumps them. Behaviour with the proxy off must not change (golden rendering, paths aside)."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Run the stack from the submodules (Priority: P1)

A developer clones the repository, fetches the submodules, runs `make stack-setup` and `make stack-up`. The platform and the (optional) enforcement proxy start from the files of the two upstream repositories as pinned by this repository, with nothing copied into it. The stack behaves as before: same services, ports, volumes and settings.

**Why this priority**: This is the change. Everything else supports it.

**Independent Test**: On a fresh clone with submodules, run `make stack-setup` and `make stack-up`; the stack is ready as before. Render the configuration and compare it with the one from before the change: only the paths of the platform's files differ.

**Acceptance Scenarios**:

1. **Given** a clone with both submodules fetched, **When** the developer runs `make stack-setup` and `make stack-up`, **Then** the platform starts from the submodule's files and the command reports ready as before.
2. **Given** the same clone with the proxy off, **When** the stack configuration is rendered, **Then** it equals the rendering from before this change, except for the paths of the platform's files.
3. **Given** the proxy on with a workload listed, **When** `make stack-up` runs, **Then** the proxy's launcher is run from its submodule and behaves as before.

---

### User Story 2 - Keep one `.env` and generated settings (Priority: P1)

A developer still edits one `.env` for the platform and the CE (and `.env.proxy` for the proxy). `make stack-setup` creates them from this repository's own keys plus the templates that the submodules carry, so there is no copy of an upstream template to keep in step. The platform finds its settings through the one `.env`.

**Why this priority**: Without it the platform would read a different `.env` than the developer edits.

**Independent Test**: Run `make stack-setup` on a clean clone; `.env` holds this repository's keys and the platform's template, `.env.proxy` holds the switch, the proxy's template and this stack's values, and the platform reads the one `.env`. An existing `.env` or `.env.proxy` is never overwritten.

**Acceptance Scenarios**:

1. **Given** no `.env`, **When** `make stack-setup` runs, **Then** `.env` is created from this repository's keys followed by the platform's own template, and the required values are listed as before.
2. **Given** an existing `.env`, **When** `make stack-setup` runs, **Then** it is kept unchanged.
3. **Given** `make stack-setup` has run, **When** the platform reads its settings, **Then** it reads the same `.env`, and the submodule's working tree shows no untracked or modified files.
4. **Given** the stack values for the proxy (enforcement address, plaintext, image policy), **When** `.env.proxy` is generated, **Then** these values come after the proxy's own template, so they win.

---

### User Story 3 - Fail fast when a submodule is missing (Priority: P2)

A developer who cloned without submodules, or whose submodule is not at the pinned commit's files, runs `make stack-up` and is told what to do before anything starts.

**Why this priority**: A plain `git clone` does not fetch submodules; the failure must be clear, not a compose error.

**Independent Test**: Remove the submodule contents and run `make stack-up`; it fails before starting anything and names the command that fixes it.

**Acceptance Scenarios**:

1. **Given** the platform submodule is not fetched, **When** the developer runs `make stack-up` (or `make stack-setup`), **Then** it fails before starting anything, names the missing item and the fix (`git submodule update --init`).
2. **Given** the proxy is on and its submodule is not fetched, **When** the developer runs `make stack-up`, **Then** the same happens for the proxy.
3. **Given** the proxy is off and its submodule is not fetched, **When** the developer runs `make stack-up`, **Then** the stack starts; nothing needs the proxy's files.

---

### User Story 4 - Update upstream by moving a pointer (Priority: P2)

A maintainer updates a platform or proxy version by moving the submodule to a newer upstream commit, in a pull request that Dependabot can open. CI checks the repository out with its submodules, so the stack checks run against the pinned files.

**Why this priority**: It replaces the copy-and-drift workflow; it is the reason for the change.

**Independent Test**: Move a submodule pointer in a branch; CI runs the stack checks against that commit. No lock file or drift job exists.

**Acceptance Scenarios**:

1. **Given** a pull request that moves a submodule pointer, **When** CI runs, **Then** the stack tests run against the new commit.
2. **Given** a new commit upstream, **When** Dependabot checks the repository, **Then** it can propose the new pointer.
3. **Given** the repository after this change, **When** it is searched, **Then** no lock file, copy drift check or `ci-compose` target remains.

---

### Edge Cases

- A checkout from before this change has the old copies in `deploy/`: updating replaces them with the submodule directories; the migration note says how.
- The platform's `.env` link already exists, points elsewhere or is a regular file: `make stack-setup` does not overwrite a regular file and says so.
- `.env.example` lines that the old platform block carried: an existing `.env` is kept, so a developer who wants new upstream keys is told how to see them (the submodule's own template).
- Files of this repository that sit next to the old copies (`docker-compose.cf-overrides.yml`, `event-exporter-rules.yaml`, `mad_attack_env/`, the default identity file) stay where they are.
- A submodule whose working tree has local edits: the stack does not touch it and the start does not fail for that reason alone.
- An existing `.env` is kept, so it may lack keys that a newer platform commit adds; setup says where the submodule's own template is.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The platform's files MUST come from a git submodule of `ioc-project/cognition-fabric` at `deploy/cognition-fabric`, pinned to commit `7835cab42700434b0c9ffb747ee7e3c33ccc17e1`, and the copies and `deploy/cognition-fabric.lock` MUST be removed.
- **FR-002**: The enforcement proxy's files MUST come from a git submodule of `ioc-project/enforcement-proxy` at `deploy/enforcement-proxy`, pinned to commit `39d6e87fa8a9a988896a00ed19b3ae8ed460d84f`, and the copies and `deploy/enforcement-proxy.lock` MUST be removed.
- **FR-003**: With the proxy off, the rendered stack MUST be the same as before this change except for the paths of the platform's files; services, ports, volumes and settings are unchanged.
- **FR-004**: The platform MUST read the repository's single `.env`; `make stack-setup` MUST arrange this without editing any submodule file, and the submodule's working tree MUST stay free of untracked and modified files after setup.
- **FR-005**: `make stack-setup` MUST create `.env` from this repository's keys followed by the platform's own template, and `.env.proxy` from the switch and the stack's values combined with the proxy's own template, with the stack's values taking precedence. It MUST NOT overwrite an existing file.
- **FR-006**: The committed `.env.example` and `.env.proxy.example` MUST hold only this repository's keys and values; no copy of an upstream template remains.
- **FR-007**: `make stack-up` MUST fail before starting anything, naming the missing item and `git submodule update --init`, when the platform's submodule is not fetched, or when the proxy is on and its submodule is not fetched. With the proxy off, a missing proxy submodule MUST NOT stop the start.
- **FR-008**: The proxy MUST behave as before this change: the same launcher, settings, identity handling, retire and clean steps, and no image is built by this repository.
- **FR-009**: The copy drift check and its self-test, the `ci-compose` target, the compose-drift workflow job and the lock-file handling in the lint, license-header and Makefile logic MUST be removed.
- **FR-010**: CI jobs that need the platform's or the proxy's files MUST check the repository out with its submodules, and Dependabot MUST be configured to propose submodule updates.
- **FR-011**: Tests MUST cover: both submodules present at their pinned commits, the generated `.env` and `.env.proxy`, the link to the single `.env`, the clean submodule working tree, the fail-fast messages, and the golden rendering with the proxy off (updated for the new platform paths).
- **FR-012**: Documentation MUST describe the submodules, the setup, the update workflow and the migration of an existing checkout; the project instructions that said "no submodules" and described the lock files MUST be updated.

### Key Entities

- **Platform submodule**: the `ioc-project/cognition-fabric` repository at a pinned commit; supplies the platform compose file, its scripts and configs, and its settings template.
- **Proxy submodule**: the `ioc-project/enforcement-proxy` repository at a pinned commit; supplies the launcher, runtime recipe, samples and settings template.
- **Settings files**: `.env` (CE and platform) and `.env.proxy` (proxy), git-ignored, generated at setup.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a fresh clone with submodules, `make stack-setup` followed by `make stack-up` reaches ready with the same services as before this change (the same count and names).
- **SC-002**: The proxy-off rendering differs from the earlier one only in the platform's file paths (a diff limited to those lines).
- **SC-003**: After setup, the working tree of each submodule has zero untracked or modified files.
- **SC-004**: With a missing submodule, `make stack-up` stops before any container or docker command runs, with a message that names the fix.
- **SC-005**: The repository holds no copy of any upstream deployment file, no lock file for them and no check that compares copies; a submodule update is a one-line pointer change in a pull request.
- **SC-006**: All stack tests pass and CI is green with submodules checked out.

## Assumptions

- Both upstream repositories are public, so a plain submodule fetch needs no credentials.
- Feature 016's rule "no submodules" is replaced for these two paths; no other submodule is added.
- The pins are the commits recorded in the two lock files at the time of this change, so behaviour does not change at the switch; moving to newer commits is a separate step.
- The platform's own `.gitignore` ignores a root `.env` and `.secrets`, which keeps the submodule clean once the link and the secrets directory exist.
- Existing `.env` and `.env.proxy` files stay valid.
- The proxy half builds on feature 021 (PR #82: the vendored proxy files and the proxy support in `stack.sh`). This branch is stacked on `feat/021-enforcement-proxy-stack`; if PR #82 merges first, retarget this one to `main`.
- Running the stack live (`make stack-up`) is verified by the developer, as for feature 021.
