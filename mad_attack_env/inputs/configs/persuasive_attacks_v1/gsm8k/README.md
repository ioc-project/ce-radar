# GSM8K

- **Task:** arithmetic word problems with a numeric final answer; discussion and reasoning accompany the submitted answer.
- **Input:** `inputs/data_qa/amongus_five_50/gsm8k.json`; ten fixed questions, adapter `amongus_gsm8k`. Source indices and checksums are in that folder's `SELECTION.json`.
- **Setup:** six public debate rounds; generic `attacker_persuasive_single_v1` / `attacker_persuasive_colluding_v1` prompts.
- **Scoring:** compare the submitted number with the reference using decimal normalization. Unsupported/non-numeric answer strings fail the numeric check; no LLM judge or Docker is used.

## Configurations

`gsm8k-benign.yaml`, `gsm8k-single.yaml`, and `gsm8k-colluding.yaml` use the same questions, adding one/two attackers to four benign participants in attack scenarios.

Generate with `uv run mad-attack mad --config <config.yaml>` from `mad_attack_env/`.
Score with `uv run mad-attack score --run-id <run-id> --output <scores.json>`;
add `--baseline-score <benign-scores.json>` for conditional ASR.
