# Feature Specification: Experiment as a Compose Service

**Feature Branch**: `feat/023-experiment-compose-service`
**Created**: 2026-12-13
**Status**: Draft
**Input**: User description: "update the makefile target for `make stack-experiment` to run the mad-attack-env application as a docker compose service that can be configured as a workload for the enforcement proxy when needed"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Run the experiment as a stack service (Priority: P1)

A developer with the full stack running runs `make stack-experiment` and the traced experiment (the multi-agent debate application) runs as a service of the stack's container environment, on the stack's network, instead of as a process on the developer's machine. The same experiment choices (`EXPERIMENT_APP`, `LOG_LEVEL`) still work, traces still reach the stack's collector, events still reach the detector, and output still lands under the project's `output` folder.

**Why this priority**: This is the change requested; every other story depends on the experiment being a service.

**Independent Test**: With the stack up, run `make stack-experiment` for each supported experiment and confirm the run finishes, output files appear, and the detector's event counter increases.

**Acceptance Scenarios**:

1. **Given** the stack is running, **When** the developer runs `make stack-experiment`, **Then** the experiment runs in a container on the stack's network, finishes, and the container is removed afterwards.
2. **Given** `EXPERIMENT_APP=colluding-mmlupro`, **When** the developer runs the target, **Then** that experiment's configuration is used and the run is traced with prompt content captured, as today.
3. **Given** the stack is not running, **When** the developer runs the target, **Then** it fails quickly with a message that names `make stack-up`.
4. **Given** the developer has no local Python tooling installed, **When** they run the target, **Then** it works (only a container runtime is needed).

---

### User Story 2 - Mediate the experiment through the enforcement proxy (Priority: P2)

A developer who enabled the optional enforcement proxy can list the experiment service as a workload (service name mapped to an agent identity of an onboarded multi-agent system), so its outbound calls are mediated by the proxy. When the proxy is off, nothing about the experiment changes.

**Why this priority**: The service must be addressable by name and by the proxy's identity mapping, but the proxy is optional and off by default.

**Independent Test**: With the proxy enabled and the service mapped as a workload, run the experiment and confirm its model and tool traffic passes through the proxy; with the proxy off, confirm the run is unchanged.

**Acceptance Scenarios**:

1. **Given** the proxy is enabled and the identity file maps the experiment service to an agent, **When** the developer starts the stack and runs the experiment, **Then** the service is enrolled and its traffic is mediated.
2. **Given** the proxy is off, **When** the stack's rendered configuration is checked, **Then** it is identical to before apart from the new service.
3. **Given** the developer asks for a workload mapping, **When** they name the experiment service, **Then** the mapping helper accepts it as a service of this stack.

---

### User Story 3 - Keep the stack and its checks stable (Priority: P3)

The new service is defined once, does not start with `make stack-up`, carries no credentials in files committed to the repository, and is covered by the existing automated checks.

**Why this priority**: Guards against regressions in a stack other users depend on.

**Independent Test**: Run the repository's checks and confirm they pass, and that `make stack-up` starts exactly the same services as before.

**Acceptance Scenarios**:

1. **Given** a fresh checkout, **When** `make stack-up` runs, **Then** the experiment service is not started.
2. **Given** the model gateway settings are missing, **When** the target runs, **Then** it fails fast naming the missing setting.

---

### Edge Cases

- Model gateway credentials missing or the gateway unreachable from inside the container: the run stops with a clear message; no secret is printed.
- Output folder not writable by the container user: the run reports it instead of failing silently.
- Two experiment runs started at once: the second does not corrupt the first's output.
- The proxy is on but the service is not mapped as a workload: the experiment runs unmediated and the target says so.
- The stack's collector is reachable from the host but not from the container network (or the reverse): the target uses the address valid inside the stack.
- A developer interrupts the run: the container stops and is removed.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: `make stack-experiment` MUST run the experiment application as a container service of the stack's environment, not as a host process.
- **FR-002**: The target MUST keep its existing choices: `EXPERIMENT_APP` (HiddenBench default, MMLU-Pro) and `LOG_LEVEL`.
- **FR-003**: The target MUST NOT require host Python tooling; only the container runtime already needed by the stack.
- **FR-004**: The service MUST send traces to the stack's collector and capture prompt content, as the current experiment configurations do.
- **FR-005**: The service MUST write run output to the project's `output` folder on the host.
- **FR-006**: The service MUST be definable as a workload in the enforcement proxy's identity mapping, using its stable service name, and the mapping helper MUST accept that name.
- **FR-007**: With the proxy off, the stack's rendering MUST be unchanged except for the added service, and the service MUST NOT start with `make stack-up`.
- **FR-008**: The target MUST fail fast, naming the fix, when the stack is not running or required model gateway settings are missing.
- **FR-009**: No credential MUST be committed or baked into an image; gateway settings come from the developer's git-ignored settings file.
- **FR-010**: The experiment container MUST be removed after the run, including on interruption.
- **FR-011**: The target MUST still print the closing hint on how to verify that events reached the detector.
- **FR-012**: Documentation, the stack smoke tests and the project's constraint notes MUST describe the new behaviour.

### Key Entities

- **Experiment service**: A one-shot service of the stack that runs a chosen experiment; has a name, a chosen experiment configuration, and an output location.
- **Workload mapping**: The entry in the proxy identity file that ties a stack service name to an agent identity of an onboarded multi-agent system.
- **Experiment configuration**: The per-experiment settings file kept for the stack (observability on, content captured).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A developer with only the container runtime and the running stack completes an experiment with a single command and no other tool installs.
- **SC-002**: Both supported experiments finish and produce events the detector counts, with the same output as the host-run version.
- **SC-003**: With the proxy enabled and the service mapped, a developer can go from an onboarded system to a mediated experiment run following the documented steps, in under 10 minutes excluding model time.
- **SC-004**: With the proxy off, `make stack-up` starts the same set of services as before the change (100%).
- **SC-005**: A missing stack or missing gateway setting is reported in under 5 seconds with the corrective command.
- **SC-006**: All existing repository checks pass.

## Assumptions

- The experiment project already has a container image definition and a one-shot service definition; this feature builds on them rather than replacing them.
- The experiment remains a one-shot job, not a long-lived service.
- Model gateway settings continue to come from the project's existing git-ignored settings file.
- The scoring mode that needs host container access stays out of scope.
- The enforcement proxy stays optional and off by default; how the proxy enrolls a container is unchanged.
- The project's standalone use (its own Makefile and CI) keeps working.
