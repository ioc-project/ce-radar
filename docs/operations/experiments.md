# Attack experiments

The experiments generate multi-agent debates, benign and adversarial, so that RADAR has events to evaluate. They run from `mad_attack_env/`, which is part of this repository.

## mad_attack_env

`mad_attack_env/` is a standalone project with its own `pyproject.toml`, `uv.lock`, tests and CI job. It needs Python 3.12 or newer. Its own `mad_attack_env/README.md` describes the datasets, run configurations, output artifacts and checks. This page covers only how the stack runs it; for a guided first run see [Demo with the attack experiment](../getting-started/demo.md).

## Run an experiment against the stack

Start the stack first (`make stack-up`), with the gateway settings in `.env` filled in. Then:

```bash
make stack-experiment EXPERIMENT_APP=colluding-hiddenbench
```

`make stack-experiment` needs `uv`. It first runs `uv sync --frozen --extra observability` in `mad_attack_env/`, then runs the experiment with a configuration from `deploy/mad_attack_env/`.

| Variable | Values |
|----------|--------|
| `EXPERIMENT_APP` | `colluding-hiddenbench` (default) or `colluding-mmlupro` |
| `LOG_LEVEL` | optional; default `INFO` |
| `OTLP_HTTP_ENDPOINT` | optional; where traces go, default `http://localhost:4318` (the stack's OTel collector) |

Each value runs the matching file: `deploy/mad_attack_env/hiddenbench-colluding.yaml` or `deploy/mad_attack_env/mmlupro-colluding.yaml`. Any other value stops with an error that lists the two valid ones.

The run fails fast if the OTel collector is not reachable or the `ioa_observe` package is missing.

Notes:

- The runs make real calls through the model gateway and take a long time.
- Prompt and reply text is captured in the traces. RADAR builds the detector input from it, so without capture every agent would score benign. Use only data you may store.
- Output is written under `mad_attack_env/output`; run names end in `-otel`.

When the run ends, check that events reached RADAR:

```bash
curl -s http://localhost:9100/metrics | grep callback_events_total
```

Port 9100 is `IOCCE_PORT` in `.env.example`. Then look at what RADAR stored with `make stack-store-list` (see [The stack](stack.md)).

## Register the experiment as a MAS

`make stack-mas-onboard` sends a MAS declaration to the management API.

| Variable | Meaning |
|----------|---------|
| `MAS_FILE` | declaration to send; default `mad_attack_env/deploy/mas-onboarding/mad-attack-hiddenbench-colluding-mas.json` |
| `MGMT_URL` | management API; default `http://localhost:9000` |
| `WORKSPACE_ID` | workspace to use; default the first one the API lists |
| `MAS_UPDATE` | set to `1` to update an existing MAS of the same name; without it a repeat stops with an error |

The declarations are in `mad_attack_env/deploy/mas-onboarding/` (HiddenBench and MMLU-Pro, benign and colluding). Its README describes their fields. Onboarding stores a declaration; it does not change the test app.
