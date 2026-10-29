# Feature Specification: OXP Checker Uses the Official OXP Client

**Feature Branch**: `feat/004-oxp-client-checker`  
**Created**: 2026-10-28  
**Status**: Draft  
**Input**: User description: "for the server that runs in `ioc-ce-security-detections/src/ioc_ce_security_detections`, change the oxpChecker to use the oxp-client python library from the private registry at `https://artifactory.devhub-cloud.cisco.com/` with repo `outshift-pypi-local` and package name `oxp-client`."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Health checks go through the OXP client library (Priority: P1)

The CE service periodically checks that the OXP API is reachable. Today the checker builds and sends its own request. The OXP team publishes an official client library for talking to the OXP API. The operator wants the periodic check to use that library, so the CE follows the same connection behaviour as every other OXP consumer and does not carry its own copy of the protocol details.

**Why this priority**: This is the whole feature. The checker is the only place the service talks to the OXP API.

**Independent Test**: Start the service against a reachable OXP API and an unreachable one. The `/health` and `/metrics` outputs report up and down exactly as they did before the change, and the check is made through the client library.

**Acceptance Scenarios**:

1. **Given** the OXP API is reachable and healthy, **When** a check runs, **Then** it is recorded as a success with its duration, and `/health` and `/metrics` show the OXP API as up.
2. **Given** the OXP API returns an error, refuses the connection or does not answer within the configured timeout, **When** a check runs, **Then** it is recorded as a failure with a short reason that contains no URLs, payloads or credentials, and the service keeps running and keeps checking.
3. **Given** the service is running, **When** it is stopped, **Then** any in-flight check is cancelled and the client's resources are released.
4. **Given** the existing settings (OXP base URL, check interval, check timeout, TLS verification), **When** the service starts after the change, **Then** they keep their names, defaults and meaning with no new required setting.

---

### User Story 2 - The library installs from the private registry in every build (Priority: P1)

A developer or CI job installs the service's dependencies. The OXP client library is not on the public package index; it lives in the company's private registry. Installing and building the service, locally, in tests and in the container image, must fetch it from there.

**Why this priority**: Without a working install path the service cannot be built or tested, so story 1 cannot be delivered.

**Independent Test**: In a clean environment with registry access, install the service and run its test suite; build the container image and run its smoke check.

**Acceptance Scenarios**:

1. **Given** a clean checkout and registry access, **When** the developer installs the service's dependencies, **Then** the OXP client library is resolved from the private registry and the other dependencies from the usual public source.
2. **Given** the container image build, **When** it runs, **Then** the library is installed from the private registry and the resulting image contains no registry credentials.
3. **Given** registry credentials are missing or invalid, **When** an install or build is attempted, **Then** it fails with a message that names the registry and the credential to provide, not a generic "package not found".
4. **Given** the full-stack environment, **When** the developer starts it, **Then** the CE service builds and starts with the library included, and a missing registry login is reported before the build starts.

---

### User Story 3 - Tests still cover the checker without a live OXP (Priority: P2)

A contributor runs the unit and integration tests without network access to OXP. The checker's success, failure, timeout and shutdown behaviour must stay covered by tests that simulate the OXP API.

**Why this priority**: The change swaps the checker's internals; regression protection is what makes that safe, but it only matters once stories 1 and 2 work.

**Independent Test**: Run the full test suite offline (apart from the registry install) and confirm the checker scenarios pass.

**Acceptance Scenarios**:

1. **Given** a simulated OXP API that answers healthy, **When** the checker tests run, **Then** a success is recorded.
2. **Given** simulated error, timeout and connection-failure responses, **When** the checker tests run, **Then** each is recorded as a failure with the expected reason.
3. **Given** the existing state, metrics, health and outage tests, **When** the suite runs, **Then** they pass without changes to their expected outputs.

---

### Edge Cases

- The OXP client library cannot report a failure in the same way the old checker did (different error types or wording); the recorded reason MUST still be one of the existing short, non-sensitive forms.
- The library applies its own default timeouts or retries; the check MUST still finish within the configured total timeout and MUST NOT overlap with the next check.
- The library raises an unexpected error type; the checker MUST record a failure and continue, never crash the check loop.
- A new release of the library changes behaviour; the version the service uses MUST be pinned so builds are repeatable.
- The registry is temporarily unavailable during a build; the failure MUST be clear and MUST NOT leave a partially built image tagged as good.
- TLS verification is turned off in settings; the checker MUST honour that setting through the library.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The OXP checker MUST perform its periodic reachability check through the `oxp-client` library instead of its own hand-built request.
- **FR-002**: The service MUST obtain `oxp-client` from the private registry at `https://artifactory.devhub-cloud.cisco.com/`, repository `outshift-pypi`, package name `oxp-client`.
- **FR-003**: The version of `oxp-client` MUST be pinned so that two builds of the same commit use the same library.
- **FR-004**: The checker MUST keep recording, for every check, a success flag, duration and (on failure) a short reason, and MUST keep updating the health state and metrics as before.
- **FR-005**: Failure reasons MUST NOT contain URLs, request or response bodies, event `input`/`output`, or credentials.
- **FR-006**: Each check MUST be bounded by the configured total timeout, and checks MUST NOT overlap.
- **FR-007**: A failed or erroring check MUST NOT stop the check loop or the service.
- **FR-008**: Existing settings for the OXP base URL, check interval, check timeout and TLS verification MUST keep their names, defaults and meaning, and no new required setting may be added.
- **FR-009**: The `/health`, `/metrics` and `/callback` endpoints MUST keep their current response contracts, and no endpoint may trigger an OXP check.
- **FR-010**: On shutdown the checker MUST cancel any running check and release the client's resources.
- **FR-011**: No registry credential MAY be committed to the repository, written to a configuration file in the repository, or remain in the built container image.
- **FR-012**: Installing, testing and building the service (local, CI, container, full-stack environment) MUST work with the library resolved from the private registry, and MUST fail with a message naming the registry and the missing credential when access is not configured.
- **FR-013**: Documentation for the service MUST state where the library comes from and how a developer configures registry access.
- **FR-014**: Automated tests MUST cover success, HTTP error, connection failure, timeout, unexpected error and shutdown of the checker using a simulated OXP API.

### Key Entities

- **Check result**: One outcome of a reachability check: when it ran, success or failure, how long it took, and a short non-sensitive reason on failure. Unchanged by this feature.
- **OXP client library**: The company-published library for talking to the OXP API. It is the checker's only route to the OXP API after this change.
- **Private package registry**: The company registry that hosts the library; access requires credentials that stay outside the repository and the image.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After the change, 100% of OXP reachability checks are made through the OXP client library; no other code path in the service calls the OXP API.
- **SC-002**: The existing health, metrics and outage tests pass unchanged, and the checker tests cover all six scenarios in FR-014.
- **SC-003**: `/health`, `/metrics` and `/callback` still respond in under 1 second, and the service still sustains 100 events per second.
- **SC-004**: A developer with registry access can go from a clean checkout to a passing test run, and to a running container, using only the documented steps.
- **SC-005**: Scanning the repository and the built image finds zero registry credentials.
- **SC-006**: A developer without registry access sees an error that names the registry and the missing credential within one install or build attempt.

## Assumptions

- The `oxp-client` library offers a way to check that the OXP API is reachable and healthy, and supports an async caller, a total timeout and a TLS-verification option. If it does not, planning will record the gap and choose the closest supported behaviour.
- The library exposes enough information to produce the existing failure reasons (HTTP status, timeout, connection error, unexpected error).
- Developers and CI already have, or can obtain, credentials for the private registry; how they are supplied (environment variable or local user configuration) is decided in planning.
- The pinned version is the latest stable release available in the registry at planning time.
- Out of scope: new checks, new endpoints, new metrics, and changes to the callback path or the event exporter.
