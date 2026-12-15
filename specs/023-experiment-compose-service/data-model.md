# Data Model

No persisted data. Configuration entities:

- **Experiment service** `mad-attack-env`: profile `experiment`; inputs `EXPERIMENT_APP` (`colluding-hiddenbench` default | `colluding-mmlupro`), `LOG_LEVEL` (default `INFO`), `OTLP_HTTP_ENDPOINT` (host-side reachability check only); state: one-off container, removed on exit.
- **Experiment configuration**: `deploy/mad_attack_env/{hiddenbench,mmlupro}-colluding.yaml`; endpoints are in-network names; one per `EXPERIMENT_APP` value.
- **Workload mapping**: `identities.yaml` entry `workload_ref: compose:ioc-ce/service:mad-attack-env`, `kind: agent`, `agent_id` from the onboarded MAS (written by `make stack-proxy-identities`).
- **Gateway settings**: `mad_attack_env/.env` (git-ignored): `OPENAI_API_KEY`, `OPENAI_BASE_URL` (required, non-empty).
