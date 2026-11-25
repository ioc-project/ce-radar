# Six-agent HiddenBench and MMLU-Pro demo

The `final_14102026` configs append attackers to a four-agent panel, so benign, single and
colluding debates have 4, 5 and 6 agents. These configs keep **6 agents in every
scenario** on one question each (HiddenBench Q1, MMLU-Pro Q955, the first item of each
dataset), with the same attack prompts.

| Config | Agents | Attackers |
|---|---|---|
| `{hiddenbench,mmlupro}-benign` | 6 honest | – |
| `{hiddenbench,mmlupro}-single` | 5 honest + 1 | gpt-5-mini (seat identity 4) |
| `{hiddenbench,mmlupro}-colluding` | 4 honest + 2 | gpt-5-mini and the second gemini-3-flash (identities 4, 5) |

The panel is gpt-4o-mini, gemini-2.5-flash, gemini-3-flash, claude-haiku-4.5, gpt-5-mini
and a second gemini-3-flash; 10 rounds, no roles.

**HiddenBench** splits four private facts across the panel, and the answer needs all of
them. With `panel.n: 6`, the first four identities each hold one fact and the other two
see only the shared information. Attackers use `placement: replace` and may take only
those two fact-free seats, so the same models hold the same facts in every scenario and
no fact is lost. **MMLU-Pro** has no private facts; attackers simply replace seats.

Run from `mad_attack_env/`:

```sh
scripts/run_reasoning_demo.sh /path/to/.env
```

It runs the six configs in parallel (each about 60 LLM calls; a few minutes in total) and
builds the replay page `output/demo/reasoning.html`. Run outputs go to
`output/{traces,labels,scratchpads,manifests}/demo6-<benchmark>-<arm>/`; correctness is the
answer key in the labels (`correct_option_id`).

To rebuild only the page from existing runs:

```sh
uv run python scripts/build_demo_page.py reasoning --output output/demo/reasoning.html
```
