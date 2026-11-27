# Feature Specification: Switch RADAR to the public ioc-scope-api package and the scope submodule, and rename OXP to SCOPE

**Feature Branch**: `feat/015-ioc-scope-api-client`
**Created**: 2026-11-27
**Status**: Draft
**Input**: User description: "replace the `oxp-client` in the `ioc-radar` project with the pypi package `https://pypi.org/project/ioc-scope-api/` latest version `1.2.0`. Remove also the support for using artifactory to get the package since the other package is public. Also, check for any dependencies on the submodule 'ioc-scaling-oxp'"

**Addendum**: "Also, to replace the `ioc-scaling-oxp` submodule with this repo: `https://github.com/ioc-project/scope`. The event-exporter is located in `integrations/cognition-fabric/event-exporter`"

## Clarifications

### Session 2026-11-27

- Q: Treating "OXP" as renamed to "SCOPE" (the OXP API is now the SCOPE API), how far does the rename go in this feature? → A: Full rename now, no compatibility: RADAR's configuration variables, metrics, health output, code names, tests, scripts, compose files and docs all say SCOPE; old names are not accepted or exported.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - RADAR talks to the SCOPE API through the public package (Priority: P1)

A maintainer replaces the private `oxp-client` library with the public `ioc-scope-api` package, pinned to version 1.2.0. Everything RADAR does with the SCOPE API today (collecting session events, reading and writing cognition store items, reporting OXP reachability) keeps working with the same observable behavior.

**Why this priority**: This is the core of the request. Without it, nothing else in the feature has a purpose.

**Independent Test**: Run the existing unit, integration and golden-equivalence tests against the new package with the SCOPE API mocked. They pass with their assertions unchanged (only client construction, imports and the renamed names are re-pointed). The coverage floor still holds.

**Acceptance Scenarios**:

1. **Given** RADAR's declared dependencies, **When** the environment is resolved and installed, **Then** `ioc-scope-api` 1.2.0 is installed from the public package index and `oxp-client` is not installed.
2. **Given** a running session with new events at the SCOPE API, **When** the check loop runs, **Then** RADAR requests the same events (same start event, limit and paging) and updates its session store and health state exactly as before.
3. **Given** a session due for detection, **When** the detector finishes, **Then** the cognition store items (`input`, `state`, `output`, `history`, keyed by session id) are written with the same content and the same replace-on-repeat behavior as before.
4. **Given** the SCOPE API answers with an error status, a timeout or an unreachable host, **When** RADAR makes a request, **Then** the failure reasons logged and counted are still only status codes or class names, and a 4xx about one session still does not mark OXP unreachable.
5. **Given** the golden replay of a recorded session, **When** it runs on the new package, **Then** the output is byte-for-byte the same as the recorded one.

---

### User Story 2 - Building and running needs no private registry access (Priority: P1)

A developer or CI job builds the RADAR image, runs the tests, or starts the full stack with no Artifactory account, token, `~/.netrc` entry or registry login. All support for the private registry is removed.

**Why this priority**: The package is public, so keeping the credential handling is dead weight and a barrier for new contributors. It is part of the request.

**Independent Test**: On a machine with no `ARTIFACTORY_*` or `UV_INDEX_OUTSHIFT_PYPI_*` variables and no `~/.netrc`, run the image build, `make ci` and `make stack-up`. All succeed. A search of the tracked files finds no remaining reference to the private registry.

**Acceptance Scenarios**:

1. **Given** no registry credentials anywhere, **When** the image is built, **Then** the build succeeds and uses no build secrets.
2. **Given** the CI workflow, **When** it runs, **Then** it needs no registry secrets and no step names the private registry.
3. **Given** `make stack-up` on a machine with no registry login, **When** the preflight checks run, **Then** they do not ask for or mention registry credentials, and still fail fast on the other missing items (submodule, port, model credential).
4. **Given** a developer who still has the old `ARTIFACTORY_*` variables set, **When** they build or start the stack, **Then** the variables are ignored without error.
5. **Given** the tracked files, **When** a reviewer searches for the registry name, the repository name `outshift-pypi`, `ARTIFACTORY_`, or `UV_INDEX_OUTSHIFT_PYPI`, **Then** nothing matches outside historical records (`specs/`, `docs/migrations/`).

---

### User Story 3 - The `ioc-scaling-oxp` submodule is replaced by the `scope` repository (Priority: P1)

The maintainer replaces the `ioc-scaling-oxp` submodule with `https://github.com/ioc-project/scope`. Everything RADAR and the stack took from the old submodule (the event schema and the event exporter build) is taken from the new one, where the event exporter lives in `integrations/cognition-fabric/event-exporter`. No reference to the old submodule remains. The maintainer also gets a checked inventory of every dependency that was found and moved.

**Why this priority**: The request names this replacement, and the old submodule is the other private-era dependency of the build. The same upstream owns the new client package and the exporter.

**Independent Test**: Clone the repository with submodules and run `make ci`, the container smoke test and `make stack-up`. All work with only the `scope` submodule present. A search for `ioc-scaling-oxp` outside historical records finds nothing.

**Acceptance Scenarios**:

1. **Given** a fresh clone with submodules, **When** the submodule list is read, **Then** `scope` (from the `ioc-project/scope` repository) is present and `ioc-scaling-oxp` is not, in the git metadata and in the working tree.
2. **Given** the default configuration, **When** RADAR starts, **Then** it validates callbacks against the event schema found in the `scope` submodule under the exporter's `internal/otlp` folder, and the image build, tests and smoke test read the same file.
3. **Given** `make stack-up`, **When** the stack builds the event exporter, **Then** it builds from `scope/integrations/cognition-fabric/event-exporter` and the exporter delivers events to RADAR's callback as before.
4. **Given** the submodule is not checked out, **When** a build, test or start needs it, **Then** it fails fast with a message naming the `scope` submodule and the command to fetch it.
5. **Given** the repository after this feature, **When** a reviewer searches for `ioc-scaling-oxp`, **Then** nothing matches outside `specs/` and `docs/migrations/`, and every place that was moved appears in the inventory with its old and new path.

---

### Edge Cases

- The new package declares many more runtime dependencies than `oxp-client` did (graph, columnar and SQL database drivers, numeric libraries, a linter pinned as a runtime requirement). Resolution must still succeed with RADAR's existing pins, and the image size and start-up time must be measured and reported.
- The new package requires Python 3.13 or newer. RADAR is on 3.13, so this holds, but the base image must stay on 3.13 or later.
- The new package's extras (for example `cognition-fabric`) are not needed and must not be pulled in.
- The package's models or error classes may differ from `oxp-client` (field names, "unset" markers, error types). Differences must be absorbed inside RADAR's checker and store modules so the rest of the service, the metrics and the logs do not change.
- The package may read its own configuration from the environment or from `.env` files. It must not pick up values that change RADAR's behavior, and it must not log event `input` or `output`.
- `pip-audit` in CI currently reports the old package as skipped because it is private. With a public package it will be audited; new findings must be handled, not silenced.
- Lock files in the repository (`ioc-radar/uv.lock`, and the root one if any) must be regenerated; a stale lock that still names the private index must fail the checks.
- Old registry variables (`ARTIFACTORY_*`) left on developers' machines are harmless (ignored). Old `IOCCE_OXP_*` variables are not ignored silently: with the new variable unset, startup fails fast naming the new one (FR-019).
- Dashboards, alerts and health readers that use the old `oxp_*` metrics or the `oxp` health field stop matching after this change; the migration note says so (FR-021). The platform's own host name `oxp-api` is not RADAR's to rename.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: RADAR MUST declare `ioc-scope-api` at exactly version 1.2.0, from the public package index, as the source of its SCOPE API request and response types, and MUST NOT declare or import `oxp-client`. (Planning found that the package's own client is database-backed, not HTTP; RADAR keeps making its HTTP calls itself through one module. See research R1 and R2.)
- **FR-002**: RADAR MUST keep every behavior that touches the SCOPE API unchanged: the events requested for each running session (start event id, limit, paging while more are available), the total request deadline, no redirects followed, the cognition store item writes and reads (namespaces, keys, replace-on-repeat), and health-state updates on every request.
- **FR-003**: Failure handling MUST stay as it is: failure reasons are status codes or class names only; no response body, URL, credential or event content appears in logs, metrics or health output; a 4xx about one session does not mark OXP unreachable.
- **FR-004**: Apart from the rename in FR-018, the service's external contract MUST NOT change: endpoints, metric labels, the meaning and defaults of every configuration variable, cognition store item formats, the gRPC service, and the detector's pinned prompts, schemas and state version string.
- **FR-005**: All tests that used `oxp-client` MUST be re-pointed to the new package and MUST keep their assertions (renamed or re-pointed, never loosened). The golden-equivalence test MUST pass unchanged. The coverage floor MUST still hold.
- **FR-006**: All support for installing packages from the private registry MUST be removed: the extra package index and its source mapping in the project file, the build secrets and arguments in the image definition and the compose files, the registry credential checks and credential mapping in the stack and smoke-test scripts, the CI secrets and variables, the example `.env` entries, and the documentation.
- **FR-007**: The image build, `make ci`, the container smoke test and `make stack-up` MUST succeed on a machine with no registry credentials, no `~/.netrc` entry and no registry login, and MUST NOT print or require registry-related messages.
- **FR-008**: The stack script's tests MUST be updated so the credential preflight cases are removed and a case proving that the start needs no registry credentials is added. The remaining fail-fast checks (submodule, credential for the model, port, registry login for other images) MUST stay covered.
- **FR-009**: Lock files MUST be regenerated against the public index only and MUST NOT name the private registry or the old package; the naming check (FR-020) enforces this.
- **FR-010**: The `ioc-scaling-oxp` submodule MUST be replaced by a `scope` submodule pointing at `https://github.com/ioc-project/scope`, pinned to a recorded commit, and the old submodule's entry, path and checkout MUST be removed. The submodule's own tracked files are never edited.
- **FR-011**: Every place that depends on the old submodule MUST be re-pointed to the new one, with the exporter path `scope/integrations/cognition-fabric/event-exporter` and the schema path `scope/integrations/cognition-fabric/event-exporter/internal/otlp/realtime-client-event.schema.json` (checked to exist in the upstream repository). At least: the schema default in config, `.env.example` and README; the Dockerfile copy and its dockerignore; the test fixtures and the container smoke test; the event exporter build in the root compose file; the stack script's submodule checks and error text; the stack tests' fixtures; the exporter rules file comment and its documentation link; the naming-check exclusion (the old submodule name is covered by FR-020); and the README and `CLAUDE.md` statements.
- **FR-012**: The feature MUST include a written inventory of those references (file, old path, new path, decision) and MUST record the pinned `scope` commit and why it was chosen, in a migration note under `docs/migrations/`.
- **FR-013**: The event schema content, the exporter's callback payload and the exporter rules file MUST keep working with RADAR. If the schema or the exporter configuration differs between the old and new submodule, the differences MUST be listed, and RADAR's behavior on the events it accepts or rejects MUST stay unchanged or the change MUST be stated and tested.
- **FR-014**: The fail-fast checks for a missing submodule MUST name `scope` and the fetch command, and the stack script's tests MUST cover them.
- **FR-015**: Project documentation (`CLAUDE.md` constraints, README files, `.env.example` files, comments in scripts and compose files) MUST describe the new package, the registry-free build and the `scope` submodule, and MUST NOT mention the old package, the private registry or the old submodule except in historical records.
- **FR-016**: The measured effect of the new package MUST be recorded: installed size of the image, image build time, service start-up time, and resident memory at idle, compared with the values before the change. The existing responsiveness targets (`/health`, `/metrics`, `/callback` under 1 s; 100 events/s sustained) MUST still be met. No size or time ceiling applies: the numbers are recorded so reviewers can judge the cost, and a later feature can set limits. Only the responsiveness targets are pass or fail.
- **FR-017**: The dependency audit in CI MUST cover the new package and its transitive dependencies, and the comment about the private package being skipped MUST be removed.

- **FR-018**: Every name RADAR owns that says "OXP" MUST say "SCOPE" instead, with no alias and no compatibility period: the configuration variables (`IOCCE_OXP_API_BASE_URL` → `IOCCE_SCOPE_API_BASE_URL`, `IOCCE_OXP_VERIFY_TLS` → `IOCCE_SCOPE_VERIFY_TLS`, and any other `IOCCE_OXP_*`), the metrics (`oxp_up`, `oxp_last_success_timestamp_seconds`, `oxp_checks`, `oxp_check_duration_seconds` → `scope_*`), the health response field `oxp` and its status type, the checker and error class names, the test double `FakeOxp` and its module, log messages, the stack script's `OXP_URL` setting, the compose and `.env.example` entries, and all documentation. Values, defaults, labels and semantics are unchanged.
- **FR-019**: The old configuration variable names MUST NOT be read. If a deployment still sets `IOCCE_OXP_API_BASE_URL` but not `IOCCE_SCOPE_API_BASE_URL`, startup MUST fail fast with the existing "required setting missing" error naming the new variable (and MAY mention the old name as the one that was found), so a silent fall-back to a default never happens.
- **FR-020**: The naming check MUST fail on the text "oxp" in any case (`oxp`, `OXP`, `Oxp`) in tracked files outside `specs/` (this spec and earlier ones describe the old names), `docs/migrations/` and the submodules. Names owned by other projects (for example the platform's `oxp-api` service host name in `cognition-fabric` settings, if it still uses it) pass through an explicit allowlist with a comment per entry, and are not changed by this feature. The same check MUST also fail on the old package, private-registry and submodule names (`oxp-client`, `oxp_client`, `outshift-pypi`, `ARTIFACTORY_`, `UV_INDEX_OUTSHIFT_PYPI`, `ioc-scaling-oxp`) in the same scope (FR-009, FR-011).
- **FR-021**: The migration note MUST list every renamed name (old, new, kind) and tell operators what to change: environment and compose settings, dashboards and alerts that use the `oxp_*` metrics, and any reader of the health field `oxp`.

### Key Entities

- **SCOPE API client dependency**: The package RADAR uses to read events and read or write cognition store items. Attributes: name, exact pinned version, source index, minimum Python version.
- **Registry access configuration**: Credentials, index definitions and build secrets for the private registry. All are removed by this feature.
- **Scope submodule**: The `ioc-project/scope` repository, pinned at a commit. Supplies the event schema and the event exporter source.
- **Submodule reference inventory**: One entry per place that depended on `ioc-scaling-oxp`, with the file, the old path, the new path and the reason.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of the existing tests that exercise the SCOPE API pass on the new package, with no assertion loosened, and the golden replay output is identical to the recorded one.
- **SC-002**: A new contributor with no private credentials can clone the repository (with its submodules), run `make ci` and `make stack-up`, and reach a healthy `ioc-radar` without any registry step. Zero registry credentials are needed in any build, test or CI path.
- **SC-003**: A search of tracked files finds zero references to the private registry, its repository name, its credential variable names, or the old package name (same scope as SC-009).
- **SC-004**: The service's external behavior is unchanged apart from the rename: the same endpoints, metric labels, configuration meanings and defaults, and store item formats, shown by the contract and golden tests (the contract tests change only the renamed names, not their expected values).
- **SC-005**: `/health`, `/metrics` and `/callback` still answer in under 1 second, and 100 events per second are still sustained.
- **SC-006**: A search of tracked files finds zero references to `ioc-scaling-oxp` (same scope as SC-009), and 100% of the moved references appear in the migration note's inventory.
- **SC-007**: The event exporter built from the `scope` submodule delivers events to RADAR's callback in the full stack, and RADAR accepts them (the stack smoke test passes).
- **SC-008**: Image size, build time, start-up time and idle memory before and after the change are recorded in the migration note (record-only; no pass or fail limit).
- **SC-009**: A search for "oxp" in any case across tracked files (outside `specs/`, `docs/migrations/`, the submodules and the commented allowlist) finds zero occurrences, and the migration note lists 100% of the renamed names.

## Assumptions

- `ioc-scope-api` 1.2.0 (public on PyPI, Python >=3.13) is the SCOPE backend. Its models cover what RADAR exchanges (realtime event pages, cognition store items and metadata) and its service serves the matching HTTP routes, but its bundled client is an in-process, database-backed one, not an HTTP client. RADAR therefore takes the types from the package and keeps calling the API over HTTP. Whether the deployed platform serves the same routes is verified with the full-stack run.
- "Replace" means the new package takes over fully; no compatibility layer keeps `oxp-client` as an alternative.
- Removing Artifactory support covers every tracked file in the repository, not only `ioc-radar/`, because the root `.env.example`, the stack scripts, the CI workflow and the compose files carry the same support.
- The `scope` repository is readable by every developer and CI job that can already read the other submodules, and it contains the exporter at `integrations/cognition-fabric/event-exporter` with its schema at `internal/otlp/realtime-client-event.schema.json` (listing of the upstream repository confirmed both). If CI needs a token to clone it, that is handled by the existing submodule checkout step.
- The new submodule path is `scope/` at the repository root. Its exporter is built the same way as before (the build context moves to the new folder); whether its Dockerfile and configuration keep the old interface is verified in planning.
- The old submodule's other content (for example the platform API and workers) was never used by RADAR; the platform comes from `cognition-fabric`.
- "OXP" and "SCOPE" name the same system: the observability platform's API. The spec's earlier wording "OXP API" means the SCOPE API (the one `ioc-scope-api` implements).
- Credentials for other registries (for example the container registry login used by the stack for other images) are out of scope and stay as they are.
- Earlier specs and the migration records are historical and are not edited.
- The pinned version is exact (`==1.2.0`); upgrades are separate changes.
