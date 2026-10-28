# Container Contract

## Image

| Aspect | Contract |
|--------|----------|
| Build context | Repository root, submodules checked out |
| Dockerfile | `ioc-ce-security-detections/Dockerfile` (modeled on `ioc-scaling-oxp/ioc-analytics-api/api/Dockerfile`) |
| Base | `python:3.13-slim-trixie`, separate builder and runner stages |
| User | Non-root (`user`) |
| Port | `EXPOSE 8080` (the default `IOCCE_PORT`) |
| Entry | Exec-form `CMD ["/app/bin/ioc-ce-security-detections"]`, no arguments |
| Schema | `/app/schema/realtime-client-event.schema.json`, with `IOCCE_EVENT_SCHEMA_PATH` set to it |
| Must not contain | `.env` files, credentials, `tests/`, dev dependencies, `.git`, other submodules |
| Build secrets | None |

## Compose

| Aspect | Contract |
|--------|----------|
| File | `ioc-ce-security-detections/docker-compose.yml` |
| Command | `docker compose up --build` from `ioc-ce-security-detections/` |
| Required input | `IOCCE_OXP_API_BASE_URL` (shell or uncommitted `.env`); compose fails fast with a message when it is unset |
| Optional input | `IOCCE_OXP_VERIFY_TLS`, `IOCCE_CHECK_INTERVAL_SECONDS`, `IOCCE_CHECK_TIMEOUT_SECONDS`, `IOCCE_HOST`, `IOCCE_PORT`, `IOCCE_CALLBACK_PATH`, `IOCCE_MAX_BODY_BYTES`, `IOCCE_LOG_LEVEL` (defaults match the service) |
| Published port | `${IOCCE_PORT:-8080}` on the host, same number inside |
| Host access | `host.docker.internal` resolves to the host (`host-gateway`) |
| Health check | `GET /health` on the container's port using the image's Python; interval 15 s, timeout 5 s, retries 3, start period 10 s |
| Restart | `unless-stopped` |
| Hardening | `cap_drop: [ALL]`, `no-new-privileges` |
| Scope | Runs this service only |
