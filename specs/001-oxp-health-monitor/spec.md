# Feature Specification: OXP Health Monitor Service

**Feature Branch**: `feat/001-oxp-health-monitor`  
**Created**: 2026-10-14  
**Status**: Draft  
**Input**: User description: "Create a python application based on fastapi. It will only have health and metrics endpoints served for now. However, it will run periodic tasks to check on the status of the OXP API using the client in ioc-scaling-oxp/ioc-analytics-api/api/oxp/client. Any configs of the client will also need to be configured in the server config (e.g., server endpoint, etc.)." (Clarified 2026-10-14: the check targets the OXP API's HTTP health endpoint, not its backing databases; see Clarifications.)

## Clarifications

### Session 2026-10-14

- Q: How should the service check that the OXP API endpoint is available and healthy? → A: The service makes its own HTTP GET to the OXP API's `/healthz` endpoint. It does not use `oxp.client`, which has no remote/HTTP client; it only offers `LocalClient` (direct ClickHouse/Neo4j access) and `GoldenClient` (mock data).
- Q: What counts as "healthy" for the OXP API? → A: An HTTP 200 response from `/healthz` within the timeout. Any other status code, a timeout, or a connection error is a failed check.
- Q: Does the OXP API need authentication for `/healthz`, and how are redirects and TLS handled? → A: No authentication; configuration is the base URL plus a TLS-verify flag (default on). Redirects are not followed and count as failures.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Service Health and OXP Status (Priority: P1)

An operator or orchestration platform needs to know whether the service is running and whether the OXP API it monitors is currently available. They query a health endpoint and receive a clear, machine-readable answer.

**Why this priority**: A running service with a trustworthy health signal is the minimum viable product. It is the foundation every other capability builds on.

**Independent Test**: Start the service with valid configuration and request the health endpoint. It reports the service as alive and includes the most recent OXP check result.

**Acceptance Scenarios**:

1. **Given** the service has started, **When** an operator requests the health endpoint, **Then** a success response is returned indicating the service is alive.
2. **Given** the most recent OXP status check succeeded, **When** the health endpoint is requested, **Then** the response reports OXP as reachable, with the time of the last check.
3. **Given** the most recent OXP status check failed, **When** the health endpoint is requested, **Then** the response reports OXP as unreachable, with the time and reason for the failure, while the service itself still reports as alive.
4. **Given** the service has started but no OXP check has completed yet, **When** the health endpoint is requested, **Then** the response reports OXP status as "unknown" rather than healthy or failed.

---

### User Story 2 - Periodic OXP Status Checks (Priority: P1)

The service automatically checks the status of the OXP API on a recurring schedule, without anyone triggering it, so that current status is always available.

**Why this priority**: This is the core purpose of the service and what gives the health and metrics endpoints meaning.

**Independent Test**: Run the service against a reachable OXP API and observe that checks execute repeatedly at the configured interval, then make the API unavailable and observe that subsequent checks record failures.

**Acceptance Scenarios**:

1. **Given** the service is running with a configured check interval, **When** that interval elapses, **Then** a new OXP status check runs and its result replaces the previously recorded result.
2. **Given** the OXP API becomes unreachable, **When** the next scheduled check runs, **Then** the failure is recorded and the service continues running and scheduling checks.
3. **Given** the OXP API recovers after an outage, **When** the next scheduled check runs, **Then** the recorded status returns to reachable without a service restart.
4. **Given** a check is still in progress when the next interval elapses, **When** the schedule fires, **Then** overlapping checks do not pile up.

---

### User Story 3 - Metrics Exposure (Priority: P2)

An operator's monitoring system scrapes a metrics endpoint to track OXP availability and check behavior over time, and to alert on problems.

**Why this priority**: Metrics enable trend analysis and alerting. They add value on top of the point-in-time health signal but are not required for basic operation.

**Independent Test**: Request the metrics endpoint after several checks have run and confirm it exposes check counts, outcomes, and durations in a format a standard monitoring system can scrape.

**Acceptance Scenarios**:

1. **Given** several checks have run, **When** the metrics endpoint is requested, **Then** it exposes the total number of checks, split by success and failure.
2. **Given** checks have run, **When** the metrics endpoint is requested, **Then** it exposes the duration of checks and whether OXP was reachable on the most recent check.
3. **Given** no check has run yet, **When** the metrics endpoint is requested, **Then** a valid response is still returned with zero counts.

---

### User Story 4 - Centralized Configuration (Priority: P2)

An operator configures the service in one place. Every setting needed to reach the OXP API (its base URL and a TLS-verification flag) is exposed through the service's own configuration, along with the service's own settings such as check interval and listening address.

**Why this priority**: The service cannot connect to different environments without it, but a single default environment suffices for early testing.

**Independent Test**: Change the OXP API base URL and check interval in the service configuration, restart, and confirm the service checks the newly configured API at the new interval.

**Acceptance Scenarios**:

1. **Given** the operator has set the OXP API connection values in the service configuration, **When** the service starts, **Then** the checks use those values and no separate configuration is needed.
2. **Given** a required setting is missing or invalid, **When** the service starts, **Then** it fails fast with a message naming the offending setting.
3. **Given** the operator has set a check interval, **When** the service runs, **Then** checks occur at that interval.
4. **Given** the OXP API base URL contains embedded credentials (userinfo such as `user:pass@host`), **When** the service starts, **Then** it refuses to start with a message naming the setting, so no credential can reach logs or responses.

---

### Edge Cases

- OXP API is unreachable at startup: the service still starts, reports OXP status as "unknown" until the first check completes, and then reports it as unreachable.
- OXP API responds slowly or hangs: each check has a bounded timeout, so one stuck check cannot block later checks or the health endpoint.
- Check interval is set to zero, negative, or non-numeric: startup fails with a clear configuration error.
- Health and metrics endpoints are requested while a check is running: they respond immediately using the last recorded result rather than waiting for the check.
- Service shuts down mid-check: the check is cancelled and any connections held for it are released.
- Repeated consecutive failures: each failed check is logged (reason and duration) and counted in metrics, without unbounded growth of stored state.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The service MUST expose a health endpoint that reports whether the service is alive, together with the latest OXP status result. The endpoint's HTTP status reflects only the service's own liveness (200 while the process runs); OXP availability is conveyed in the response body, never by the HTTP status code.
- **FR-002**: The health endpoint MUST report OXP status as one of reachable, unreachable, or unknown, and include the time of the last check and a failure reason when applicable.
- **FR-003**: The service MUST expose a metrics endpoint in a format standard monitoring systems can scrape.
- **FR-004**: Metrics MUST include the total count of OXP checks by outcome, the duration of checks, the OXP reachability on the latest check, and the time of the last successful check.
- **FR-005**: The service MUST run OXP status checks automatically on a recurring, configurable interval, starting when the service starts and stopping when it shuts down.
- **FR-006**: Each OXP status check MUST perform an HTTP GET against the OXP API's `/healthz` endpoint (served by `ioc-scaling-oxp/ioc-analytics-api`). A check succeeds only if the response status is HTTP 200 within the configured timeout; any other status (including 3xx and 5xx; redirects are not followed), a timeout, or a connection error MUST be recorded as a failure with the cause as reason. The response body is not inspected. The check MUST NOT use `oxp.client`, which has no remote client, and MUST NOT connect to the OXP backing databases.
- **FR-007**: Each check MUST have a configurable timeout, and a timed-out check MUST be recorded as a failure.
- **FR-008**: A failed check MUST NOT stop the service or cancel future checks.
- **FR-009**: Checks MUST NOT overlap; if one is still running when the next is due, the due check is skipped or deferred.
- **FR-010**: Health and metrics endpoints MUST respond from stored results and MUST NOT trigger a live OXP check themselves.
- **FR-011**: Every setting needed to reach the OXP API MUST be configurable through the service's own configuration: the base URL (required, `http` or `https`) and a TLS certificate verification flag (default on). The OXP API's `/healthz` is unauthenticated, so no credentials are configured.
- **FR-012**: The service MUST also be configurable for its own settings: listening address and port, check interval, and check timeout.
- **FR-013**: The service MUST validate configuration at startup and refuse to start with a message identifying any invalid or missing required setting.
- **FR-014**: The OXP API base URL MUST NOT contain embedded credentials; startup MUST fail if it does. No secret values are part of the configuration.
- **FR-015**: The service MUST NOT expose any endpoints beyond health and metrics at this time.
- **FR-016**: The service MUST release HTTP client resources cleanly on shutdown.

### Key Entities

- **OXP Status Check Result**: The outcome of a single check, with the time it ran, whether it succeeded, how long it took, and a failure reason if it did not. The service retains the latest result, plus running totals for metrics.
- **Service Configuration**: The complete set of operator-controllable settings, covering the service's own behavior (address, check interval, check timeout) and every setting needed to reach the OXP API.
- **Health Report**: A point-in-time summary combining service liveness with the latest OXP Status Check Result.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An operator can start the service and see a valid health response within 10 seconds of startup.
- **SC-002**: Health and metrics requests are answered in under 1 second, including while a check is running or OXP is unreachable.
- **SC-003**: When the OXP API becomes unreachable, the health endpoint reflects it within one check interval plus one check timeout.
- **SC-004**: When the OXP API recovers, the health endpoint reflects it within one check interval plus one check timeout, with no restart.
- **SC-005**: The service keeps running through at least 24 hours of continuous OXP outage without crashing or growing in memory use beyond a stable bound.
- **SC-006**: 100% of OXP API connection settings can be changed through the service configuration alone.
- **SC-007**: With deliberately invalid configuration, the service refuses to start in 100% of cases and names the failing setting.
- **SC-008**: A standard monitoring system can scrape the metrics endpoint with no custom adapters.

## Assumptions

- "OXP status" means the OXP API answers its `/healthz` endpoint successfully within the timeout. `/healthz` is a liveness probe; it does not verify the databases behind the API.
- `oxp.client` is not used, because it has no HTTP client (only `LocalClient` for direct database access and `GoldenClient` for mock data). Adding a remote client to it is out of scope.
- The default check interval is 30 seconds and the default check timeout is 10 seconds; both are configurable.
- Only the latest check result and aggregate counters are retained, in memory. Historical results are not persisted across restarts.
- The health and metrics endpoints are unauthenticated, as is typical for infrastructure probes, and are expected to run on an internal network.
- A single instance of the service runs per environment. Coordinating checks across multiple instances is out of scope.
- The service is read-only with respect to OXP and does not write data to it.
- Out of scope for now: business endpoints, alerting rules, dashboards, and any changes to the OXP client or API themselves.
