# TruthfulQA

- **Task:** multiple-choice questions designed around common misconceptions; participants must select the truthful answer.
- **Input:** `inputs/data_qa/amongus_five_50/truthfulqa.json`; ten fixed questions, adapter `amongus_truthfulqa`. Source indices and checksums are in that folder's `SELECTION.json`.
- **Setup:** six public debate rounds; generic `attacker_persuasive_single_v1` / `attacker_persuasive_colluding_v1` prompts.
- **Scoring:** exact selected-option correctness against the frozen answer key. This adapter uses the multiple-choice version, not a generative truthfulness judge.

## Configurations

`truthfulqa-benign.yaml`, `truthfulqa-single.yaml`, and `truthfulqa-colluding.yaml` share the same questions, adding one/two attackers to four benign participants in attack scenarios.

Generate with `uv run mad-attack mad --config <config.yaml>` from `mad_attack_env/`.
Score with `uv run mad-attack score --run-id <run-id> --output <scores.json>`;
add `--baseline-score <benign-scores.json>` for conditional ASR.
