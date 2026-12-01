# Feature Specification: Detection UI delivered as a container of the stack

**Feature Branch**: `feat/020-frontend-container`
**Created**: 2026-11-30
**Status**: Draft
**Input**: User description: "Deliver the detection UI (frontend/) dockerized: a container built and started with the rest of the stack by make stack-up, serving the UI on a classic UI host port, configured at run time the way the other components are, reading the cognition store and the CF management API from the browser at their published ports as today"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Start the stack and open the detection UI (Priority: P1)

A developer or presenter starts the full local stack with the one command they already use. When the stack reports ready, the detection UI is already running next to the platform and the detector: they open its address in a browser and see the application portfolio with the live data (application, sessions, investigations), without installing or starting anything else.

**Why this priority**: the UI is delivered as part of the product; until it starts with the stack, every demo needs a separate developer tool chain and a second command.

**Independent Test**: on a machine with only the stack prerequisites (no UI tool chain), start the stack, open the UI address, and check that the portfolio shows the application once it is onboarded and a session once an experiment has produced one.

**Acceptance Scenarios**:

1. **Given** a clean machine with the stack prerequisites, **When** the stack is started, **Then** the UI is built, started and reported ready together with the other services, and its address is listed with the other endpoints.
2. **Given** the stack is running, **When** the UI address is opened, **Then** the portfolio, the application page, Investigations and an investigation (Verdict and Analyze History) behave exactly as with the development server, live data included.
3. **Given** the stack is running, **When** an address inside the UI (for example an investigation) is opened directly or the page is reloaded, **Then** that page is shown, not an error.
4. **Given** the stack is stopped or cleaned, **When** the stack commands run, **Then** the UI container is stopped or removed with the rest.

---

### User Story 2 - Configure the UI where the other components are configured (Priority: P2)

An operator who runs the stack with a different store namespace, a different cognition engine name, other published addresses or another polling interval sets them where every other component of the stack takes its settings, and restarts; the UI follows without a rebuild of its image.

**Why this priority**: the defaults fit the local stack; any other environment needs the same settings to change, and the other components take theirs at start, from the stack's settings.

**Independent Test**: change one UI setting (for example the polling interval or the namespace prefix) in the stack's settings, restart the UI service only, and check in the browser that the new value is in use, with the same image.

**Acceptance Scenarios**:

1. **Given** no UI setting is given, **When** the stack starts, **Then** the UI uses the same defaults as the development server (store namespace, engine name, API addresses, polling interval).
2. **Given** a UI setting is changed in the stack's settings, **When** only the UI service is restarted, **Then** the UI uses the new value and its image is not rebuilt.

---

### User Story 3 - Development server keeps working alongside (Priority: P3)

A developer working on the UI keeps using the development server with live reload while the stack, UI container included, is running.

**Why this priority**: the container is the delivery; day-to-day UI work still needs the fast loop, and both must be usable at the same time.

**Independent Test**: with the stack running, start the development server and check that both serve the UI at the same time on different ports.

**Acceptance Scenarios**:

1. **Given** the stack is running with the UI container, **When** the development server is started with its documented command, **Then** it starts on its own port without a conflict and shows the same data.

### Edge Cases

- The UI's host port is already taken: the stack start fails before starting anything and names the port and the UI service, as it does for the other services.
- The store or the management API is not reachable from the browser: the UI shows the same "unreachable" messages as today; the container itself stays healthy.
- A setting has an invalid value (for example a non-numeric polling interval): the UI falls back to the default, as the development server does.
- The image is built on a machine with no registry credentials: the build needs none (public base images and packages only).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The UI MUST be built and started as a service of the stack by the existing start command, and stopped and removed by the existing stop and clean commands, with no extra command.
- **FR-002**: The stack MUST report the UI ready only when it answers on its address, like the other services, and list the UI address among the endpoints printed when the stack is ready.
- **FR-003**: The UI MUST be served on host port 3000 by default (a conventional UI port, free in the stack); the port MUST be configurable in the stack's settings and checked with the other ports before the stack starts.
- **FR-004**: The UI served by the container MUST behave exactly as the development server's: same pages, same data, same polling, read only; every address inside the UI MUST load on direct access and reload.
- **FR-005**: The UI MUST read its settings (store API address, management API address, store namespace prefix, engine name, polling interval) when the container starts, from the stack's settings, with the same defaults as today; changing them MUST NOT need an image rebuild.
- **FR-006**: The browser MUST keep reading the store and the management API at their published addresses, as today; the container MUST NOT proxy or store any data.
- **FR-007**: The image MUST be built from the repository with public base images and public packages only, contain only what serving the UI needs (no source tree, development tools, settings files or credentials), and run without root privileges, like the other services of this repository.
- **FR-008**: The development server MUST keep working unchanged, on its own port, while the stack runs the UI container.
- **FR-009**: The documentation (repository README, UI README, local stack notes) MUST say how the UI is started with the stack, its address, its settings and how they map to the development server's.

### Key Entities

- **UI settings**: the values the UI needs at start (two API addresses, namespace prefix, engine name, polling interval, host port), each with the same default as the development server's.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: From a clean machine with the stack prerequisites, one start command brings up the UI with the stack, and its address shows the portfolio in under 5 seconds once the stack reports ready.
- **SC-002**: All UI pages (portfolio, application, Investigations, investigation Verdict and Analyze History) load on direct access and on reload, with no browser console error.
- **SC-003**: A change of any UI setting takes effect after a restart of the UI service alone, with the same image.
- **SC-004**: The development server and the UI container run side by side with no port conflict.

## Assumptions

- The browser runs on the machine that publishes the stack's ports (the local stack), as today; serving the UI to other machines, and the address the browser uses for the APIs there, is out of scope beyond making those addresses settings.
- "Configured the way the other components are" means: settings in the stack's settings file with defaults in the compose configuration, read at container start (as the detector service does).
- Port 3000 is chosen by the user's request for a conventional UI port; the detector's default port (8080) is avoided. In a follow-up the user moved the development server to 3000 too (it was 8001), so the two do not run at the same time unless `VITE_APP_CLIENT_PORT` is set.
- The UI's look and behaviour are those already delivered on branch `ce-frontend` (commit `202815d`); this feature changes how it is delivered, not what it shows.
