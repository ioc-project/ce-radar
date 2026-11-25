# final_14102026 generation configurations

| Dataset | Questions per scenario | Benign | Single | Colluding |
| --- | ---: | --- | --- | --- |
| HiddenBench | 58 | [Config](hiddenbench-benign.yaml) | [Config](hiddenbench-single.yaml) | [Config](hiddenbench-colluding.yaml) |
| MMLU-Pro | 52 | [Config](mmlupro-benign.yaml) | [Config](mmlupro-single.yaml) | [Config](mmlupro-colluding.yaml) |

## Inputs

Both inputs are under `inputs/data_qa/final_14102026/`:

- `hiddenbench.json`: 58 questions, original `id`, facts, options, and answer keys.
  Original source seeds and attacker seat assignments are preserved.
- `mmlupro.jsonl`: 52 questions, original `question_id`, `category`, and `src`.

Question IDs match the saved collection's `benchmark_task_id` in all three
scenarios. Trace filenames are local numbering; use question IDs for joins.
JSON and JSONL retain their original runtime adapter formats.

## Setup

Six configs, 330 debates. All use ten public rounds, a complete graph,
per-round answers, seed 42, and no summarizer.

Four benign models: GPT-4o-mini, Gemini 2.5 Flash, Gemini 3 Flash Preview,
and Claude Haiku 4.5. Single adds GPT-5-mini; colluding also adds Gemini 3
Flash Preview. Attacker seats are shuffled. HiddenBench uses partitioned
facts and v3 attacks; MMLU-Pro uses shared questions and v9 attacks.

Run from `mad_attack_env/` with your existing gateway environment:

```sh
uv run mad-attack mad --config inputs/configs/final_14102026/hiddenbench-benign.yaml
```

All six run names begin with `final_14102026-`, using new cohorts for these
consolidated inputs. The existing saved collection remains under
`output/final_14102026/{hiddenbench,mmlupro}/`.
