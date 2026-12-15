# Quickstart

Standalone (no stack):

```bash
cd mad_attack_env
export EXPERIMENT_SERVICE_TOKEN=$(python3 -c 'import secrets;print(secrets.token_hex(16))')
set -a; . ./.env; set +a                      # OPENAI_API_KEY, OPENAI_BASE_URL
uv run mad-attack-service &                   # listens on :8000
curl -s localhost:8000/ready
curl -s localhost:8000/v1/experiments
curl -s -X POST localhost:8000/v1/runs -H "Authorization: Bearer $EXPERIMENT_SERVICE_TOKEN" \
  -d '{"experiment":"stack/hiddenbench-colluding","log_level":"INFO"}'     # needs the image's stack configs
curl -s localhost:8000/v1/runs/<run_id>
```

In the stack (feature 024 replaces the one-shot container of 023):

```bash
make stack-setup                              # adds EXPERIMENT_SERVICE_TOKEN to mad_attack_env/.env if missing
make stack-up
make stack-experiment EXPERIMENT_APP=colluding-mmlupro LOG_LEVEL=DEBUG   # starts the service on demand, follows the run, copies artifacts to mad_attack_env/output
curl -s http://localhost:9100/metrics | grep callback_events_total
```

Checks: `cd mad_attack_env && uv run pytest tests/test_service_*.py`, `scripts/bash/test-stack.sh`, `make ci`, then the live 2-sample run and the proxy spike (tasks).
