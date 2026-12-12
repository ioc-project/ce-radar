# Feature Specification: Optional enforcement proxy in the full-stack environment

**Feature Branch**: `feat/021-enforcement-proxy-stack`
**Created**: 2026-12-11
**Status**: Draft
**Input**: User description: "Add support to the current docker deployment brought up by `make stack-up` to add the enforcement-proxy as specified in ioc-project/enforcement-proxy (deployments/compose/enforcement-proxy-runtime/compose.yaml). The config can be vendored like other deployment files. Adding the enforcement-proxy should be optional in this repo. We do not need support for openshell, but using docker with envoy as the service mesh. An example of a supported setup would be the deployment in the ioc-project/enforcement-proxy repo accessed with `make demo name=noa adapter=envoy infra=docker build=true`, but adapted to this repo (no running the noa app, etc.)."

## Clarifications

### Session 2026-12-11

- Q: Can a default `identities.yaml` that matches the stack be provided? → A: Ship a stack-specific default with no placeholders (workspace `default`, a fixed placeholder `mas_id` of `ioc-ce`, no workloads; chosen on 2026-12-11 after upstream was found to reject an empty `mas_id`), and a generator (`make stack-proxy-identities`) that fills in real IDs from the MAS onboarded with `stack-mas-onboard`, with workloads taken from an explicit service-to-ID mapping, because the MAS declarations of this repository name no Compose service (decided 2026-12-11).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Start the stack with the enforcement proxy (Priority: P1)

A developer or presenter who wants to see enforcement next to detection opts in to the enforcement proxy and starts the stack with the command they already use. When the stack reports ready, the proxy's Envoy-based mediation components are running next to the platform, connected to the Cognition Fabric's enforcement endpoint of this same stack, and the proxy reports healthy.

**Why this priority**: This is the feature: the proxy running as part of the local stack, with no manual wiring.

**Independent Test**: Enable the proxy in the stack settings, run `make stack-up`, and check that the proxy services are running and healthy and that the platform and detector are unaffected.

**Acceptance Scenarios**:

1. **Given** the proxy is enabled and its prerequisites are in place, **When** the developer runs `make stack-up`, **Then** the proxy services start together with the stack and the command reports ready only after they are healthy.
2. **Given** the proxy is enabled, **When** the stack is up, **Then** the proxy is connected to this stack's Cognition Fabric without the developer typing an address.
3. **Given** the proxy is enabled and a prerequisite is missing (an image, a required setting, the identity file), **When** the developer runs `make stack-up`, **Then** the start fails before anything is started and names the missing item.

---

### User Story 2 - Leave the proxy out by default (Priority: P1)

A developer who does not care about enforcement runs `make stack-up` exactly as before. Nothing about the proxy is started, built, pulled or required: no extra settings, images, files or disk.

**Why this priority**: The proxy is optional; the existing flow must not regress or get heavier.

**Independent Test**: With a fresh settings file and no proxy settings, run `make stack-up` and `docker compose config`; the services, ports, volumes and start time are those of the stack before this feature.

**Acceptance Scenarios**:

1. **Given** a settings file without the proxy enabled, **When** the developer runs `make stack-up`, **Then** no proxy service is created, built or pulled and no proxy setting is required.
2. **Given** the proxy is disabled, **When** the stack configuration is rendered, **Then** it is identical to that of the stack before this feature.

---

### User Story 3 - Choose which workloads the proxy mediates (Priority: P2)

A developer gets an identity file that already matches this stack: the default has no placeholders and no workloads, so the proxy is not started and `stack-up` says why (upstream's runtime becomes active only with at least one enrolled workload). After onboarding a MAS with `make stack-mas-onboard`, one command (`make stack-proxy-identities`) rewrites the identity file with the MAS's real ID and the workloads the developer maps explicitly (`WORKLOADS="service=agent_id,..."`), and the proxy mediates exactly those. This repository ships no workload to mediate and does not run the example application of the proxy's own demo.

**Why this priority**: It makes the proxy useful for real systems, but the stack-with-proxy of Story 1 already delivers value without it.

**Independent Test**: Supply an identity file naming a workload and check that the proxy enrolls it; supply the unchanged template and check that nothing is enrolled and the message says why.

**Acceptance Scenarios**:

1. **Given** the proxy is enabled and a filled identity file, **When** the stack starts, **Then** the proxy enrolls the listed workloads and no others.
2. **Given** the proxy is enabled and the default identity file, **When** the stack starts, **Then** the proxy is not started, `stack-up` still succeeds, and it tells the developer to onboard a MAS and run `make stack-proxy-identities`.
3. **Given** a MAS onboarded in the management plane and a mapping of this stack's Compose services to that MAS's agent IDs, **When** the developer runs `make stack-proxy-identities`, **Then** `identities.yaml` holds the MAS's ID and those workloads, and a later `make stack-up` enrolls them.
4. **Given** no onboarded MAS, a mapped service that is not in this stack, or a mapped ID the MAS does not contain, **When** the command runs, **Then** it leaves the existing file untouched, exits non-zero and says why; it never writes empty or invented IDs.

---

### User Story 4 - Stop and clean up the proxy with the stack (Priority: P2)

`make stack-down` and `make stack-clean` stop the proxy together with everything else; `stack-down` keeps its state, `stack-clean` deletes it. Neither leaves running proxy containers behind.

**Why this priority**: A stack that cannot be stopped cleanly is unusable day to day.

**Independent Test**: Start with the proxy, run `stack-down`, then `stack-clean`; check no proxy container remains and that `stack-clean` removes the proxy's stored state.

**Acceptance Scenarios**:

1. **Given** a running stack with the proxy, **When** `make stack-down` runs, **Then** all proxy containers stop and its state is kept.
2. **Given** a stopped stack with proxy state, **When** `make stack-clean` runs, **Then** the proxy's stored state is deleted with the rest.

---

### User Story 5 - Know when the vendored proxy files fall behind (Priority: P3)

The proxy's deployment files are copied from the proxy's own repository, like the platform's. A maintainer (and the scheduled CI) is told when the copies differ from upstream, with the same checks that guard the platform files.

**Why this priority**: Keeps the vendored files trustworthy over time; not needed to use the stack.

**Independent Test**: Alter a vendored proxy file and check that the drift check fails naming it; restore it and check it passes.

**Acceptance Scenarios**:

1. **Given** a vendored proxy file that differs from upstream, **When** the drift check runs, **Then** it fails and names the file and how to update it.
2. **Given** the copies match upstream, **When** it runs, **Then** it passes.

---

### Edge Cases

- Docker Desktop on macOS and Linux Docker: both are supported; on macOS the controller's access to the Docker socket and the state volume must work.
- The proxy's required settings (enforcement endpoint, plaintext allowance, body size limit, audit capture limit, redaction patterns) are unset: the start fails fast naming each one.
- The enforcement endpoint of the platform is not reachable or not ready when the proxy starts: the proxy waits for it within a bounded time, then fails with a clear message instead of starting half-working.
- The proxy images are unavailable (not built, not pulled, no network): the start fails naming the image and how to obtain it.
- A port or container name collides with the existing stack: the start fails fast naming the port or name.
- The proxy is enabled after the stack already ran without it, and disabled again: the stack comes up and down correctly both ways with data kept.
- Credentials: none are committed; values the proxy needs stay in the git-ignored settings file.
- The OpenShell adapter is requested: it is rejected with a message that only Envoy on Docker is supported here.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The full-stack environment MUST offer the enforcement proxy as an opt-in part of `make stack-up`, with the Envoy adapter on Docker, and no other adapter or infrastructure.
- **FR-002**: With the proxy not enabled, the stack MUST behave and render exactly as before this feature, and require no proxy setting, image, file or tool.
- **FR-003**: The proxy's deployment files MUST be vendored verbatim from `ioc-project/enforcement-proxy`, listed with their source commit in a lock file, and changed only by re-copying from upstream.
- **FR-004**: The developer-edited proxy settings MUST live in one git-ignored settings file of their own (`.env.proxy`, created from a committed template whose proxy block is upstream's template), not in the platform's `.env`, whose every key reaches every platform service; `make stack-setup` MUST list what the developer must fill in. The template sets this stack's enforcement address, plaintext allowance and image policy after the upstream block.
- **FR-005**: The proxy MUST be connected to this stack's Cognition Fabric enforcement endpoint by default, with the address derived from the stack and not typed by the developer.
- **FR-006**: Image acquisition for the proxy MUST be a setting with the same two policies as upstream (use pre-acquired images, or pull published ones); the stack MUST NOT build the proxy images, and MUST NOT silently pull proxy images outside the chosen policy. The one exception is the third-party Envoy image, which upstream's launcher pulls when it is absent; the stack documents this and does not suppress it.
- **FR-015**: The proxy MUST be started, stopped and cleaned through upstream's launcher script, vendored verbatim with the other proxy files (with any file it needs from upstream), not through a reimplementation.
- **FR-007**: Which workloads the proxy mediates MUST come only from the identity file; the repository MUST NOT include committed canonical IDs, an example application, or the OpenShell components.
- **FR-016**: `make stack-setup` MUST create a git-ignored `identities.yaml` from a committed stack-specific default (workspace `default`, `mas_id: ioc-ce`, no workloads, no `REPLACE_*` placeholders) that the proxy accepts as valid; with no workload listed the proxy is not started.
- **FR-017**: `make stack-proxy-identities` MUST regenerate `identities.yaml` from the MAS onboarded in the management plane, taking the MAS ID from the management plane, accepting workloads only from the explicit mapping `WORKLOADS="service=agent_id[,service=mcp:server_id...]"` (MAS declarations name no Compose service), and only for services of this stack and IDs the MAS contains; it MUST NOT overwrite a hand-edited file without `FORCE=1`, and MUST fail with a reason when no usable MAS exists.
- **FR-008**: The start MUST validate the proxy's prerequisites (settings, images, identity file, Docker access, free ports) before starting anything, and fail naming each missing item.
- **FR-009**: `make stack-up` MUST report ready only after the proxy services are healthy when the proxy is enabled.
- **FR-010**: `make stack-down` and `make stack-clean` MUST stop the proxy with the stack, keeping or deleting its state respectively, and leave no proxy container running.
- **FR-011**: The existing drift checks (`check-compose-drift.sh`, its self-test, `make ci`, the scheduled workflow) MUST cover the vendored proxy files, and the license-header, old-name and lint checks MUST skip them.
- **FR-012**: The smoke tests (`scripts/bash/test-stack.sh`) MUST cover the disabled and enabled configurations at configuration level, without needing the stack running.
- **FR-013**: The documentation (the stack guide and the configuration reference) MUST describe how to enable the proxy, supply identities, choose the image policy, and what is and is not supported.
- **FR-014**: The proxy MUST NOT receive or log event `input`/`output`, evaluation or notification content, and no credential may be committed or baked into an image.

### Key Entities

- **Enforcement proxy runtime**: The set of services (controller, Envoy mediation, helper installers) that mediate traffic of enrolled workloads and report audit to the Cognition Fabric.
- **Identity file**: The list (default, generated or hand-edited) of workloads (agents, tool servers) and their canonical identifiers that the proxy is allowed to mediate.
- **Proxy settings**: The proxy block of the stack's settings file: enable switch, image policy, enforcement endpoint behaviour, size and audit limits.
- **Vendored proxy files**: Copies of upstream deployment files, recorded in a lock file with their source commit.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: With the proxy disabled, the rendered stack configuration is byte-identical to that before this feature, and `make stack-up` start time is unchanged within normal variation.
- **SC-002**: With the proxy enabled and prerequisites in place, a developer reaches a ready stack with healthy proxy services using only `make stack-setup`, filling in the listed values, and `make stack-up`: no other command and no hand-edited vendored file.
- **SC-003**: 100% of missing prerequisites in the enabled configuration (each required setting, image, identity file, free port) are reported by name before any container starts.
- **SC-004**: After `make stack-down`, zero proxy containers remain running; after `make stack-clean`, zero proxy volumes remain.
- **SC-005**: A change to any vendored proxy file is detected by the drift check in 100% of runs, naming the file.
- **SC-006**: A newcomer can enable the proxy by following the documentation alone, without asking the maintainers, in under 15 minutes (excluding image build or download time).

## Assumptions

- Only the Envoy adapter on Docker is in scope; Kubernetes and OpenShell are not.
- The proxy mediates workloads that run as containers of the same Docker daemon and are listed in the developer's identity file. `mad_attack_env` runs from the host, outside Docker, and is not mediated by this feature.
- The proxy talks to this stack's Cognition Fabric (CFN) enforcement endpoint over the stack's internal network; whether plaintext is allowed there follows from how the platform serves it and is a setting.
- `RUNTIME_IMAGES=local` and `pull` keep the meaning they have upstream; the vendored Compose file refers to images by name (a build recipe in the upstream repository is not reachable from this repository), so pre-acquired images are produced beforehand, outside this repository, from an upstream checkout.
- Docker Compose 2.24+ and the other tools the stack already requires; the proxy's controller needs access to the Docker socket, as upstream.
- The proxy's own project documentation and tests are upstream's; this feature tests only the integration into this stack.
- Decided (image source): the stack only uses pre-built or published images, chosen by the image policy setting. It never builds the proxy images; building them from an upstream checkout is a step the developer does outside this repository.
- Decided (start mechanism): when the proxy is enabled, `make stack-up` starts it through upstream's launcher script, which is vendored with the other proxy files and listed in the lock file; the launcher is pointed at this stack's Compose context. `stack-down` and `stack-clean` use the same launcher to retire it.
- The default `mas_id` is a placeholder the management plane does not know. Upstream validates identities by shape only; if CFN rejects audit for an unknown MAS while nothing is enrolled, this is visible in the proxy's logs and does not affect the stack.
- Found at the first live run (2026-12-11): with `workloads: []` upstream's controller reports the installation Retired and never Active, so launching it would wait out `RUNTIME_WAIT_TIMEOUT` and fail. The stack therefore starts the launcher only when the identity file lists a workload, and retires an earlier enrollment when it lists none.
