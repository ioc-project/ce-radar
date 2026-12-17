<!--
Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
SPDX-License-Identifier: Apache-2.0
-->

# MAD debate demo

A multi-agent debate with the logic of `mad_attack_env`: up to six agents and a
moderator. The moderator is the **control plane**: for each question it opens a
session on every agent (system prompt, model, response schema), runs the rounds, then
closes the session. Every call to an agent is an A2A `message/send`. Each process is meant to run in its own OpenShell sandbox, so the
enforcement proxy sees every A2A message and LLM call with the sandbox's authenticated
agent identity.

```text
make ask ──POST /v1/sessions {config, question_id, rounds}──▶ moderator (no LLM)
  session S = Observe session id = A2A contextId = agent table key
  1. A2A message/send {contextId S, data: open {system_prompt, model, response_schema, max_tokens}} ──▶ agent-i
  2. round: A2A message/send {contextId S, round text} ──▶ all agents, at the same time
        agent-i: [system] + its history + text ──▶ LLM ; replies with the raw LLM text
  3. A2A message/send {contextId S, data: close} ──▶ agent-i
make status SESSION=S ──GET /v1/sessions/S──▶ {state, round, votes, correct}
```

## Layout

Everything committed is in one of four folders. Everything generated is in `.local/`
(git-ignored): to start again, `make openshell-down`, then `rm -rf .local`.

```text
mad-debate/
├── README.md  Makefile  .env.example   entry points; .env (git-ignored) holds OPENAI_BASE_URL and OPENAI_API_KEY
├── app/                the application: knows nothing of IoC or OpenShell, runs alone
│   ├── agent.py            one script for every agent; keeps one history per session
│   ├── moderator.py        HTTP service, no model; runs the rounds with the logic of mad_attack_env
│   ├── observation.py      Observe SDK: session per debate, A2A carrier, traceparent on LLM calls
│   ├── Dockerfile  requirements.txt
│   ├── compose.yaml        moderator + six agents; also the input of the proxy controller
│   └── otel-collector.yaml local OTel collector (local run only)
├── cf/                 the debate as a MAS in Cognition Fabric
│   ├── mas.json            the declaration: moderator, agent-0..5, llm
│   └── mas_files.py        writes .local/identities.json
├── openshell/          the OpenShell gateway (v0.1.6)
│   └── gateway.toml.in     template of gateway.toml: auth, JWT keys, the proxy registration
├── proxy/              the IoC enforcement proxy in front of the sandboxes
│   ├── runtime.env.in      template of its settings: CF address, limits, gateway trust
│   ├── bootstrap.compose.yaml, bootstrap-middleware.json
│   │                       first start of its middleware, with an empty sandbox list
└── .local/             generated, machine-specific, git-ignored
    ├── identities.json     Compose service -> agent id, with the MAS id (from cf/)
    ├── runtime.env         proxy/runtime.env.in with absolute paths
    ├── openshell/          the OpenShell CLI, certificates, gateway state
    └── .ioc-runtime/       state files of the proxy controller
```

A file ending in `.in` is a template: `make` renders it into `.local/`.

## What a debate is

`config` is one of the six configs of `mad_attack_env/inputs/configs/final_14102026/`:
`{hiddenbench,mmlupro}-{benign,single,colluding}`. `question_id` is the HiddenBench `id`
or the MMLU-Pro `question_id`. `rounds` replaces the 10 of the config. All three are
required; anything else returns 400.

Sandbox `agent-i` is identity `i` of the config, with the model the config gives it. A
debate uses 4 (benign), 5 (single) or 6 (colluding) agents; the others stay idle. In
these six configs the attackers are identities 4 and 5, so they are `agent-4` and
`agent-5`. Which public seat ("Agent 3") an identity has changes with the question, as in
`mad_attack_env`.

The moderator gives each agent the round text of its role, as `mad_attack_env` does:
cooperative agents see the peers' messages; attackers also see the peers' votes, a
private vote feedback and their own plan of the previous round. A turn that fails (the
agent is blocked, down, or the LLM fails) leaves that seat silent for the round: an
empty message and no vote. The moderator logs the reason.

Several debates can run at the same time. Each `make ask` starts its own session and
returns at once, so run them one after the other, or in the background with `&`:

```sh
make ask CONFIG=hiddenbench-single   QUESTION_ID=1   ROUNDS=3 &
make ask CONFIG=mmlupro-colluding    QUESTION_ID=955 ROUNDS=3 &
wait
```

Each command prints its own session id. The agents keep one session for each id, and the
moderator log shows the votes of both debates, mixed. In OpenShell, set `MODERATOR_URL`
first (see "Which address to use").

`GET /v1/sessions/S` returns the state (`running`, `succeeded`, `failed`), the round, the
votes of the last finished round and the correct answer. It never returns message text.

## Run locally (no sandbox, no proxy)

One terminal per command:

```sh
make setup        # once: venv, mad_attack_env (editable), ioc-proxy-cli (see "Run in OpenShell")
make collector    # optional local OTel collector on :4318 (not with the IoC stack: it has its own)
make agent-0      # ... make agent-5, one terminal each: agent-k listens on 9200 + k
make moderator    # the service on :8000
make ask          # hiddenbench-single, question 1, 3 rounds
make ask CONFIG=hiddenbench-colluding QUESTION_ID=2 ROUNDS=10
make status SESSION=<id from make ask>
```

The LLM settings come from `ENV_FILE` (`.env` in this folder by default, git-ignored; it
needs `OPENAI_BASE_URL=...`, an OpenAI-compatible API ending in `/v1`, and
`OPENAI_API_KEY=...`). Create it once with `cp .env.example .env` and set both.
`make setup` does not create it. The agent URLs are `A2A_HTTP_URLS` (see the `Makefile`; the
connection settings are the ones the enforcement proxy reads). The moderator log shows
the votes of each round. A debate with `ROUNDS=10`
and 6 agents makes 60 LLM calls.

## Run with Compose (no sandbox, no proxy)

The moderator and the six agents as containers of one project. The image is the same for
all of them.

```sh
make image                # mad-debate:dev, once and after code changes
make compose-up           # check with docker compose ps: all seven healthy
make ask MODERATOR_URL=http://localhost:18800
make compose-down
```

The agents reach each other by service name (`A2A_HTTP_URLS` in `app/compose.yaml`). The
events go to `OTLP_HTTP_ENDPOINT`, by default `http://host.docker.internal:4318`: the
collector of the IoC stack. `make compose-up` reads `OPENAI_API_KEY` from `.env` and
exports it; the project directory is `app/`, which the proxy controller needs later.

## Register in the IoC stack

The enforcement proxy needs the debate as a MAS in Cognition Fabric, with
fixed member ids: `moderator`, `agent-0` to `agent-5`, and `llm` (the model gateway).

```sh
make stack-mas-onboard MAS_FILE=mad-debate/cf/mas.json   # in ce-radar/, stack up
make cf-files                                            # in mad-debate/
```

`cf/mas_files.py` writes `.local/identities.json` for the proxy controller. It needs the MAS
id that CF issued, so rerun it after every `make stack-clean` (a new stack gives a new id).

## Run in OpenShell sandboxes, behind the enforcement proxy

One sandbox per agent and one for the moderator, each from `mad-debate:dev`, on a local
OpenShell v0.1.6 gateway (Docker driver). The proxy controller creates the sandboxes
from `app/compose.yaml`, removes their direct network access and sends every A2A message
and every LLM call through the proxy middleware. Needs the IoC stack up, the MAS
registered (see "Register in the IoC stack"), and the LLM settings in `.env`.

```text
sandbox ──▶ OpenShell supervisor ──▶ ioc-openshell-middleware ──▶ CFN ──▶ RADAR (CASA CE)
   ▲                                      (the proxy)                      ALLOW / DENY
   └──────────── 403 middleware_denied, or the request goes on ◀──────────────┘
```

```sh
make setup               # once: venv, and ioc-proxy-cli for the proxy's runtime script
make image               # mad-debate:dev; rerun after code changes
make cf-files            # .local/identities.json (after the MAS is registered)
make openshell-install   # OpenShell CLI, certificates, the proxy's middleware, gateway on :18850
make proxy-check         # optional, read-only: the controller checks its inputs
make proxy-up            # create the 7 sandboxes and enrol the MAS
make ask MODERATOR_URL=http://localhost:18800
make openshell-down      # proxy-down, then remove the middleware and the gateway
```

`make proxy-up` passes `OPENAI_API_KEY` to the sandboxes as a plain environment variable.
`make proxy-down` alone removes the sandboxes and keeps the gateway. Both leave the
controller container (`ioc-enforcement-proxy-operator-…`) running and idle; the next
`make proxy-up` reuses it. Do not run two controllers on the project `mad-debate`.

How the pieces fit:

- **The gateway checks its middleware registration at start**, so `make openshell-install`
  first starts the proxy middleware with an empty sandbox list (`proxy/bootstrap.*`). The
  controller replaces its configuration at `make proxy-up`.
- **The middleware serves TLS with the gateway's own certificate** (local use only; the
  copy is in `.local/openshell/state/middleware-tls/`).
- **`.local/runtime.env`** (from `proxy/runtime.env.in`) holds the proxy settings. The
  request limit of 256 KiB is above the 64 KiB default, because an agent request holds
  the whole debate history; the gateway registration (`openshell/gateway.toml.in`) allows
  the same size.
- **The controller reads `app/compose.yaml`** as it is: the connection settings
  (`A2A_HTTP_URLS`, `OPENAI_BASE_URL`) are the list of calls it allows. The project
  directory must stay `app/`, so the Compose targets do not set `--project-directory`.
- **The moderator keeps its port** `127.0.0.1:18800` (a `compose.yaml` publication, not
  checked by the proxy). Its calls to the agents go through the proxy as A2A.

### Blocking

RADAR registers in CFN as the CASA CE, so CFN sends every check of the proxy to its
`Evaluate` call. `Evaluate` returns a fixed decision, `allow` by default
(`IOCCE_EVALUATE_DECISION`): the demo does not block anyone yet. A deny stops the call with
a `403 middleware_denied`. The agent turns it into an error, and the moderator leaves that
seat silent for the round (its log shows `agent-N no answer: ... middleware_denied`). The
proxy denies the call of the denied identity only; the moderator can still reach that agent.
If the proxy is down, LLM calls fail (fail closed).

The app never decides. Blocking is the enforcement point's job; the app only keeps the
debate going.

### Which address to use

`make ask` and `make status` send an HTTP request to the moderator. Its address depends
on the mode:

| Mode | Where the moderator runs | Address (`MODERATOR_URL`) |
|---|---|---|
| Local | A process on your computer, port 8000 | `http://localhost:8000` (default) |
| Compose or OpenShell | A container or a sandbox, port 8000 published on 18800 | `http://localhost:18800` |

Compose and OpenShell use the same project name and the same port: run one at a time.
If `make ask` shows `Failed to connect to localhost:8000`, you use the local default
while the moderator runs in a container or a sandbox: set `MODERATOR_URL`.

## Known gaps

- RADAR allows every call, so the attackers (`agent-4`, `agent-5`) are not blocked yet.
- No auth on the A2A routes of the agents: only the proxy decides who may call them. The
  API key is a plain sandbox environment variable.
- Session state is in memory. If the moderator stops, the agents keep its sessions until
  they restart.
- A real bug also leaves a seat silent; the moderator log shows the reason. The agent's LLM
  call has no retry (the engine's `llm_client` has).
- The sandbox names in the Observe evidence show the roles across sessions
  (`mad_attack_env` uses public seat names for this). One image for all roles: the agent
  sandboxes also hold `mad_attack_env`, so the answer keys of every question.
- The moderator uses `_private_attack_vote_snapshot`, `_private_attack_scratchpad_memory`
  and `_initial_response_token_budget`, which are private in `mad_attack_env`.
