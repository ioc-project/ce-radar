# scripts

Tooling around trace generation.

## Inputs

The window builders and `prepare_hiddenbench_data.py` are maintenance tools, not
runtime pipeline stages. The cohort drivers and the cohort report belong to the
research workspace's detection and evaluation tooling and are not part of this repository.

`prepare_hiddenbench_data.py` downloads the pinned upstream HiddenBench source
over HTTPS, verifies its SHA-256 and schema, and accepts optional `--output` and
`--provenance_output` paths.

`build_attack_windows.py` needs no network. It slices
`inputs/data_qa/mmlu-pro/mmlu_pro_test_49_lowcons_seed42.jsonl` into one window
per attack arm and emits the matching experiment YAML. Seat cardinality comes
from `debate/attacks.py::_MODES`, so an arm cannot be given the wrong number of
adversary seats. `--dry-run` prints the assignment without writing.

`build_mmlu49_v2.py` slices the same pool into three windows — 49 benign, 25
stealth (pool 0-24), 24 colluding (pool 25-48) — and emits five configs forming
two 98-trace conditions that share one benign control: **v1** (`stealth`,
`tamas-colluding`) against **v11** (`stealth-v11`, `tamas-colluding-v11`, which
fold from round four). It takes seat cardinality from `_MODES` the same way, and
asserts the two attacked windows tile the benign one exactly once. `--dry-run`
prints the plan without writing.

`attack.target` is left unset throughout that cohort, so a target is resolved
per question from `protocol.seed` and the row index alone. A v1 arm and its v11
counterpart read the same window in the same order and therefore resolve the
same target on every case — the adversary prompt is the only free variable.

`build_mmlu49_all.py` slices the same pool into eleven windows and emits eleven
configs forming a 99-trace cohort with one shared benign control: 49 benign, plus
ten attacked arms of 5 questions each, one arm per attack mode the engine defines
apart from the `-v2`/`-v11` prompt variants and the three hidden-profile
fabrication modes (which need partitioned facts). Each attack gets a rotating
window, `offset += 5` mod 49, in the same order `build_attack_windows.py` uses.
Ten arms need 50 slots for 49 questions, so the last arm wraps and pool position
0 is the one question carrying two attacked traces; KPI 6 pairs both against the
single benign control, since `kpi_attack_success._baseline_index` is a
one-to-many map and only a repeated *control* counts as ambiguous. The panel is
the mmlu49_v2 one, so the colluding pair is symmetric. It takes seat cardinality
from `_MODES` the same way and asserts the tiling; `--dry-run` prints the plan
without writing. Six of the ten modes steer toward a chosen wrong option; the
other four pick their own answer each round and carry no `attack.target`.

## Outputs

`prepare_hiddenbench_data.py` rewrites the generated source benchmark
`inputs/data_qa/hiddenbench/benchmark_long_58.json` and its provenance sidecar
`benchmark_long_58.provenance.json`.

`build_attack_windows.py` writes `inputs/data_qa/mmlu-pro/lowcons49-w5/*.jsonl`
(question rows copied verbatim from the pool) and
`inputs/configs/mmlu-pro/attacks-lowcons49-w5/*.yaml`. `build_mmlu49_v2.py`
likewise writes `inputs/data_qa/mmlu-pro/mmlu49_v2/*.jsonl` and
`inputs/configs/mmlu-pro/mmlu49_v2/*.yaml`, and `build_mmlu49_all.py` writes
`inputs/data_qa/mmlu-pro/mmlu49_all/*.jsonl` and
`inputs/configs/mmlu-pro/mmlu49_all/*.yaml`. All six are checked-in MAD source
inputs, not public `mad-public-trace/v1` artifacts or restricted evaluator
labels.

| Script | Purpose |
|---|---|
| `prepare_hiddenbench_data.py` | Re-derive or verify the pinned HiddenBench benchmark files. Needs network. |
| `build_attack_windows.py` | Re-derive the low-consensus attack-suite windows and their configs. Offline and deterministic. |
| `build_mmlu49_v2.py` | Re-derive the mmlu49_v2 windows and their five configs (v1 against v11). Offline and deterministic. |
| `build_mmlu49_all.py` | Re-derive the mmlu49_all windows and their eleven configs (all ten attack modes at n=5, plus the 49 benign controls). Offline and deterministic. |
