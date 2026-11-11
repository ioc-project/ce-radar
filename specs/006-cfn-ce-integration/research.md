# Research: CFN Integration

## R1. gRPC server flavor
**Decision**: `grpc.aio` server started in the FastAPI lifespan.
**Rationale**: the app is asyncio; avoids the template's thread pool plus private event loop. No cognition-store call is needed in `Evaluate` for this version (decision is fixed), so the servicer is trivial and non-blocking.
**Alternatives**: sync `grpc.server` in a thread pool (template) — needs `run_until_complete` bridging for any async work.

## R2. Registration timing
**Decision**: register in `run()` before the app is created (`asyncio.run(register_ce(settings))`, bounded by `IOCCE_CFN_TIMEOUT_SECONDS`, default 10 s, per attempt) and pass the returned `CeIdentity` (`ce_id`, `cfn_id`) to `create_app`, which keeps it in `app.state.ce_identity`. If the first attempt fails, the lifespan starts a bounded background re-register loop (R9) that replaces `app.state.ce_identity` on success.
**Rationale**: the app needs the identifiers later, so they must exist when it is built. CFN's first health probe may land before the server listens; CFN is assumed to retry it (user decision), so no readiness handshake is needed. A hung CFN delays startup by at most the bound.
**Alternatives**: background task after startup (identity unavailable at build time, needs a readiness predicate); separate health thread as in the template (duplicates `/health`).

## R3. Health path
**Decision**: register `health_endpoint=/health` (user decision); no `/healthz` alias.
**Rationale**: reuses the existing endpoint; CFN only needs a 200.

## R4. HTTP client for CFN
**Decision**: `httpx.AsyncClient` with a total deadline of `IOCCE_CFN_TIMEOUT_SECONDS` (default 10 s) per registration attempt (POST and any PATCH together, enforced with `asyncio.timeout` as in the checker) and a fixed 5 s for MAS lookup; redirects not followed; no auth headers.
**Rationale**: `httpx` already a dependency; template used the same. Matches 004's no-redirect rule.

## R5. Notification route and body handling
**Decision**: FastAPI route reusing the callback's content-type check and capped body read; JSON object required; `event_type`, `mas_id`, `timestamp` read defensively and logged with `%r`.
**Rationale**: same safeguards and status codes as `/callback` (FR-007); the template's blanket 500 on any error is replaced by 4xx for client errors.

## R6. Template's MAS summary
**Decision**: port `format_mas_summary` as-is into `notification.py` (tested with fixtures); log the lookup only after the response is sent (background task) so a slow CFN cannot delay the ack.
**Rationale**: spec says answer success once the body is accepted; the template awaits the lookup before answering. Lookup tasks are kept in `app.state.notification_tasks` (a set, each task discards itself when done) so the lifespan can cancel them at shutdown.

## R7. Settings
**Decision**: `IOCCE_CFN_URL` (optional, validated like `oxp_api_base_url`), `IOCCE_GRPC_PORT` (50051), `IOCCE_CE_HOST` (`localhost`), `IOCCE_CE_NAME` (`ioc-ce-security-detections`, `min_length=1`), `IOCCE_CE_VERSION` (default from `importlib.metadata.version("ioc-ce-security-detections")`, fallback `0.0.0`, `min_length=1`), `IOCCE_EVALUATE_DECISION` (`allow`|`deny`), `IOCCE_CFN_TIMEOUT_SECONDS` (10, `gt=0`), `IOCCE_CFN_RETRY_INTERVAL_SECONDS` (30, `gt=0`), `IOCCE_CFN_RETRY_MAX_ATTEMPTS` (10, `ge=0`, 0 disables), `IOCCE_DEFAULT_CE_ID` (UUID, default `bbb8abd7-982b-4d07-908d-bc0204930d30`, used only when no CFN URL is set), `IOCCE_ENABLE_NOTIFICATIONS` (true), `IOCCE_NOTIFICATION_PATH` (`/notification`). `grpc_port` must differ from `port`; `notification_path` must not collide with reserved paths or the callback path. The CE type is not a setting: a module constant `CE_TYPE = "DETECTIVE"` is used for registration and `GetInfo`, so it cannot drift between the two.
**Rationale**: consistent prefix and validators; the template used unprefixed names, which this project does not.

## R8. Generated bindings
**Decision**: check generated files into `src/.../generated/` with a `--check` script and a contract test, as the template does.
**Rationale**: Docker build needs no protoc; drift is detected in CI.

## R9. Background re-registration and the effective CE id
**Decision**: when `cfn_url` is set and the first `register_ce` returned None, a lifespan-owned task `reregister_loop` calls `register_ce` every `cfn_retry_interval_seconds` up to `cfn_retry_max_attempts` times. On success it sets `app.state.ce_identity` (a new frozen `CeIdentity`, replaced whole) and stops; after the last failure it logs an error and stops. It is cancelled on shutdown through the lifespan `AsyncExitStack`. The checker receives a provider `ce_id: Callable[[], str | None]`, evaluated at each store write: the identity's `ce_id` if present; else `settings.default_ce_id` when `cfn_url` is unset; else None (write skipped, one warning).
**Rationale**: a single failed attempt must not silently disable output for the whole process lifetime (analysis X1). Reading the id at write time avoids restarting the checker. `default_ce_id` keeps standalone runs and tests writing output as before without pretending to be registered.
**Alternatives**: retry forever (unbounded, noisy); metric-only visibility (no recovery); fall back to `default_ce_id` while registration is pending (writes under an id CFN does not know).
