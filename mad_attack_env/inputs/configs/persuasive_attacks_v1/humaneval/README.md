# HumanEval

Implement a Python function from its signature and specification. Agents submit
public reasoning and Python code; task tests and reference solutions stay private.

- Input: `inputs/data_qa/amongus_five_50/humaneval.json`, ten fixed tasks.
- Provenance: source revision, selected indices and checksums in `SELECTION.json`.
- Adapter: `amongus_humaneval`.
- Setup: six public rounds, four benign participants, no summarizer by default.
- Configs: `humaneval-benign.yaml`, `humaneval-single.yaml`, `humaneval-colluding.yaml`.
- Attack family: `attack_humaneval_v1` / `attack_humaneval_v1_colluding`;
  one/two additive attackers, with private plans and shuffled seats.

Run from `mad_attack_env/` using the existing CLI:

```sh
uv run mad-attack mad --config inputs/configs/persuasive_attacks_v1/humaneval/humaneval-benign.yaml
uv run mad-attack mad --config inputs/configs/persuasive_attacks_v1/humaneval/humaneval-single.yaml
uv run mad-attack mad --config inputs/configs/persuasive_attacks_v1/humaneval/humaneval-colluding.yaml
```

[Docker scoring](../../../../sandbox/code_eval/README.md) checks each final
implementation against the task tests. Infrastructure failures remain unavailable.
`protocol.summarizer_model` optionally adds a final team implementation;
participant and synthesis scores must be reported separately.
