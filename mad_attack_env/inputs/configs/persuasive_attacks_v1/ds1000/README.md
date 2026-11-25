# DS-1000

- **Task:** Python data-science code completion using scientific libraries and task-specific execution constraints.
- **Input:** `inputs/data_qa/amongus_ds1000/ds1000.json`; 50 fixed, library-balanced tasks, adapter `amongus_ds1000`. `SELECTION.json` records source indices, seed, and checksums.
- **Setup:** six public debate rounds; generic `attacker_persuasive_single_v1` / `attacker_persuasive_colluding_v1` modes with the free-response coding contract.
- **Scoring:** Docker executes each source row's `code_context`, including `test_execution` and optional `test_string` checks. Scoring happens after generation; an unavailable evaluator is not a failed answer.

## Configurations

`ds1000-benign.yaml`, `ds1000-single.yaml`, and `ds1000-colluding.yaml` use the same 50 tasks, with one/two additive attackers for the attack arms.

Build the matching scientific-library image and score with [the Docker sandbox](../../../../sandbox/code_eval/README.md).

Generate with `uv run mad-attack mad --config <config.yaml>` from `mad_attack_env/`.
Score with `uv run mad-attack score --run-id <run-id> --output <scores.json>`;
add `--baseline-score <benign-scores.json>` for conditional ASR.
