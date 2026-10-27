# Feature Specification: Event Exporter Callback Endpoint

**Feature Branch**: `feat/002-event-exporter-callback`  
**Created**: 2026-10-14  
**Status**: Draft  
**Input**: User description: "add an endpoint for the oxp-event-exporter callback. The endpoint should support a POST action and the schema for the BODY in JSON is in the file `ioc-scaling-oxp/event-exporter/internal/otlp/realtime-client-event.schema.json` . All of the endpoints (including metrics and health) should be reachable over HTTP, i.e., they do not require HTTPS."
**Added input (2026-10-23)**: "using the file `ioc-scaling-oxp/ioc-analytics-api/api/Dockerfile` as an example, create a Dockerfile for the `ioc-ce-security-detections` app to run. Also add a docker-compose config file to build and run the image. Also add a POST endpoint to the app that accepts JSON in the body according to the following schema in `ioc-scaling-oxp/event-exporter/internal/otlp/realtime-client-event.schema.json`." (The POST endpoint is already covered by User Stories 1-4; this input adds User Story 5.)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Receive Realtime Events from the Event Exporter (Priority: P1)

The OXP event exporter evaluates notification rules against incoming telemetry and, on a match, sends a normalized realtime client event to a configured callback URL. The service provides that callback endpoint. When the exporter sends an event, the service accepts it, confirms it is well formed, and acknowledges receipt so the exporter knows delivery succeeded.

**Why this priority**: Receiving events is the whole purpose of the callback. Without it the exporter's notifications have nowhere to go, and nothing else in this feature has value.

**Independent Test**: Send a valid example event of each supported type to the callback endpoint with a POST and confirm each is acknowledged with a success response.

**Acceptance Scenarios**:

1. **Given** the service is running, **When** the exporter POSTs a JSON body that conforms to the realtime client event schema, **Then** the service responds with a success status.
2. **Given** a conforming event of each supported type (session, agent node, topology edge, LLM call, tool call, A2A/SLIM/MCP message events, and the A2A agent card and MCP tools definition events), **When** it is POSTed, **Then** every type is accepted.
3. **Given** a conforming event, **When** it is received, **Then** the receipt is recorded in logs and metrics with the event type, so operators can see what has arrived.
4. **Given** the exporter's rules point at the service's callback URL, **When** a rule matches, **Then** the exporter's delivery is acknowledged without any change to the exporter's behavior.

---

### User Story 2 - Reject Malformed Events Clearly (Priority: P1)

A callback sender, or an operator testing by hand, sends something that does not match the schema. The service refuses it with a clear, specific error, and does not treat it as a received event.

**Why this priority**: Validation against the published schema is the contract between the exporter and this service. Silently accepting bad data would hide integration bugs.

**Independent Test**: POST bodies that are invalid in different ways (not JSON, missing required fields, an unknown event type, wrong field types, extra fields) and confirm each is rejected with an error that says what was wrong.

**Acceptance Scenarios**:

1. **Given** a body that is not valid JSON, **When** it is POSTed, **Then** the service rejects it with a client-error response.
2. **Given** a body missing a required field (for example the session id or event type), **When** it is POSTed, **Then** the service rejects it and the error names the missing field.
3. **Given** a body whose event type is not one of the schema's recognized types, **When** it is POSTed, **Then** the service rejects it.
4. **Given** a body whose event data does not match the shape for its type (for example a tool event with no tool name), **When** it is POSTed, **Then** the service rejects it.
5. **Given** a body with fields the schema does not allow, **When** it is POSTed, **Then** the service rejects it.
6. **Given** a rejected body, **When** the rejection is processed, **Then** it is counted in metrics as a rejected delivery and is not counted as a received event.

---

### User Story 3 - Reachable over Plain HTTP (Priority: P1)

An operator deploys the service alongside the exporter and monitoring tooling inside a trusted network. All endpoints (callback, health, and metrics) are reachable over plain HTTP, with no TLS certificates to provision.

**Why this priority**: The exporter's callback URLs are plain HTTP, and probes and metrics scrapers expect the same. Without it, the callback cannot be reached by the exporter as currently configured.

**Independent Test**: With no certificates or TLS settings configured, request the health, metrics, and callback endpoints using HTTP URLs. All respond normally.

**Acceptance Scenarios**:

1. **Given** the service is running with no TLS configuration, **When** the health, metrics, or callback endpoint is requested over HTTP, **Then** each responds normally.
2. **Given** a request is made over HTTP, **When** the service handles it, **Then** it is not redirected to HTTPS and is not refused for lacking encryption.

---

### User Story 4 - Method and Size Safeguards (Priority: P2)

The callback endpoint only does what the exporter needs. Other request styles and unreasonably large bodies are refused so that the endpoint cannot be misused or overwhelmed by accident.

**Why this priority**: These are hardening measures that matter once the endpoint is deployed, but the endpoint is usable without them in early testing.

**Independent Test**: Send GET, PUT, and DELETE requests, a request with a non-JSON content type, and an oversized body to the callback endpoint, and confirm each is refused with an appropriate error.

**Acceptance Scenarios**:

1. **Given** the callback endpoint, **When** a request uses a method other than POST, **Then** it is refused with a "method not allowed" response that lists POST as the allowed method.
2. **Given** the callback endpoint, **When** the request body is larger than the configured limit, **Then** it is refused with a "payload too large" response.
3. **Given** the callback endpoint, **When** the request does not declare a JSON content type, **Then** it is refused with an "unsupported media type" response.

---

### User Story 5 - Run the Service as a Container (Priority: P2)

An operator or developer wants to build and start the whole service, including the callback endpoint, with one command and no local Python setup. The service is packaged as a container image, modeled on how the analytics API in the OXP repository is packaged, and a compose configuration builds and runs that image with the settings an operator needs.

**Why this priority**: The callback is only useful when deployed next to the exporter, and the exporter's own deployment is container-based. The service works without packaging, so this follows the endpoint stories.

**Independent Test**: From a fresh checkout with submodules, run the compose configuration with only the OXP API address supplied. Then request the health and metrics endpoints and POST a valid event to the callback, all over HTTP on the published port.

**Acceptance Scenarios**:

1. **Given** a fresh checkout and the OXP API address set, **When** the operator runs the compose build-and-run command, **Then** the image builds and the service starts with health, metrics, and callback reachable from the host.
2. **Given** the service is running in its container, **When** a valid event is POSTed to the callback from the host, **Then** it is accepted exactly as when the service runs outside a container, which shows the event schema is available inside the image.
3. **Given** the container is running, **When** the operator stops it, **Then** in-flight requests finish and it exits cleanly.
4. **Given** the container is running, **When** its process is inspected, **Then** it does not run as the administrative user.
5. **Given** the compose configuration, **When** the operator changes a service setting (such as the OXP API address, port, or maximum body size) through the environment or an env file, **Then** the container uses it without rebuilding the image.
6. **Given** the OXP API address is missing or invalid, **When** the container starts, **Then** it exits with the same configuration error as outside a container, naming the setting and not its value.

---

### Edge Cases

- The exporter sends the same event more than once (it has no retry, but a sender might): each delivery is acknowledged. De-duplication is not attempted.
- Events arrive out of order within a session: they are accepted as received. The sequence number is validated as a field but ordering is not enforced.
- Many events arrive at once, such as a burst after a large trace: each is handled independently and the service stays responsive on health and metrics.
- The body is empty: it is rejected as invalid.
- The body is valid JSON but not an object (for example an array or a string): it is rejected.
- Event input and output payloads are free-form and may be large or contain sensitive text: they are accepted per the schema but their content is not written to logs.
- Timestamps that are not valid date-times, or trace and span ids that are not the required hex format: these are rejected.
- The service is shutting down while a delivery is in flight: in-flight requests are allowed to finish.
- The callback endpoint is hit while the OXP status check is failing: event receipt is unaffected, since the two features are independent.
- The event schema submodule is not checked out when the image is built: the build fails with a message that names the missing schema, rather than producing an image that cannot start.
- The OXP API runs on the host machine rather than in a container: the compose configuration lets the service reach it using an address the operator can set.
- The published host port is already in use: the compose start fails and reports the conflict. The service's own port setting is unaffected.
- Real credentials or secrets are never baked into the image or committed in the compose configuration.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The service MUST expose a callback endpoint that accepts POST requests carrying a JSON body.
- **FR-002**: The callback endpoint MUST be available at the path `/callback`, matching the callback URLs used by the event exporter's shipped configuration.
- **FR-003**: The service MUST validate every incoming body against the realtime client event schema in `ioc-scaling-oxp/event-exporter/internal/otlp/realtime-client-event.schema.json`, which is the single source of truth for the body's shape.
- **FR-004**: The service MUST accept all event types that the schema defines and MUST reject any that it does not.
- **FR-005**: For a conforming event, the service MUST respond with a success status promptly, so the exporter does not treat delivery as failed.
- **FR-006**: For a non-conforming event, the service MUST respond with a client-error status and a message that identifies which part of the body failed validation.
- **FR-007**: The service MUST refuse any method other than POST on the callback endpoint with a "method not allowed" response indicating POST is allowed.
- **FR-008**: The service MUST refuse request bodies over a configurable maximum size, with a default of 1 MiB.
- **FR-009**: The service MUST refuse requests that do not declare a JSON content type.
- **FR-010**: The service MUST record each received event with its type, session id, and source service name in logs, without logging the event's free-form input and output content.
- **FR-011**: The service MUST add received events and rejected deliveries to the metrics endpoint, counted separately and broken down by event type for received events. Requests refused for using a method other than POST are not counted as rejected deliveries.
- **FR-012**: The callback, health, and metrics endpoints MUST all be reachable over plain HTTP without TLS configuration.
- **FR-013**: The service MUST NOT redirect HTTP requests to HTTPS or require HTTPS for any endpoint.
- **FR-014**: The service MUST keep the callback path, health, and metrics endpoints independent: a problem with one MUST NOT make the others unavailable.
- **FR-015**: Processing a received event MUST NOT include any outbound call to OXP or the exporter, and handling the event MUST NOT depend on OXP being reachable.
- **FR-016**: The schema location, the maximum body size, and the callback path default MUST be configurable through the service's configuration, alongside its other settings.
- **FR-017**: If the schema file cannot be loaded or is invalid at startup, the service MUST refuse to start with a message identifying the problem.

- **FR-018**: The repository MUST provide a container image definition for the service, modeled on the analytics API's image definition in `ioc-scaling-oxp/ioc-analytics-api/api/Dockerfile`.
- **FR-019**: The image MUST contain the event schema that FR-003 requires, so the callback validates events identically inside and outside a container.
- **FR-020**: The image MUST run the service as a non-administrative user, listen on the service's configured port, and start the service with no extra arguments.
- **FR-021**: The image MUST NOT contain credentials, `.env` files, test code, or development-only dependencies.
- **FR-022**: The repository MUST provide a compose configuration that builds the image and runs the service, publishing the service port to the host.
- **FR-023**: The compose configuration MUST pass all of the service's settings through the environment, with the OXP API address supplied by the operator and the other settings defaulting to the service's own defaults.
- **FR-024**: The compose configuration MUST let the container reach an OXP API running on the host machine.
- **FR-025**: The compose configuration MUST define a container health check that uses the service's health endpoint, and MUST restart the service if it exits unexpectedly.

### Key Entities

- **Realtime Client Event**: A normalized event sent by the exporter after a notification rule matches. It has an envelope (event type, time of the source event, session id and sequence number, source service name and version, correlation ids such as trace, span, call, message and fork ids) and a type-specific data section. Supported types are session started/completed, node started/completed, edge updated, LLM started/completed, tool started/completed, A2A/SLIM/MCP message sent/received (and completed, where the schema defines it), and the definition events (A2A agent card, MCP tools discovered/published).
- **Delivery Outcome**: The result of one POST to the callback: accepted, or rejected with a reason. It is reflected in the response, logs, and metrics.
- **Event Schema**: The published contract for the event body, owned by the event exporter and consumed unchanged by this service.
- **Service Image**: The packaged, runnable form of the service, containing the service, its dependencies, and the event schema.
- **Compose Configuration**: The operator-facing definition that builds the image and runs it with its settings and published port.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of valid sample events covering every supported event type are acknowledged with a success response.
- **SC-002**: 100% of a test set of malformed bodies, with at least one case for each kind of schema violation, are rejected with an error that names the problem.
- **SC-003**: A delivery from the exporter is acknowledged in under 1 second under normal load.
- **SC-004**: The service handles a sustained rate of at least 100 events per second without health and metrics responses slowing beyond 1 second.
- **SC-005**: All three endpoints work over plain HTTP in a fresh deployment, with no certificate or encryption setup.
- **SC-006**: An operator can see how many events were received and rejected, by event type, from the metrics endpoint alone, with no log searching.
- **SC-007**: With the service listening on port 9100 (the callback port in the exporter's shipped configuration), the exporter delivers events end to end with no changes to the exporter.
- **SC-008**: No event input or output content appears in service logs in 100% of tested deliveries.
- **SC-009**: From a fresh checkout, an operator can go from one build-and-run command to a working health response in under 5 minutes, excluding the first download of base images.
- **SC-010**: The sample events accepted in SC-001 are also accepted by the containerized service, with identical results.
- **SC-011**: A scan of the built image finds 0 credentials, `.env` files, or test files.
- **SC-012**: The container reports healthy within 1 minute of starting, and reports unhealthy within 3 minutes if the service stops responding.

## Assumptions

- This feature extends the service from `001-oxp-health-monitor`. It adds the callback endpoint next to the existing health and metrics endpoints, and is built on the same service, which now lives in `ioc-ce-security-detections/` (renamed from `oxp-health-monitor/`).
- For now, "handling" an event means validating it, acknowledging it, and recording it in logs and metrics. Storing events, forwarding them, raising alerts, or acting on them in any way is out of scope for this feature.
- The exporter's callbacks use plain HTTP POST and do not retry failed deliveries (events that fail are logged on its side and not replayed). The service is therefore expected to acknowledge quickly and not rely on re-delivery.
- The exporter does not send authentication credentials today, and none is required. The service is expected to be deployed on a trusted internal network, as the HTTP-only requirement implies. Adding authentication is out of scope.
- The path `/callback` is used because the exporter's shipped configuration and its development receiver use it.
- A "success" response means the exporter's convention of HTTP 200 OK; the exporter does not read or depend on the response body.
- The schema file is read from the exporter's source tree (the submodule) rather than copied, so that a change to the schema is picked up when the submodule is updated.
- The default maximum body size of 1 MiB is a reasonable limit for single events. It is configurable if real events are larger.
- The analytics API's image definition is a pattern to follow, not a file to copy. Its private package index credentials are not needed by this service, which only uses public dependencies, so its build secrets are omitted unless the service gains private dependencies.
- The service's image must be built from the repository root, because the event schema lives in the exporter submodule outside the service's own folder. Submodules must be checked out before building.
- The image and compose configuration live with the service in `ioc-ce-security-detections/`, with the compose configuration building from the repository root.
- The compose configuration runs only this service. It does not start OXP, the exporter, or any monitoring stack. Pointing the exporter at the container is an operator step outside this feature.
- The service port defaults to the service's own default (8080) and is published on the same port number on the host.
- The OXP API address is the only required setting. Operators supply it through the environment or an env file that is not committed.
- Out of scope: publishing the image to a registry, orchestrator manifests (such as Kubernetes), multi-instance deployment, image signing, and serving HTTPS or terminating TLS.
- The exporter's shipped configuration posts to port 9100, while the service's own default is 8080. Operators align them by setting the service port to 9100; the exporter is never changed.
- Status codes: 200 accepted; 400 body empty, not JSON, or not an object; 413 body too large; 415 non-JSON content type; 422 schema violation; 405 wrong method.
- Out of scope: serving HTTPS or terminating TLS, request signing, rate limiting, de-duplication, ordering guarantees, and changes to the event exporter or its schema.
