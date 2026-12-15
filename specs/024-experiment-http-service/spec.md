# Feature Specification: Experiment HTTP Service

**Feature Branch**: `feat/024-experiment-http-service`
**Created**: 2026-12-14
**Status**: Draft
**Input**: User description: "add an HTTP service package to mad_attack_env that is a long-lived server wrapper hosting a /ready healthcheck and a start request that calls the same endpoints as the CLI (running an experiment), runnable in Docker and stood up with Compose as a long-lived service instead of the mad-attack-env container running the CLI directly"

## Background

Today the experiment generator (`mad_attack_env`) is a command-line job: a container starts, runs one experiment and exits. Platforms that govern workloads, such as the enforcement proxy, only enroll long-lived services that report readiness (the NOA demo is the reference shape) and cannot adopt a one-shot job (finding of feature 023). This feature gives the experiment generator a long-lived service form: it starts, reports when it is ready, and runs experiments when asked, doing the same work the command line does.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Stand the experiment service up and know when it is ready (Priority: P1)

An operator starts the experiment service with the container tooling and it stays running. A readiness check answers "ready" once the service can accept work, and "not ready" otherwise, so a platform (or a person) can tell when it is safe to send work. Nothing runs until asked.

**Why this priority**: Readiness and staying alive are what a governed platform needs before it will enroll the service; without them nothing else is useful.

**Independent Test**: Start the service container, poll the readiness check until it reports ready, confirm the container is still running a minute later with no experiment started and no model calls made.

**Acceptance Scenarios**:

1. **Given** the service has just started, **When** the readiness check is called, **Then** it answers "not ready" until start-up finishes and "ready" afterwards, within 15 seconds on a normal machine.
2. **Given** the service is ready and idle, **When** time passes, **Then** it stays running and makes no model or tracing calls.
3. **Given** the service is running, **When** its container health status is read, **Then** it reports healthy using the readiness check.
4. **Given** a required setting (the model gateway) is missing, **When** the service starts, **Then** it reports "not ready" with the missing setting named, and does not accept experiment requests.

---

### User Story 2 - Start an experiment by request, like the command line (Priority: P1)

A caller asks the service to start an experiment by name, with the same options the command line takes (which experiment, log level, tracing, run-name suffix), and gets back immediately a run identifier. The experiment runs in the background and produces the same output artifacts as the command line, in the same place, and sends the same traces to the stack's collector. The caller can ask for the run's status and for the list of available experiments, as the command line's `list` does.

**Why this priority**: This is the capability being replaced; without it the service does nothing the CLI container did.

**Independent Test**: Start a short (2-sample) experiment by request, poll its status until it completes, and compare its artifacts and the events reaching the detector with a command-line run of the same experiment.

**Acceptance Scenarios**:

1. **Given** the service is ready, **When** a caller starts a named experiment, **Then** the reply is immediate and carries a run identifier, and the run begins.
2. **Given** a run in progress, **When** the caller asks for its status, **Then** it reports queued, running, succeeded or failed, with when it started and ended, and on failure the reason (never prompt or reply text).
3. **Given** a finished run, **When** its artifacts are inspected, **Then** they match what the command line produces for the same experiment (same folders, same run name rules).
4. **Given** the caller asks for the experiments, **When** the list is returned, **Then** it holds the same names as the command line's `list`, plus the stack's own experiment configurations.
5. **Given** an unknown experiment name or invalid option, **When** the caller starts a run, **Then** the request is refused with a clear message and nothing runs.

---

### User Story 3 - One run at a time, safe to stop (Priority: P2)

Because a run makes many paid model calls and writes one output folder, the service runs one experiment at a time. A second start request while one is running is refused with the running run's identifier. A caller can cancel a running experiment, and stopping the service (container stop) ends the run cleanly instead of leaving partial work unmarked.

**Why this priority**: Prevents duplicated spend and corrupted output; important but the service is usable without it for a single caller.

**Independent Test**: Start a run, send a second start (refused), cancel the first and confirm it ends as cancelled; start another and stop the container, confirm the run is recorded as interrupted.

**Acceptance Scenarios**:

1. **Given** a run is in progress, **When** another start request arrives, **Then** it is refused and names the running run.
2. **Given** a run in progress, **When** the caller cancels it, **Then** the run stops within 30 seconds and its status is cancelled.
3. **Given** a run in progress, **When** the service is asked to stop, **Then** the run is ended cleanly, its status is recorded as interrupted, and the container exits within the platform's stop period.
4. **Given** the service process restarts inside the same container after an interruption, **When** the status of the earlier run is requested, **Then** it is reported as interrupted (not running); after a container restart the history is empty and the run is reported as unknown, because the governed form keeps no durable storage.

---

### User Story 4 - Replace the one-shot container in the stack (Priority: P2)

In the full-stack environment the experiment service runs as a long-lived Compose service in place of the one-shot container, and `make stack-experiment` starts a run by calling it and follows the run to completion, keeping the same choices (`EXPERIMENT_APP`, `LOG_LEVEL`) and the same closing hint. The service is shaped so a governed platform can enroll it as a workload: long-lived, a readiness check, no host folders mounted, read-only filesystem apart from scratch space, no extra privileges.

**Why this priority**: Delivers the original goal (mediation by the enforcement proxy) and keeps the developer's command unchanged; it depends on stories 1 and 2.

**Independent Test**: With the stack up, run `make stack-experiment` and confirm the run completes through the service; then enroll the service as a proxy workload and confirm the platform qualifies it.

**Acceptance Scenarios**:

1. **Given** the stack is up, **When** the developer runs `make stack-experiment`, **Then** a run starts through the service, progress and the final status are shown, and the command's exit status reflects success or failure.
2. **Given** `make stack-up` is run, **When** it finishes, **Then** the stack's other services are unchanged, and the experiment service is present only if that is the documented default (see Assumptions).
3. **Given** the proxy is on and the service is mapped as a workload, **When** `make stack-up` runs, **Then** the proxy qualifies the enrollment without errors about the workload's shape.
4. **Given** a finished run, **When** the developer wants the artifacts, **Then** there is a documented, supported way to retrieve them from the service.

---

### Edge Cases

- A start request arrives before the service is ready: refused, "not ready".
- The model gateway or collector is unreachable when a run starts: the run fails fast with the reason in its status; the service stays up and ready for the next request.
- The output location already holds a different run under the same run name (as in feature 023): the run fails with the existing "different run" message in its status; no data is overwritten.
- A caller asks for the status of an unknown run identifier: a clear "not found".
- Many status polls or repeated readiness checks: no effect on a running experiment.
- The service is reached from outside the stack: start and cancel requests are protected (see Assumptions); readiness stays open so a platform can check it.
- A request body is very large or malformed: refused without effect.
- The service restarts mid-run: the earlier run is reported interrupted (same container) or unknown (new container); no run resumes by itself, and the run's own checkpoint lets a rerun retry only failed cases when its output survives.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The experiment generator MUST provide a long-lived service form that, once started, stays running until stopped and runs nothing until asked.
- **FR-002**: The service MUST expose a readiness check that reports ready only when it can accept work, and not ready (with the reason) otherwise; it MUST be usable as a container health check and answer in under 1 second.
- **FR-003**: The service MUST accept a request to start an experiment by name, taking the same options as the command line (experiment, log level, tracing, run-name suffix) and MUST reply immediately with a run identifier.
- **FR-004**: A started run MUST perform the same work as the command line's experiment run: the same artifacts in the same output folders, the same run-name rules, the same traces to the stack's collector, the same registration of the multi-agent system.
- **FR-005**: The service MUST expose the status of a run (queued, running, succeeded, failed, cancelled, interrupted) with start and end times and, on failure, a reason that never contains prompt or reply text.
- **FR-006**: The service MUST expose the list of available experiments, equal to the command line's list plus the stack's configurations.
- **FR-007**: The service MUST run at most one experiment at a time and refuse another start with the running run's identifier.
- **FR-008**: The service MUST allow a run to be cancelled and MUST end a running experiment cleanly when the service is asked to stop, recording the status as interrupted.
- **FR-009**: The service MUST refuse unknown experiments, invalid options and malformed or oversized requests without starting anything.
- **FR-010**: The service MUST NOT accept an arbitrary configuration or file path from a caller; only named experiments.
- **FR-011**: Start and cancel requests MUST be protected so that only intended callers can spend model credits, and artifact downloads MUST be protected because traces hold prompt and reply text; readiness, the experiment list and run status MUST stay unauthenticated (they carry no content).
- **FR-012**: The service MUST run in a container shaped for governed platforms: no mounted host folders, a read-only filesystem apart from scratch space, no added privileges, a readiness-based health check, and settings from environment only.
- **FR-013**: The service MUST NOT log or return prompt or reply text, credentials or the content of the model gateway settings.
- **FR-014**: In the full-stack environment, `make stack-experiment` MUST start and follow a run through the service, keeping `EXPERIMENT_APP`, `LOG_LEVEL` and the closing hint, and exiting non-zero when the run does not succeed.
- **FR-015**: The service MUST be definable as a workload of the enforcement proxy; the stack MUST qualify it when mapped, or document precisely what blocks it.
- **FR-016**: Run artifacts MUST be retrievable by a documented, supported way that does not rely on a mounted host folder.
- **FR-017**: The command line and its container MUST keep working unchanged for standalone use.
- **FR-018**: Documentation, the stack smoke tests, the service's own tests and the project constraint notes MUST describe and cover the new behaviour.

### Key Entities

- **Experiment service**: the long-lived server; has a readiness state, the one active run (if any) and a history of recent runs.
- **Experiment**: a named run configuration (bundled with the generator or provided by the stack); listed by name.
- **Run**: one execution of an experiment; has an identifier, the experiment name, options, state, start and end times, a failure reason, and its artifacts location.
- **Readiness**: ready or not ready, with the missing setting or the cause.
- **Artifacts**: the public traces and restricted evaluator files a run writes.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A started service reports ready within 15 seconds and stays running for at least 10 minutes idle with zero model calls.
- **SC-002**: Starting a run returns a run identifier in under 1 second, whatever the run's length.
- **SC-003**: For the same experiment and settings, a run through the service produces the same set of artifacts and the same number of events at the detector as the command line (the same set of artifact file kinds and the same number of sessions at the detector in a 2-sample comparison; event counts are reported side by side because they depend on model behaviour).
- **SC-004**: A second start while one runs is refused 100% of the time, and a cancel ends the run within 30 seconds.
- **SC-005**: Stopping the container during a run ends it within the stop period (default 10 seconds, or the documented longer period) with the run recorded as interrupted (the Compose stop period is 40 seconds, to cover cancel escalation of up to 15 seconds).
- **SC-006**: `make stack-experiment` completes a 2-sample run through the service with the same developer inputs as before and exits non-zero for a failed run.
- **SC-007**: With the proxy on and the service mapped, the proxy qualifies the enrollment, or the blocking reason is documented with the evidence.
- **SC-008**: No prompt text, reply text or credential appears in the service's logs or responses in a test run.
- **SC-009**: All existing repository checks and the standalone command-line tests still pass.

## Assumptions

- Child-process output (progress, counters) is forwarded unchanged to the container log, as the command-line container does today; the service's own log lines carry no experiment content.
- The service lives beside the command line in the experiment generator and calls the same internal run entry the command line calls, so behaviour is shared rather than duplicated.
- "Same endpoints as the CLI" means the same operations: run an experiment (`mad`) and list experiments (`list`). Scoring (`score`) is out of scope: it needs host container access, which governed workloads are denied.
- The service is reached over plain HTTP on the stack's network and is not published to the host by default; start and cancel need a shared token set by environment (default: required, generated into the git-ignored settings file by `make stack-setup`), readiness and listing are open.
- Callers name experiments only; the stack's own experiment configurations are baked into the service image so no host folder needs mounting.
- Artifacts are retrieved through the service (listing and downloading a run's files, or a documented copy from the container); the exact mechanism is a planning decision. Output is not on a mounted folder in the governed form.
- Run history is kept in memory plus a small marker in scratch space so a process restart in the same container can report an interrupted run; it is not a durable store, and the governed form has no durable storage, so artifacts are fetched before the container is replaced.
- Whether the idle service starts with `make stack-up` or only on demand is decided in planning; the default is on demand unless the proxy is on and the service is mapped.
- Whether the proxy can route the service's model, collector and management calls is verified in the live check; if it cannot, SC-007 records the blocker (feature 023 found the proxy's other limits: no volumes, no `include` in the application's Compose file, a healthcheck, long-lived).
- The experiment's own output naming and its "different run" collision rule are unchanged.
