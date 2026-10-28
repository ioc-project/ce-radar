# Contract: Local settings and exporter rules

## Root `.env.example` (committed template)

No secrets. Every value is a local-development default.

| Key | Value | Used by |
|-----|-------|---------|
| `IOCCE_PORT` | `9100` | CE listen and publish port; must match the exporter rules |
| `IOCCE_OXP_API_BASE_URL` | `http://host.docker.internal:8081` | CE health check target (claris-api) |
| `IOCCE_CHECK_INTERVAL_SECONDS` | `30` | CE |
| `CLICKHOUSE_HOST` | `host.docker.internal` | exporter, claris-api, workers |
| `CLICKHOUSE_PORT` | `8123` | same |
| `CLICKHOUSE_USERNAME` / `CLICKHOUSE_PASSWORD` | `admin` / `admin` (marked `# legit:ignore`, matches `deploy/`) | same |
| `CLICKHOUSE_DATABASE` | `default` | same; matches the collector's database |
| `MLFLOW_HOST` / `MLFLOW_PORT` | `localhost` / `5000` | placeholders; silence OXP compose warnings |

`EVENT_EXPORTER_CONFIG_FILE` is not in this file. `stack.sh` exports it as the absolute path of `deploy/event-exporter-rules.yaml`, because Compose resolves relative paths in an included file against that file's own directory.

## Credentials the developer supplies

| File | Keys |
|------|------|
| `ioc-scaling-oxp/.env` | `OPENAI_API_KEY`, `AI_GATEWAY_API_KEY` (same gateway key for both), `AI_GATEWAY_BASE_URL`, `LLM_BASE_MODEL_URL_MCE`, `LLM_MODEL_NAME` |
| `oxp-sample-apps/noa-trip-planner-a2a/.env` | `AI_GATEWAY_API_KEY`, `AI_GATEWAY_BASE_URL`, `NOA_LLM_MODEL` |

`stack-up` treats an empty value or the template placeholder (`your-api-key-here`, `https://your-ai-gateway-url.com/v1`) as unset.

## `deploy/event-exporter-rules.yaml`

```yaml
rules:
  - rule: 'type startsWith "tool."'
    callback_url: "http://host.docker.internal:9100/callback"
  - rule: 'type startsWith "llm."'
    callback_url: "http://host.docker.internal:9100/callback"
  - rule: 'data.protocol == "mcp"'
    callback_url: "http://host.docker.internal:9100/callback"
  - rule: 'data.edge.kind == "agent_handoff" && data.edge.source_agent != data.edge.target_agent'
    callback_url: "http://host.docker.internal:9100/callback"
```

Contract tests: the file parses as YAML; every `callback_url` host and port equal the CE publish address; the callback path equals `IOCCE_CALLBACK_PATH` (`/callback`).

## CE callback (unchanged, for reference)

`POST http://localhost:9100/callback` accepts the normalized event JSON validated against `ioc-scaling-oxp/event-exporter/internal/otlp/realtime-client-event.schema.json`; body cap 1 MiB. Defined in `specs/002-event-exporter-callback/`.
