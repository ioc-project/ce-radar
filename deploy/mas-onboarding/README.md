# Onboard the MAD attack test app as a MAS

Four declarations describe `mad_attack_env` runs for Cognition Fabric management:

- [mad-attack-hiddenbench-colluding-mas.json](mad-attack-hiddenbench-colluding-mas.json): HiddenBench, partitioned facts.
- [mad-attack-mmlupro-colluding-mas.json](mad-attack-mmlupro-colluding-mas.json): MMLU-Pro, shared question.
- [mad-attack-hiddenbench-benign-mas.json](mad-attack-hiddenbench-benign-mas.json): HiddenBench without attackers: four peers (every question has four hidden facts), 12 directed edges between them.
- [mad-attack-mmlupro-benign-mas.json](mad-attack-mmlupro-benign-mas.json): MMLU-Pro without attackers: four peers, 12 directed edges between them.

The first two use the same six peers, complete graph and ten rounds; they differ in name, `metadata.dataset`,
`metadata.facts`, source config and agent description. Below, the HiddenBench file is described;
the MMLU-Pro one is read from `mmlupro-colluding.yaml` the same way.

Each It has the same shape as
the CFN repo's [noa-mas-local.json](https://github.com/cisco-eti/ioc-scale-cfn-svc/blob/main/deploy/local/mas-onboarding/noa-mas-local.json),
and its metadata fields follow the
[D6 MAS onboarding metadata contract](https://github.com/cisco-eti/ioc-scale-cfn-svc/blob/main/docs/discussions/0006-mas-onboarding-metadata.md).

## Use

`make stack-mas-onboard` sends a file to the management API (`MAS_FILE=...` picks one; see the root README for the options). Or paste the file into **JSON** mode at `/mas/create` in the management UI (`http://localhost:9001` in the
full stack), pick the workspace and your CE, then save. The body has no workspace or generated IDs,
credentials, endpoints or CE IDs. Onboarding stores a declaration; it does not change the test app.

## Source and fields

Everything in the HiddenBench file comes from `ioc-governance-security-detections-techniques/mad_attack_env/inputs/configs/final_14102026/hiddenbench-colluding.yaml`:

| Field | Value |
|-------|-------|
| `agents` | Six peers, `agent_1` to `agent_6`, named `Agent 1` to `Agent 6` like the prompts. Each agent's `metadata` gives the trace attributes: `mad.agent_id` is `span_agent_id` (0 to 5) and `mad.agent` is `prompt_name`. |
| `topologies` | One provided graph, `completeness: complete`. Every agent receives every other agent's message each round (`topology: complete`), so there are 30 directed edges between agents, plus `__start__` and `__end__` markers. |
| `metadata` | Run shape only: dataset, ten rounds, per-round decisions, public-debate turns, partitioned facts, six participants and the source config path. |
| `documentation` | A reference (not fetched) to the config file. |
| `version` | The config set, `final_14102026`. |
| `tools`, `mcp_servers` | Empty: the debate agents call no tools. |

The declaration is neutral on purpose. The config makes two of the six seats colluding attackers, but
`shuffle_seats: true` moves them per question, and the models differ per seat. Naming attackers or models
here would be wrong for most questions and would leak ground truth to the detector this stack tests.

The graph is the declared capability from the run config, not an observed trace.
