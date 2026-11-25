# Tracing mad_attack_env into ClickHouse

`ioa_observe` exports OTLP/HTTP to an OTel Collector; the collector's ClickHouse exporter
writes `otel_traces` / `otel_logs`. The default credentials below are for local development only.

```bash
docker compose -f deploy/observability/docker-compose.yaml up -d
uv sync --extra observability
```

Add to a run config (see `inputs/configs/observability-example.yaml`):

```yaml
observability:
  enabled: true
  backend: clickhouse          # documents the destination; wiring is identical to "otlp"
  otlp_endpoint: http://localhost:4318   # else $OTLP_HTTP_ENDPOINT, else this default
  capture_content: false       # true also records prompts/responses
```

Tracing is excluded from the run fingerprint, so enabling it never invalidates a checkpoint.
Span layout: `mad.debate` (one per debate, in an Observe session) > `mad.agent_turn` >
`mad.llm.chat` (logical call, with retries, tokens, finish reason) > OpenAI wire-attempt spans.

**Agent names.** Every LLM call a participant makes (discussion turns and the repair turns
that follow them) runs through `common.observability.run_as_agent`, which applies the
`ioa_observe` `@agent` decorator with the seat name, such as `Agent 3`. The `llm.started` and
`llm.completed` runtime events of those calls then carry `agent.name`, which is how a consumer
such as the security-detections CE tells participants apart; an event without it is dropped
there. The name is the prompt-facing seat name and never a role. Ballot and synthesis calls
belong to no agent and carry no `agent.name`. The decorator also emits `topology.node.*`
events and a `topology.edge.updated` between consecutive agents: turns run one after another,
so the SDK reads them as a chain of handoffs, which is not a statement about who saw whom.

```bash
docker exec -it clickhouse-server clickhouse-client --user admin --password admin -q "
  SELECT SpanName, count(), avg(Duration)/1e9 FROM otel_traces
  WHERE SpanAttributes['mad.run_id'] = '<run_id>' GROUP BY SpanName"
```
