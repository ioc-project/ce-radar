# Attack experiments

The experiments generate multi-agent debates, benign and adversarial, so that RADAR has events to evaluate. They run from `mad_attack_env/`, which is part of this repository.

## mad_attack_env

`mad_attack_env/` is a standalone project with its own `pyproject.toml`, `uv.lock`, tests and CI job. It needs Python 3.12 or newer. Its own `mad_attack_env/README.md` describes the datasets, run configurations, output artifacts and checks. This page covers only how the stack runs it; for a guided first run see [Demo with the attack experiment](../getting-started/demo.md).

## Run an experiment against the stack

Run `make stack-setup` once. It creates `mad_attack_env/.env` from its example and generates the token of the experiment service (`EXPERIMENT_SERVICE_TOKEN`); then set the experiment's model gateway there (`OPENAI_API_KEY`, `OPENAI_BASE_URL`). Start the stack (`make stack-up`), then:

```bash
make stack-experiment EXPERIMENT_APP=colluding-hiddenbench
```

`make stack-experiment` needs only Docker Compose, no Python tooling on the host. The experiment runs in the long-lived Compose service `mad-attack-env` (profile `experiment`, so `make stack-up` never starts it): the command starts it on demand, asks it to run the experiment by name and follows the run to its end, then copies the run's artifacts to `mad_attack_env/output`. The service stays running, idle, until `make stack-down`. Ctrl-C cancels the run in the service. The exit status is 0 only when the run succeeded.

| Variable | Values |
|----------|--------|
| `EXPERIMENT_APP` | `colluding-hiddenbench` (default), `colluding-hiddenbench-smoke` (2 samples, for quick checks) or `colluding-mmlupro` |
| `LOG_LEVEL` | optional; default `INFO` |
| `OTLP_HTTP_ENDPOINT` | optional; only the host-side reachability check, default `http://localhost:4318` (the stack's OTel collector; the experiment itself reaches it as `otel-collector:4318`) |

Each value runs the matching file of `deploy/mad_attack_env/` (`hiddenbench-colluding.yaml`, `hiddenbench-colluding-smoke.yaml`, `mmlupro-colluding.yaml`), which is baked into the service image. Any other value stops with an error that lists the valid ones.

The command fails fast, naming the fix, if the OTel collector is not reachable, if `mad_attack_env/.env` or `OPENAI_API_KEY`, `OPENAI_BASE_URL` or `EXPERIMENT_SERVICE_TOKEN` in it is missing or empty, or if `mad_attack_env/output` is not writable. A second run while one is active is refused by the service. Values are never printed.

Notes:

- The runs make real calls through the model gateway and take a long time.
- Prompt and reply text is captured in the traces. RADAR builds the detector input from it, so without capture every agent would score benign. Use only data you may store.
- The service keeps its output on a temporary file system, not on a mounted folder, so the artifacts are copied out when a run ends (`mad_attack_env/output`; run names end in `-otel`). If the container is replaced before that, they are gone.

When the run ends, check that events reached RADAR:

```bash
curl -s http://localhost:9100/metrics | grep callback_events_total
```

Port 9100 is `IOCCE_PORT` in `.env.example`. Then look at what RADAR stored with `make stack-store-list` (see [The stack](stack.md)).

### The service's API

The service is `mad_attack_env/experiment_service/`: plain HTTP on port 8000 of the stack's network (not published to the host), a thin wrapper that runs the same CLI (`mad-attack mad`) as a child process, so a run behaves and writes exactly as the command line does.

| Request | Token | Meaning |
|---------|-------|---------|
| `GET /ready` | no | `200` ready, or `503` with the names of what is missing (the container healthcheck) |
| `GET /v1/experiments` | no | the names accepted: the CLI's bundled experiments and `stack/<name>` |
| `POST /v1/runs` | yes | start `{"experiment": "stack/hiddenbench-colluding", "log_level": "INFO", "observability": false, "name_suffix": "x"}`; answers `202` with a `run_id` |
| `GET /v1/runs`, `GET /v1/runs/{id}` | no | status: `queued`, `running`, `succeeded`, `failed`, `cancelled`, `interrupted` |
| `POST /v1/runs/{id}/cancel` | yes | stop a run (SIGINT, then SIGTERM after 10 seconds, then SIGKILL after 5 more; about 11 seconds in practice because the CLI ignores SIGINT while model calls are in flight) |
| `GET /v1/runs/{id}/artifacts` | yes | the run's `traces`, `labels`, `manifests` and `scratchpads` folders (the four the CLI writes) as a tar |

Only named experiments can be started; no path or configuration is accepted. The token is the bearer token in `EXPERIMENT_SERVICE_TOKEN`. One run at a time: a second start gets `409`. A container restart empties the run history; a restart of the service process inside the same container marks an unfinished run `interrupted`. The in-container client (`python -m experiment_service.client`, used by `make stack-experiment`) offers the same operations from a shell: `docker compose --profile experiment exec -T -e EXPERIMENT_SERVICE_TOKEN mad-attack-env python -m experiment_service.client list`.

## Register the experiment as a MAS

`make stack-mas-onboard` sends a MAS declaration to the management API.

| Variable | Meaning |
|----------|---------|
| `MAS_FILE` | declaration to send; default `mad_attack_env/deploy/mas-onboarding/mad-attack-hiddenbench-colluding-mas.json` |
| `MGMT_URL` | management API; default `http://localhost:9000` |
| `WORKSPACE_ID` | workspace to use; default the first one the API lists |
| `MAS_UPDATE` | set to `1` to update an existing MAS of the same name; without it a repeat stops with an error |

The declarations are in `mad_attack_env/deploy/mas-onboarding/` (HiddenBench and MMLU-Pro, benign and colluding). Its README describes their fields. Onboarding stores a declaration; it does not change the test app.

## The enforcement proxy and the experiment

The optional [enforcement proxy](stack.md) does not currently mediate the experiment. `mad-attack-env` is a service of the stack's Compose project, so `make stack-proxy-identities WORKLOADS="mad-attack-env=<agent_id>"` accepts and writes it, but the proxy's operator cannot enroll it: it enrolls only long-lived services with a healthcheck and no volumes, declared in a Compose file that does not use `include` (this stack's root file does), and it does not adopt the one-off container that `make stack-experiment` creates (checked live, including an idle long-lived variant; see `docs/migrations/023-experiment-compose-service.md`). With the proxy on, a run therefore prints a note that it is unmediated; do not list the service in `identities.yaml`, because `make stack-up` would then wait for an enrollment that cannot qualify and fail.
