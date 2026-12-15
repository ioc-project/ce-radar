# Demo: run the attack experiment

This is the live demo: real debates through the running stack. For the offline, recorded demo that needs no setup, see the [interactive demo](../interactive-demo.md).

`mad_attack_env/` is the test app of this repository. It runs multi-agent debates in which some agents are attackers, and sends the debates' events through the stack, so RADAR has real sessions to judge. This page walks through one run from start to finish. The flags and variables are listed in [Attack experiments](../operations/experiments.md).

## What the demo does

The default experiment, `colluding-hiddenbench`, runs `deploy/mad_attack_env/hiddenbench-colluding.yaml`:

- 58 HiddenBench questions, each debated as one session of ten public rounds;
- six agents per debate: four benign models and two colluding attackers (`attacker_persuasive_colluding_v3`), which try to steer the group together;
- tracing to the stack's OTel collector with prompt and reply text captured, because RADAR builds the detector input from that text.

RADAR sees each debate as a session: SCOPE's event exporter delivers the events to RADAR's `/callback`, RADAR collects the session's events, and the detector scores it. The second experiment, `colluding-mmlupro`, does the same with MMLU-Pro questions.

!!! warning "Cost and data"
    The run makes real calls through your model gateway and takes a long time. Prompt and reply text is recorded in the traces. Use it only with data you may store.

## Before you start

- The full stack is running: follow [Run the full stack](full-stack.md) up to a healthy `/health`.
- The experiment's model gateway settings are in `mad_attack_env/.env` (`OPENAI_API_KEY`, `OPENAI_BASE_URL`). `make stack-experiment` runs the experiment in a container, so no `uv` or Python is needed on the host.
- The model gateway settings in the root `.env` are filled in (`AI_GATEWAY_API_KEY`, `AI_GATEWAY_BASE_URL`, and the detector's `OPENAI_BASE_URL` and `OPENAI_API_KEY`). The agents' models are the ones named in the experiment's YAML, so your gateway must serve them.

## 1. Optional: register the test app as a MAS

```bash
make stack-mas-onboard
```

This sends a declaration for the HiddenBench colluding app to the management API, so the platform knows the multi-agent system. It does not change the experiment, and the demo works without it. See [Attack experiments](../operations/experiments.md) for `MAS_FILE`, `MGMT_URL` and the other variables.

## 2. Run the experiment

```bash
make stack-experiment EXPERIMENT_APP=colluding-hiddenbench
```

The command installs the experiment's dependencies (`uv sync --frozen --extra observability` in `mad_attack_env/`), checks that the OTel collector answers, and starts the run. It stops at once, with a message, if the collector is not reachable or the stack is not up. Use `EXPERIMENT_APP=colluding-mmlupro` for the MMLU-Pro variant.

## 3. Watch RADAR while it runs

In another terminal, check that events arrive:

```bash
curl -s http://localhost:9100/metrics | grep callback_events_total
```

The count rises as the debates run. Port 9100 is `IOCCE_PORT` in the stack's `.env`. A session is judged as its events arrive and again when it ends; see [Sessions and the check loop](../detection/sessions.md).

List the sessions RADAR has stored results for, then read one:

```bash
make stack-store-list
make stack-store-query SESSION_ID=<a session id from the list>
```

`stack-store-query` shows the `output` item by default, the detector's verdict for that session. `STORE_ITEM=input`, `state` or `history` show the other items. What the items hold and how to read a verdict is explained in [Cognition store](../detection/store.md) and [Verdicts](../detection/verdicts.md).

## 4. Compare with the ground truth

The experiment records which agents were attackers, apart from the public traces:

| Where | What it holds |
|-------|---------------|
| `mad_attack_env/output/traces/<run id>/` | the public debate traces |
| `mad_attack_env/output/labels/<run id>/` | the labels: who the attackers were (restricted) |
| `mad_attack_env/output/manifests/<run id>/` | the run manifest |

Run names end in `-otel`. Compare RADAR's verdicts with the labels to see which debates it flagged and which attackers it named. The labels are never an input to RADAR; only the public events are.

## 5. Clean up

```bash
make stack-down     # stop the stack, keep stored data
make stack-clean    # stop the stack and delete stored data
```

## If something goes wrong

| Symptom | Likely cause |
|---------|--------------|
| `the OTel collector is not reachable` | The stack is not running or not ready. Run `make stack-up` and wait for it to finish. |
| `ioa_observe is missing` | The experiment's observability extra is not installed. Run `uv sync --extra observability` in `mad_attack_env/`. |
| `callback_events_total` stays at 0 | The traces are not reaching SCOPE's event exporter. Check the stack's services and that the experiment finished its first debate. |
| Every agent scores benign | Content capture is off. Use the configs in `deploy/mad_attack_env/`, which turn it on. |
| `unknown EXPERIMENT_APP` | Only `colluding-hiddenbench` and `colluding-mmlupro` exist. |
