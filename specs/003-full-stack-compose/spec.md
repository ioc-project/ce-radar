# Feature Specification: Full-Stack Local Environment

**Feature Branch**: `feat/003-full-stack-compose`  
**Created**: 2026-10-27  
**Status**: Draft  
**Input**: User description: "Add a root-level docker compose configuration that brings up the noa-trip-planner sample app from the oxp-sample-apps submodule, the infrastructure from the ioc-scaling-oxp submodule (using the existing deploy/ directory for ClickHouse and the OTel collector), and the local ioc-ce-security-detections service, wired so events flow from the sample app through the collector and event-exporter to the CE POST /callback endpoint. Add Makefile targets to start and stop the stack."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Start and stop the whole stack with one command (Priority: P1)

A developer wants a working local copy of the whole pipeline: a sample multi-agent app that produces telemetry, the OXP platform that stores and analyses it, and the CE service that receives events. Today they must start three separate stacks and wire hosts, ports and exporter rules by hand. They run one command to start everything and one command to stop it.

**Why this priority**: Without a single start and stop path there is no environment. Every other story builds on it.

**Independent Test**: On a machine with the submodules checked out and the required credentials set, run the start command. Every service reports ready, and the stop command removes them all.

**Acceptance Scenarios**:

1. **Given** the submodules are checked out and the developer has filled in the required settings, **When** they run the start command, **Then** the sample app, the OXP services, the telemetry collector, the database that stores telemetry and the CE service all start, and the command returns only after they are ready (or reports which one failed).
2. **Given** the stack is running, **When** the developer runs the stop command, **Then** all of its containers and networks are removed and no port stays bound.
3. **Given** the stack is stopped, **When** the developer runs the start command again, **Then** it works without manual cleanup.
4. **Given** the stack is running, **When** the developer opens the CE health address, **Then** it reports the OXP API as reachable.

---

### User Story 2 - Events reach the CE callback (Priority: P1)

A developer exercises the sample app and wants to see the CE receive the resulting events, so they can develop and test security detections end to end.

**Why this priority**: Delivering events to the CE is the purpose of the environment. A stack that starts but does not deliver events is not useful.

**Independent Test**: Send a request to the sample app, then check that the CE's received-event count has increased and its log shows accepted events.

**Acceptance Scenarios**:

1. **Given** the stack is running, **When** the developer uses the sample app, **Then** its telemetry reaches the collector, is stored, is passed to the event exporter, and matching events are delivered to the CE callback.
2. **Given** events were delivered, **When** the developer checks the CE metrics, **Then** the accepted-event counters have increased for the delivered event types.
3. **Given** the CE is not running, **When** the sample app produces telemetry, **Then** the rest of the stack keeps working and the missed deliveries are visible in the exporter's logs.

---

### User Story 3 - First-time setup is guided (Priority: P2)

A developer cloning the repo for the first time needs to know what to configure. A setup command creates any missing local settings files from the committed templates, never overwrites existing ones, and says which values (such as model gateway credentials) they must fill in.

**Why this priority**: The stack cannot start without credentials that cannot be committed. Clear guidance avoids a failed first run, but an experienced developer can do this by hand.

**Independent Test**: In a fresh clone, run the setup command and check that the settings files exist, nothing secret was written, and the output lists what is still required.

**Acceptance Scenarios**:

1. **Given** no local settings files exist, **When** the developer runs the setup command, **Then** each is created from its template and the output lists the values to fill in.
2. **Given** a settings file already exists, **When** the setup command runs, **Then** that file is left unchanged.
3. **Given** a required submodule is not checked out, **When** the developer runs setup or start, **Then** the command stops with a message naming the missing submodule and how to fetch it.
4. **Given** required credentials are blank, **When** the developer runs the start command, **Then** it says which are missing before starting anything that cannot work without them.

---

### User Story 4 - Reset to a clean state (Priority: P3)

A developer wants to throw away stored telemetry and database contents between experiments. A separate clean command stops the stack and removes its stored data, while the normal stop keeps it.

**Why this priority**: Useful for repeatable experiments but not needed for a first working environment.

**Independent Test**: Run the sample app, stop with the normal command and confirm data persists after a restart. Then run the clean command and confirm it is gone.

**Acceptance Scenarios**:

1. **Given** telemetry was stored, **When** the developer stops and restarts normally, **Then** the stored telemetry is still there.
2. **Given** telemetry was stored, **When** the developer runs the clean command, **Then** the stack is stopped and the stored data is removed.

---

### Edge Cases

- A port needed by the stack is already in use on the host: the start fails and names the conflicting service, without leaving a half-started stack behind.
- The OXP container images cannot be pulled because the developer is not signed in to the registry: the failure names the registry and what to do.
- The model gateway credentials are missing or wrong: the platform, collector and CE still start, and only the sample app's requests fail, with an error that points at the credentials.
- One service takes longer than usual to become ready: the start command waits up to a stated limit and then reports which service is not ready.
- The submodule updates its own definition of a service the stack reuses: the stack picks up the change on the next start without edits here, unless it removes something this repo depends on, which the start step reports.
- The developer runs the stack on Linux rather than macOS: host-name resolution between containers and the host must still work, or the documentation states it is unsupported.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The repository MUST provide one root-level definition that starts the sample app, the OXP platform services, the telemetry collector and its database, and the CE service together.
- **FR-002**: The OXP platform services and the CE service MUST be taken from their own definitions in the submodule and the app directory, not duplicated, so that updates to them apply without edits here.
- **FR-003**: The telemetry collector and database MUST come from the existing `deploy/` directory.
- **FR-004**: The sample app MUST send its telemetry to the collector, and the collector MUST store it and forward log events to the event exporter.
- **FR-005**: The event exporter MUST deliver matching events to the CE callback address, reachable from within the stack through the host-published port, using the exporter's own rule file kept in this repo (the submodule's shipped rules point at `localhost`, which is wrong inside a container).
- **FR-006**: The CE service MUST be configured to check the OXP API at an address reachable from within the stack (the host-published port) and to listen on the port the exporter's rules target.
- **FR-007**: The repository MUST provide Makefile targets to set up, start, stop and clean the stack, listed in the existing `make help` output.
- **FR-008**: The start target MUST wait until services are ready, fail with the name of any that are not, and print the addresses of the useful endpoints (CE health, OXP API, sample app, message broker and graph database consoles).
- **FR-009**: The stop target MUST remove the stack's containers and networks and keep stored data. The clean target MUST also remove stored data.
- **FR-010**: The setup target MUST create missing local settings files from the committed templates without overwriting existing ones and without writing secrets, and MUST say which values the developer has to supply.
- **FR-011**: No credentials or tokens MUST be committed. Local settings files MUST be excluded from version control.
- **FR-012**: The start and setup targets MUST check that the required submodules are checked out and name any that are missing.
- **FR-013**: The submodules MUST NOT be modified. All wiring lives in this repository.
- **FR-014**: The repository documentation MUST describe the full-stack environment: prerequisites, setup, start, stop, clean, endpoints and how to verify events reach the CE.

### Key Entities

- **Stack**: The set of services started together: sample app, OXP platform, telemetry collector and database, CE service.
- **Local settings**: The uncommitted files holding credentials and overrides, created from committed templates.
- **Exporter rules**: The list of event filters and callback addresses the event exporter uses. This repo keeps its own copy for the stack.
- **Stored data**: Telemetry and platform state that survives a normal stop and is removed by clean.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After first-time setup, a developer starts the whole stack with one command and has every service ready within 10 minutes on a typical development laptop, excluding the one-time image downloads.
- **SC-002**: A developer stops the whole stack with one command, and afterwards no stack containers remain and no stack ports stay bound.
- **SC-003**: After using the sample app once, the CE's accepted-event count rises within 60 seconds.
- **SC-004**: A first-time developer finishes setup in 5 steps or fewer (clone with submodules, setup command, fill in credentials, start, check) following only the documentation.
- **SC-005**: 100% of start failures caused by missing submodules, missing credentials or occupied ports name the cause.
- **SC-006**: Running the stop command and then the start command five times in a row succeeds every time without manual cleanup.
- **SC-007**: No committed file in the repository contains credentials (verified by the repository's Legit secret scanning).

## Assumptions

- The developer runs Docker Desktop on macOS, the same setup the existing `deploy/` files and the OXP compose already assume. Linux support is out of scope unless host-name resolution works without extra work.
- The sample app is `noa-trip-planner-a2a` (`trip-planner`, `slim`, `mcp-server`; originally `noa-trip-planner`); the larger `noa` sample is out of scope. The experiment CLI still comes from `noa-trip-planner/experiments`.
- The OXP container images come from a private registry, so the developer signs in once beforehand. Documented, not automated.
- Model gateway credentials are the developer's own and are supplied through the local settings file.
- Existing `deploy/` files are the developer's telemetry design and are used as written, apart from removing the obsolete version line, which only causes a warning.
- The stack is for local development, not production: plain HTTP, default development passwords and published ports are acceptable.
- The CE service stays unchanged by this feature; only how it is started and configured is new.
- Ports follow the existing defaults of each component, with the CE on 9100 to match the exporter rules.
