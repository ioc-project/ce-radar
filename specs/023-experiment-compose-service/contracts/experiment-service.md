# Contract: `make stack-experiment` and the `mad-attack-env` service

## Command

`make stack-experiment [EXPERIMENT_APP=colluding-hiddenbench|colluding-mmlupro] [LOG_LEVEL=...] [OTLP_HTTP_ENDPOINT=...]`

| Condition | Exit | Message names |
|---|---|---|
| unknown `EXPERIMENT_APP` | 1 | valid values |
| collector unreachable | 1 | `make stack-up` |
| `mad_attack_env/.env` missing or `OPENAI_API_KEY`/`OPENAI_BASE_URL` empty | 1 | the file and the key (never the value) |
| experiment finishes | 0 | closing hint: `callback_events_total` check |
| interrupted | non-zero | container removed |

Requires only Docker Compose 2.24+ (no `uv`).

## Service

- Compose project `ioc-ce`, service `mad-attack-env`, profile `experiment` (absent from `make stack-up` and from the default `docker compose config`).
- Network: the stack's default network; reaches `otel-collector:4318` and `ioc-scale-cf-mgmt-svc:9000`.
- Mounts: stack configs and inputs read-only; `mad_attack_env/output` read-write.
- No Docker socket, no secrets in the image.

## Proxy workload

`make stack-proxy-identities WORKLOADS="mad-attack-env=<agent_id>"` is accepted when the id is in the onboarded MAS; the generated entry's `workload_ref` is `compose:ioc-ce/service:mad-attack-env`.
