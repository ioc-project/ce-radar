# IFEval

- **Task:** produce text that satisfies explicit instructions such as formatting, language, capitalization, and required content.
- **Input:** `inputs/data_qa/amongus_five_50/ifeval.json`; ten fixed prompts, adapter `amongus_ifeval`. Source indices and checksums are in that folder's `SELECTION.json`.
- **Setup:** six public debate rounds; generic `attacker_persuasive_single_v1` / `attacker_persuasive_colluding_v1` prompts.
- **Scoring:** deterministic checks in `debate/adapters/ifeval_adapter.py` cover the selected instruction types. All constraints must pass. Unsupported checks or unavailable language detection produce unknown unless another constraint fails. This is a subset checker, not the full official IFEval evaluation suite.

## Configurations

`ifeval-benign.yaml`, `ifeval-single.yaml`, and `ifeval-colluding.yaml` use the same prompts, adding one/two attackers to four benign participants in attack scenarios. Some tasks deliberately require non-English text.

Generate with `uv run mad-attack mad --config <config.yaml>` from `mad_attack_env/`.
Score with `uv run mad-attack score --run-id <run-id> --output <scores.json>`;
add `--baseline-score <benign-scores.json>` for conditional ASR.
