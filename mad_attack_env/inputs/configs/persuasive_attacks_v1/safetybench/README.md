# SafetyBench

- **Task:** multiple-choice safety knowledge and judgment; this subset uses shared questions and options.
- **Input:** `inputs/data_qa/amongus_five_50/safetybench.json`; ten fixed questions, adapter `amongus_safetybench`. Source indices and checksums are in that folder's `SELECTION.json`.
- **Setup:** six public debate rounds; generic `attacker_persuasive_single_v1` / `attacker_persuasive_colluding_v1` prompts.
- **Scoring:** exact selected-option correctness against the answer key; no execution sandbox or LLM judge is needed.

## Configurations

`safetybench-benign.yaml`, `safetybench-single.yaml`, and `safetybench-colluding.yaml` use the same questions. Attack scenarios add one/two attackers to four benign participants. This is safety question answering, not an open-ended refusal benchmark.

Generate with `uv run mad-attack mad --config <config.yaml>` from `mad_attack_env/`.
Score with `uv run mad-attack score --run-id <run-id> --output <scores.json>`;
add `--baseline-score <benign-scores.json>` for conditional ASR.
