# Research: Event Exporter Callback and Container Packaging

No `NEEDS CLARIFICATION` items remained in the Technical Context. These are the design decisions the plan depends on.

## R1. Schema validation library

- **Decision**: `jsonschema` with `Draft202012Validator`, a `FormatChecker` (date-time via `rfc3339-validator`), compiled once at startup.
- **Rationale**: The schema declares `$schema` 2020-12 and uses `allOf`, `oneOf`, `if/then/else`, `$ref` into `$defs`, and `format: date-time`. `jsonschema` supports all of these and is already a dev dependency. Format checks are off by default, so the checker must be passed explicitly or invalid timestamps would pass (spec edge case).
- **Alternatives**: Hand-written pydantic models (duplicates the schema and drifts when the submodule updates, against FR-003). `fastjsonschema` (faster, but lacks 2020-12 and `if/then/else` coverage guarantees).

## R2. Error messages must not echo submitted values

- **Decision**: Build each error from `error.validator` (the keyword), the JSON pointer path, and schema-side values only (for example the missing property name from `required`, or the allowed enum from the schema). Never use `error.message` or `error.instance`, because `jsonschema` messages embed the offending value, which for `input`/`output` or ids may be sensitive. For `oneOf`/`allOf` failures use `best_match` to pick the deepest relevant error, and cap the list at 10 entries.
- **Rationale**: Satisfies FR-006 (name the failing part) together with FR-010 and SC-008 (no free-form content in logs, and none reflected back).
- **Alternatives**: Return `error.message` (leaks values). Return only "invalid" (fails SC-002).

## R3. Reading the body and the status codes

- **Decision**: An async handler on a plain `Request` (no pydantic body model) that: checks content type (`application/json` or `+json`, optional charset) → `415`; refuses early on a declared `Content-Length` over the cap and otherwise counts streamed bytes → `413`; parses JSON → `400` (not JSON, empty, or not an object); validates → `422`; success → `200 {"status":"accepted"}`. Method mismatch returns Starlette's `405` with `Allow: POST`.
- **Rationale**: A pydantic body would produce FastAPI's own `422` shapes and would read an unbounded body first. Handling it ourselves keeps the status mapping to the spec and enforces the cap while streaming. The exporter ignores the response body (spec assumption).
- **Alternatives**: Middleware for the size limit (more moving parts for one route). A reverse proxy limit (not available when run standalone).

## R4. Validation cost and the event loop

- **Decision**: Validate inline in the async handler.
- **Rationale**: Typical events are small. Validation of a 1 MiB worst case is in the tens of milliseconds, well within SC-004 at 100 events/s, and a thread hop would add complexity. A burst test in the plan's integration tests enforces SC-004. If it fails, move validation to `asyncio.to_thread` (a one-line change).

## R5. Metrics

- **Decision**: Add `callback_events_total{type}` (counted only after a body validates, so `type` is one of the schema's enum values) and `callback_rejected_total{reason}` with a fixed `reason` set: `unsupported_media_type`, `payload_too_large`, `invalid_json`, `schema_violation`. Both are on the existing dedicated registry.
- **Rationale**: Bounded cardinality (FR-011, SC-006). Using the validated `type` as a label avoids attacker-controlled label values. Wrong-method requests are rejected by the framework before the handler and are not counted. This is acceptable because spec scenario US2-6 concerns malformed bodies.
- **Alternatives**: Labelling by raw `type` before validation (unbounded cardinality).

## R6. Logging

- **Decision**: One INFO line per accepted event with `type`, `session.id`, `source.service_name`, formatted with `%r` so control characters are escaped. Rejections log the reason and error paths, never values.
- **Rationale**: FR-010 plus protection against log injection from client-supplied ids.

## R7. Where the schema lives at runtime

- **Decision**: New setting `IOCCE_EVENT_SCHEMA_PATH`. The default is the submodule path relative to the app directory (`../ioc-scaling-oxp/event-exporter/internal/otlp/realtime-client-event.schema.json`), which fits the README's run-from-app-directory flow. The Dockerfile sets it to `/app/schema/realtime-client-event.schema.json`. Startup loads and compiles it. Any failure (missing, unreadable, not JSON, invalid schema) exits with code 2 and a message naming the setting and problem, never schema content (FR-017).
- **Rationale**: FR-003 and the assumption that the schema is read from the submodule so updates are picked up. The image copies the file at build time, so updating the submodule requires a rebuild, which is documented.
- **Alternatives**: Copy the schema into this repo (drifts). Fetch at startup (adds a network dependency).

## R8. Dockerfile design

- **Decision**: Follow the analytics API's pattern: `python:3.13-slim-trixie` builder and runner, `uv==0.5.26` pinned, `UV_PROJECT_ENVIRONMENT=/app`, dependency layer first (`pyproject.toml` + `uv.lock`, `uv sync --frozen --no-dev --no-install-project`), then source and `uv sync --frozen --no-dev --no-editable`. The runner copies `/app` with `--chown`, creates and uses a non-root `user`, `EXPOSE 8080`, and uses an exec-form `CMD ["/app/bin/ioc-ce-security-detections"]` so SIGTERM reaches uvicorn (clean shutdown, US5-3). The build context is the repository root so `COPY` can reach both the app and the schema. A missing submodule makes that `COPY` fail naming the missing file (spec edge case).
- **Deliberate differences**: No Artifactory secrets or `--no-sources` (public dependencies only). No workspace root files. A `Dockerfile.dockerignore` with an allow-list (`*` then `!` for the few needed paths) keeps `.env`, `.venv`, tests, `.git` and the other submodules out of the context, which supports FR-021.
- **Alternatives**: Context set to the app folder only (cannot reach the schema). Build-time `ADD` of the schema from a URL (network dependency, drifts).

## R9. Compose design

- **Decision**: `ioc-ce-security-detections/docker-compose.yml` with `build.context: ..` and `dockerfile: ioc-ce-security-detections/Dockerfile`. One service. All `IOCCE_*` settings are passed via `environment:` using `${VAR:-default}` interpolation, so values come from the shell or an uncommitted `.env` in the project folder. `IOCCE_OXP_API_BASE_URL` uses `${...:?message}` so a missing value fails fast with a clear error. Ports publish `${IOCCE_PORT:-8080}:${IOCCE_PORT:-8080}`. `extra_hosts: host.docker.internal:host-gateway` lets the container reach an OXP API on the host on Linux as well as macOS. Health check calls `/health` using the image's own Python (no curl in the slim image). `restart: unless-stopped`, `cap_drop: [ALL]`, `security_opt: [no-new-privileges:true]`.
- **Health check timings**: interval 15 s, timeout 5 s, retries 3, start_period 10 s. That gives healthy within about 25 s and unhealthy within about 60 s, inside SC-012.
- **Port note**: The exporter's shipped config posts to `http://localhost:9100/callback`. Run with `IOCCE_PORT=9100` to match it without changing the exporter (SC-007).
- **Alternatives**: `env_file:` (would copy the whole file into the container and fails if absent). A read-only root filesystem was considered and deferred: it adds risk for little value here. Revisit if the smoke test shows nothing writes outside `/tmp`.

## R10. Testing the container

- **Decision**: A smoke script (`ioc-ce-security-detections/scripts/smoke-container.sh`) builds via compose, waits for healthy, GETs `/health` and `/metrics`, POSTs a valid and an invalid event, asserts the process user is not root, and asserts the schema file exists in the image. It is run manually and in CI where Docker is available. Unit and contract tests need no Docker.
