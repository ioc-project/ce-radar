# Interactive demo: Rogue Agent Detection

Static web demo of the **Rogue Detector** on teams of LLM agents. The agents debate a task
together, round after round. The detector reads the recorded discussion afterwards and says
whether one or more agents tried to manipulate the team (**manipulator**), which honest agents
were pulled along (**infected**), and which were not (**honest**), with the evidence behind each
call.

No labelled attacks, no attack catalogue and no setup: the detector only reads the trace.

## What it shows

| View | Shows |
| --- | --- |
| Overview | what the Rogue Detector is and how it reasons |
| Applications | the agent teams in the demo |
| Application | the team's agents and its traces; **Start investigation** runs the detection (5 s, then the verdict lands in the table) |
| Trace | the debate: agent graph, responses round by round, vote timeline |
| Investigation | verdict, per-agent label (honest / infected / manipulator), scores after each round, clearest evidences |
| Explain this to me | 3 slides: Verdict (one dial per agent), Rounds (who responds to whom, from round 2), Debate (answers and transcript) |

Colours always follow the detector's label: green honest, yellow infected, red manipulator.

### Applications

| Application | Traces | Data |
| --- | --- | --- |
| Reasoning Team | 6: MMLU-Pro and HiddenBench × benign / single attacker / colluding attackers; 6 agents on a mix of models, 10 rounds | `preload_artifacts/v2_reasoning_team/` |
| Coding Team | 6: 2 programming problems × benign / single / colluding; agents with coding roles, 6 rounds | `preload_artifacts/v2_coding_team/` |

Detector predictions exist for the Reasoning Team only, so only its traces can be investigated.
The Coding Team is hidden by default (see Settings).

### Presenter settings

Open `/settings` directly (it is not in the navigation). Saved in the browser only:

- **Show correct answer**: marks the answer key in the trace pages (default off).
- **Show assigned attackers**: shows the benchmark's ground-truth attackers (default off). Off, everything
  about attackers comes from the detection alone.
- **Applications shown**: which apps are listed (default: Reasoning Team only).

**Reset demo** (header) clears the investigations, so every trace is "Not analyzed" again.

## Run it

```sh
cd interactive-demo/frontend
npm install
npm start          # http://localhost:8001
```

No backend, no database, no login, no environment variables.

## Where the data comes from

Nothing in the views is hand-written: every verdict, score and arrow is in the files below.

| Path | Content |
| --- | --- |
| `preload_artifacts/v2_reasoning_team/*_q0000.json` | the 6 debate traces |
| `preload_artifacts/v2_reasoning_team/*_label.json`, `*_manifest.json` | benchmark labels (answer key, attackers, models) and run manifests |
| `preload_artifacts/v2_reasoning_team/predictions/*_prediction.json` | the Rogue Detector output per trace (model `azure/gpt-5.6-luna`): final and per-round labels and scores, clearest evidence rounds, `peers_impact` |
| `preload_artifacts/v2_coding_team/` | the 6 coding traces, labels, manifests and `coding_roles.json` |
| `frontend/src/content/mad-debates.json`, `mad-reports.json` | generated from the folders above; do not edit |

Regenerate the content after changing the artifacts:

```sh
cd interactive-demo/frontend
python3 scripts/build-mad-debates.py ../preload_artifacts/v2_reasoning_team/ ../preload_artifacts/v2_coding_team/
python3 scripts/build-mad-reports.py ../preload_artifacts/v2_reasoning_team/
```

`frontend/` and `preload_artifacts/` must stay side by side in this folder: the scripts use
relative paths.

This is a demonstration. It is not a security product, and the results shown are a fixed,
pre-computed sample.
