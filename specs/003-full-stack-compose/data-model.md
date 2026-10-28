# Data Model: Full-Stack Local Environment

This feature stores no records of its own. The entities below describe the configuration objects it defines and the state it owns.

## Stack

The set of services started together by the root `docker-compose.yml`.

| Group | Services | Source | Published host ports |
|-------|----------|--------|----------------------|
| Sample app | `noa-trip-planner` | `extends` from `oxp-sample-apps/noa-trip-planner/docker-compose.yml` | 8000 |
| Telemetry | `otel-collector`, `clickhouse-server` | `include` of `deploy/docker-compose.overlay.yml` + `deploy/docker-compose.volumes.yml` | 4317, 4318; 8123, 9000 |
| OXP platform | `claris-api`, `event-exporter`, `rabbitmq`, `redis`, `neo4j`, `norm`, `embedding`, `mce`, `grouping`, `analysis`, `hierarchical-grouping`, `decision-block`, `stateful-eval` | `include` of `ioc-scaling-oxp/docker-compose.yml` + `deploy/docker-compose.neo4j-volumes.yml` | 8081, 4417, 5672 and 15672, 6379, 7474 and 7687 |
| CE | `ioc-ce-security-detections` | `include` of `ioc-ce-security-detections/docker-compose.yml` | 9100 |

Compose project name: `ioc-governance-security-detections-ce` (root `name:`); included files keep their own project names for their resources.

**Rules**: Each host port is published by exactly one service (checked by the port pre-check). No service is defined twice.

## Local settings

| File | Created from | Required values (blank or placeholder = missing) |
|------|--------------|--------------------------------------------------|
| `.env` | `.env.example` (committed) | none secret; holds wiring values: `IOCCE_PORT`, `IOCCE_OXP_API_BASE_URL`, `CLICKHOUSE_*`, `MLFLOW_HOST`, `MLFLOW_PORT` |
| `ioc-scaling-oxp/.env` | `ioc-scaling-oxp/.env.template` | `OPENAI_API_KEY`, `AI_GATEWAY_API_KEY`, `AI_GATEWAY_BASE_URL` |
| `oxp-sample-apps/noa-trip-planner/.env` | `oxp-sample-apps/noa-trip-planner/.env.example` | `AI_GATEWAY_API_KEY`, `AI_GATEWAY_BASE_URL` |

**State transitions**: `absent → created (copy, mode 0600) → filled (by developer)`. Setup never moves a file out of `filled` or overwrites an existing file. All three paths are git-ignored.

## Exporter rules

`deploy/event-exporter-rules.yaml`: list of `{rule, callback_url}` entries in the exporter's own format (expr-lang filter, callback URL). Constraint: every `callback_url` equals `http://host.docker.internal:9100/callback`, i.e. host and port match the CE's published port and callback path.

## Stored data

| Volume | Mounted at | Owner | Survives `stack-down` | Removed by `stack-clean` |
|--------|-----------|-------|----------------------|--------------------------|
| `clickhouse-data` | `/var/lib/clickhouse` | `clickhouse-server` | yes | yes |
| `neo4j-data`, `neo4j-logs`, `neo4j-config`, `neo4j-plugins` | `/data`, `/logs`, `/config`, `/plugins` | `neo4j` | yes | yes |

RabbitMQ and Redis keep no named volume (queue and cache contents are transient). The exporter's `normalized_events` table lives in ClickHouse database `default` and is created by the exporter itself.
