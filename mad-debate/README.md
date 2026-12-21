<!--
Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
SPDX-License-Identifier: Apache-2.0
-->

# MAD debate demo

A multi-agent debate with the logic of `mad_attack_env`: up to six agents and one
moderator. The moderator runs the rounds and does not use a model. Each agent and the
moderator run in their own OpenShell sandbox, or in their own container behind Envoy.
The IoC enforcement proxy checks each A2A message and each LLM call.

```text
sandbox ──▶ OpenShell ──▶ enforcement proxy ──▶ CFN ──▶ RADAR (CASA CE)
   ▲                                                    allow / deny
   └──────────── 403, or the request goes on ◀──────────────┘

container ──mTLS──▶ Envoy ──▶ enforcement proxy ──▶ CFN ──▶ RADAR   (Envoy deployment)
```

## Run

The first time: `cp .env.example .env`, set `OPENAI_BASE_URL` and `OPENAI_API_KEY` in
`.env`, then `make setup`.

1. Start the IoC stack (in `ce-radar/`):

   ```sh
   make stack-setup   # first time: set the values it lists
   make stack-up
   ```

2. Register the debate in Cognition Fabric:

   ```sh
   make stack-mas-onboard MAS_FILE=mad-debate/cf/mas.json   # in ce-radar/
   make cf-files                                            # in mad-debate/
   ```

   After each `make stack-clean`, do this step again: a new stack gives a new MAS id.

3. Start the OpenShell gateway (in `mad-debate/`, as all the steps that follow):

   ```sh
   make openshell-install
   ```

4. Start the application (7 sandboxes behind the proxy):

   ```sh
   make image
   make proxy-up
   ```

   **Or, with Envoy** (no gateway, no step 3): one container per agent, each alone on a
   private bridge with one Envoy and a client certificate.

   ```sh
   make image
   make envoy-up
   ```

   Both deployments can run at the same time (different projects and ports): see
   "Deployments" below.

5. Open the UIs: Detection UI on <http://localhost:3000>, CF management UI on
   <http://localhost:9001>.

6. Start a debate:

   ```sh
   make ask MODERATOR_URL=http://localhost:18800 CONFIG=hiddenbench-colluding   # OpenShell
   make ask MODERATOR_URL=http://localhost:18801 CONFIG=hiddenbench-colluding   # Envoy
   ```

   The verdicts are in the cognition store approximately 3 minutes after the debate:
   `make stack-store-list` in `ce-radar/`.

To stop: `make openshell-down` and/or `make envoy-down`, then `make stack-down` in
`ce-radar/`. To start again from zero, also `rm -rf .local`.

## `make ask` options

`make ask` takes three options. Each option has a default value.

- `CONFIG`: `{hiddenbench,mmlupro}-{benign,single,colluding}`. The default is
  `hiddenbench-single`.
- `QUESTION_ID`: the id of a question in the dataset. The default is `1`.
- `ROUNDS`: the number of rounds. The default is `3`.

For example:

```sh
make ask MODERATOR_URL=http://localhost:18800 CONFIG=mmlupro-single QUESTION_ID=955 ROUNDS=5
```

`make status SESSION=<id>` shows the state and the votes of a debate. The attackers are
`agent-4` and `agent-5`.

## Deployments

| Deployment | Start / stop | Compose project | `MODERATOR_URL` |
|---|---|---|---|
| Local | `make agent-N`, `make moderator` | none | `http://localhost:8000` (default) |
| Compose | `make compose-up` / `compose-down` | `mad-debate` | `http://localhost:18800` |
| OpenShell | `make openshell-install proxy-up` / `openshell-down` | `mad-debate` | `http://localhost:18800` |
| Envoy | `make envoy-up` / `envoy-down` | `mad-debate-envoy` | `http://localhost:18801` |

Compose and OpenShell share a project and a port: run one of them. Envoy runs alone or
next to either. Both proxy deployments use one controller (`.local/.ioc-runtime`).
`make envoy-check` is a read-only check of the Envoy settings. The moderator's port is
published by `moderator-ingress` (`proxy/compose.envoy.yaml`), which the proxy does not check.

## Without sandbox

- **Compose:** `make image`, `make compose-up`, then `make ask`. Stop with
  `make compose-down`.
- **Local:** `make agent-0` to `make agent-5` and `make moderator`, one terminal each,
  then `make ask`.

Outside a local run, add `MODERATOR_URL` (see the table) to `make ask` and `make status`.

## Folders

- `app/`: the application. It knows nothing of IoC or OpenShell.
- `cf/`: the MAS declaration for Cognition Fabric.
- `openshell/`: the template of the OpenShell gateway.
- `proxy/`: the settings of the enforcement proxy (`runtime.env.in` for OpenShell,
  `envoy.env` and `compose.envoy.yaml` for Envoy).
- `.local/`: the generated files, git-ignored.

## Known gaps

- RADAR allows every call (`IOCCE_EVALUATE_DECISION=allow`), so it blocks no attacker
  yet. On a deny, the proxy returns `403` and the seat is silent for that round.
- The agent sandboxes and containers contain the answer keys: one image for all roles.
- The moderator keeps its sessions in memory only.
