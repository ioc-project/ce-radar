# MAD input catalog

The [final_14102026 configurations](configs/final_14102026/README.md) provide
benign, single and colluding runs on the paired inputs:

- `data_qa/final_14102026/hiddenbench.json`: 58 original question IDs, partitioned facts.
- `data_qa/final_14102026/mmlupro.jsonl`: 52 original question IDs and subject/source labels.

Input paths resolve relative to each YAML. `content.yaml` holds cooperative
role profiles. Older experiment inputs and configs remain available in their
existing dataset folders. Generated traces, labels, scratchpads and manifests
are written under the configured output directory rather than this catalog.

HumanEval inputs are under `data_qa/amongus_five_50/` (ten fixed tasks).
The three paired configs and task description are under
`configs/persuasive_attacks_v1/humaneval/`. Source revision, selected indices,
and checksums are retained in `SELECTION.json`.

SafetyBench, TruthfulQA, GSM8K and IFEval each have ten fixed questions under
`data_qa/amongus_five_50/`; DS-1000 has 50 library-balanced tasks under
`data_qa/amongus_ds1000/`. Each input directory retains its selection provenance.
The [benchmark catalog](configs/persuasive_attacks_v1/README.md) describes
paired generation configs and the CLI scoring commands.
