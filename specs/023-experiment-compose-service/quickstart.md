# Quickstart

```bash
make stack-setup            # once; fill mad_attack_env/.env (OPENAI_API_KEY, OPENAI_BASE_URL)
make stack-up
make stack-experiment                               # HiddenBench
make stack-experiment EXPERIMENT_APP=colluding-mmlupro LOG_LEVEL=DEBUG
curl -s http://localhost:9100/metrics | grep callback_events_total
```

Mediated by the enforcement proxy (optional):

```bash
# .env.proxy: IOCCE_ENFORCEMENT_PROXY=true
make stack-experiment                               # first run registers the MAS
make stack-proxy-identities WORKLOADS="mad-attack-env=<agent_id>"
make stack-down && make stack-up
make stack-experiment                               # now mediated
```

Checks: `make test-stack` (service/profile/mapping/fail-fast), `docker compose config` unchanged without the profile, `make ci`.
