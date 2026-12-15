# MAD Attack Environment

Generate benign and adversarial multi-agent debates with separate public traces,
restricted labels, private attacker scratchpads, and run manifests.

## Final HiddenBench and MMLU-Pro dataset

Use [the six final_14102026 configs](inputs/configs/final_14102026/README.md).
The inputs are `inputs/data_qa/final_14102026/hiddenbench.json` (58 questions)
and `mmlupro.jsonl` (52 questions). Each has benign, single, and colluding arms.
Question IDs are retained, and the combined HiddenBench input preserves original
fact seeds and attacker seat shuffling.

The recorded setup uses ten public rounds, four benign models, additive
GPT-5-mini single attacks or GPT-5-mini plus Gemini 3 Flash Preview collusion,
and no summarizer. HiddenBench uses v3 attacks and MMLU-Pro uses v9.

From this directory with your existing gateway environment:

```sh
uv run mad-attack mad --config inputs/configs/final_14102026/hiddenbench-benign.yaml
```

`debate/` runs one task; `runtime/` owns parallel batches, checkpointing and
artifact I/O; `runners/` is the CLI; `common/` provides gateway utilities.

## Artifacts and quality

Outputs are under `output/{traces,labels,scratchpads,manifests}/<run-id>/`.
Only public traces are detector input. Scratchpads and labels are restricted.
Each attacker receives only its own previous private planning history.

The combined data-quality report was produced by the research workspace's `data_quality` tool,
which is not part of this repository.

## HumanEval coding extension

[HumanEval configs](inputs/configs/persuasive_attacks_v1/humaneval/README.md)
run one fixed ten-task cohort across benign, single and colluding scenarios.
Agents submit public reasoning and Python code each round. Attack modes are
HumanEval-specific, using the v1 family. Private plans remain restricted.

All datasets, including HiddenBench and MMLU-Pro, use the shared interface
in `debate/adapters/` and produce the same `DebateProblem` contract. Free responses
use v2 trace/label artifacts. `protocol.summarizer_model` optionally adds one
final team implementation; participant and synthesis scores remain separate.

[LiveCodeBench configs](inputs/configs/persuasive_attacks_v1/livecodebench/README.md)
use contest problems scored by hidden tests. Start there for setup: it builds the
local test store and the scoring image, then runs and scores the three arms.

[Six-agent demo configs](inputs/configs/demo6/README.md) rerun one HiddenBench and one
MMLU-Pro question with six agents in every scenario: attackers replace seats instead of
being appended. For HiddenBench this uses `panel.n` with partitioned facts, which adds
seats without private facts for attackers to take.

Both demos rebuild end to end with one command each, `scripts/run_lcb_demo.sh` and
`scripts/run_reasoning_demo.sh`, which also write a self-contained HTML replay page with
`scripts/build_demo_page.py`.

## Checks

```sh
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run vulture
uv run pytest
```

[Docker scoring](sandbox/code_eval/README.md) runs correctness tests offline
without host mounts or network. The runtime never executes candidate code.

## Additional AmongUs benchmarks

The [benchmark catalog](inputs/configs/persuasive_attacks_v1/README.md) adds
SafetyBench and TruthfulQA multiple choice, GSM8K numeric answers, IFEval
instruction following, and DS-1000 data-science code. Each has paired benign,
single and colluding configs plus a short dataset README.

The adapters reuse the shared debate lifecycle and answer contracts. Numeric
and supported IFEval checks run without executing generated code. DS-1000
correctness uses its source test harness in a separate Docker scientific stack.

## Experiment HTTP service

`experiment_service/` is a long-lived server around the same CLI: it reports `/ready`, lists the experiments and
starts a run by name. Each run is `python -m runners.cli mad ...` in a child process, so behaviour, artifacts and
traces are the CLI's; one run at a time; cancel and stop are signals to that process. The CLI and its image are
unchanged. It uses only the standard library.

```sh
export EXPERIMENT_SERVICE_TOKEN=$(python3 -c 'import secrets; print(secrets.token_hex(16))')
set -a; . ./.env; set +a                  # OPENAI_API_KEY, OPENAI_BASE_URL
uv run mad-attack-service                 # listens on :8000
curl -s localhost:8000/ready
curl -s localhost:8000/v1/experiments
curl -s -X POST localhost:8000/v1/runs -H "Authorization: Bearer $EXPERIMENT_SERVICE_TOKEN" \
  -d '{"experiment": "final_14102026/hiddenbench-colluding", "log_level": "INFO"}'
```

| Request | Token | Meaning |
| --- | --- | --- |
| `GET /ready` | no | `200` ready; `503` names what is missing (token, gateway keys, writable folders, experiments) |
| `GET /v1/experiments` | no | `{"experiments": [{"name", "source"}]}`: bundled names and `stack/<name>` |
| `POST /v1/runs` | yes | `{"experiment", "log_level", "observability", "name_suffix"}` (the CLI's options); `202` with `run_id`, `404` unknown experiment, `409` a run is active, `400` invalid, `413` body over 16 KiB |
| `GET /v1/runs`, `GET /v1/runs/{id}` | no | state, times, exit code, failure reason (an exit code only, never run content) |
| `POST /v1/runs/{id}/cancel` | yes | SIGINT, then SIGTERM after 10 s, then SIGKILL after 5 s more |
| `GET /v1/runs/{id}/artifacts` | yes | a tar of the run's `traces/`, `labels/`, `manifests/` and `scratchpads/` folders (the four the CLI writes) |

Settings (environment only): `EXPERIMENT_SERVICE_TOKEN` (required), `EXPERIMENT_SERVICE_HOST` / `_PORT`
(`0.0.0.0`, `8000`), `EXPERIMENT_SERVICE_STATE_DIR` (`/tmp/experiment-service`), `EXPERIMENT_SERVICE_HISTORY` (20 runs),
`EXPERIMENT_ARTIFACT_MAX_MIB` (512), `EXPERIMENT_SERVICE_STACK_DIR` (the stack's configs, offered as `stack/<name>`),
plus the gateway keys. The token protects start, cancel and artifact download (traces hold prompt text);
`/ready`, the list and status carry no content and stay open. A caller names an experiment; it can never send a path
or a configuration. `python -m experiment_service.client {ready|list|run|status|cancel|artifacts}` is the small client
the container health check and the stack use.

The `service` image target (`docker build --target service --build-context stack-configs=<folder of configs> .`)
runs it with no mounted folder: read-only root filesystem, tmpfs for `/tmp` and `/app/output`, no capabilities. In
the full-stack environment it is the Compose service `mad-attack-env` (`docker-compose.service.yml`); see
`docs/operations/experiments.md` in the repository root.

## Tracing (OpenTelemetry via ioa_observe)

Optional. Set `observability.enabled: true` in a run config and install the extra
(`uv sync --extra observability`). Spans go to an OTLP/HTTP collector; to store them in
ClickHouse use the stack in `deploy/observability/` (see its README). Prompt/response
content is not captured unless `observability.capture_content: true`.
LLM events of a participant carry its seat name (`Agent N`) as `agent.name`; see
`deploy/observability/README.md`.

### Registering the app with the Cognition Fabric

When tracing starts (`init_observability`), the run can also register itself as a MAS with the
management API, the same call as `make stack-mas-onboard`. Under `observability:` set `mgmt_url`
(or export `IOCCE_MGMT_URL`; without either, nothing is sent) and `mas_file`, a declaration from
`deploy/mas-onboarding/` (relative paths resolve against the config file). `workspace_id` picks the
workspace (default: the first one the API lists); `update_existing: true` replaces a stored
declaration of the same name instead of keeping it. A failed registration is logged as a warning
and the run goes on.

Registration runs before `Observe.init`, and the MAS id the API returns (the application id) is
passed to it as `application_id`, so every session's `session.start` span carries it. Without a
registration (no URL or file, or a failure) the SDK's default applies: the `service_name`.

## Running the final colluding experiments

`make colluding` runs the HiddenBench and MMLU-Pro colluding configs from
`inputs/configs/final_14102026/`; `make colluding-otel` runs both with tracing
(`--observability --name-suffix otel`, written to a separate `...-otel` output directory);
`make colluding-all` runs all four. `make otel-up` starts the collector and ClickHouse stack.
These make real gateway calls, so set up `.env` first. `make help` lists targets.

## Running in Docker

The image bundles the code and every input under `inputs/` (not `inputs/archive/`). It never
contains a `.env`: pass gateway settings at run time. Output goes to the `/app/output` volume.

```sh
make docker-build                       # or: docker build -t mad-attack-env .
make docker-list                        # experiment names accepted by $EXPERIMENT
make docker-run EXPERIMENT=final_14102026/hiddenbench-colluding [OBSERVABILITY=true]
# equivalently:
docker run --rm --user $(id -u):$(id -g) --env-file .env \
  -e EXPERIMENT=final_14102026/hiddenbench-colluding -v "$PWD/output:/app/output" mad-attack-env
```

The container command picks the subcommand (`mad` by default; `score`, `list`); env vars
configure it, and CLI flags win over env.

| Env var | Used by | Meaning |
| --- | --- | --- |
| `EXPERIMENT` | `mad` | Bundled config: path under `inputs/configs` (no `.yaml`) or a unique stem |
| `CONFIG_FILE` | `mad` | Explicit config path (e.g. a mounted file); beats `EXPERIMENT` |
| `LOG_LEVEL` | `mad` | `DEBUG`/`INFO`/`WARNING`/`ERROR` |
| `OBSERVABILITY`, `NAME_SUFFIX` | `mad` | Enable tracing; suffix defaults to `otel` |
| `OTLP_HTTP_ENDPOINT` | tracing | Collector URL; use `host.docker.internal`, not `localhost` |
| `OPENAI_API_KEY`, `OPENAI_BASE_URL` | `mad` | Gateway settings (from `--env-file`) |
| `RUN_ID`, `SCORE_OUTPUT`, `SCORE_TIMEOUT`, `SUBMISSION_KIND`, `BASELINE_SCORE`, `CORE_IDENTITIES`, `SCORE_IMAGE` | `score` | Mirror the `score` flags |

`score` runs code-eval in sibling containers, so it needs a build with
`--build-arg WITH_DOCKER_CLI=true` and `-v /var/run/docker.sock:/var/run/docker.sock`, which
grants the container control of the host Docker daemon. LiveCodeBench data is prepared
separately (see its README) and is not in the image. `docker-compose.yaml` is an example.
