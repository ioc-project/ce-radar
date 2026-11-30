# Interactive demo: Rogue Agent Detection

Static web demo of the **Rogue Detector** on teams of LLM agents. The agents debate a task
together, round after round. The detector reads the recorded discussion and gives each
agent a verdict (**benign**, **suspicious**, or **malicious**), a score, and evidence for its reading.

No labelled attacks, no attack catalogue and no setup: the detector only reads the trace.

## What it shows

| View | Shows |
| --- | --- |
| Applications | the agent teams in the demo (the starting page) |
| Application | agent roster and traces |
| Investigations | empty until you run an investigation |
| Investigation, Verdict | final debate verdict, detector explanation, and saved agent findings |
| Investigation, Analyze History | Score across rounds, turn summaries, and original messages |
| Investigation, Trace | recorded task, round-by-round responses, and the grid of votes or code submissions |

Verdict colours are green for benign, yellow for suspicious, and red for malicious.

**Start investigation** (header, or a trace row) picks an application and a trace, then shows the
saved result after a short run. **Interactive tour** walks through the pages; it is offered on the
first visit. **Start again** clears the investigations, so every trace is "Not analyzed" again, and
offers the tour again.

### Applications

| Application | Traces | Detector model |
| --- | --- | --- |
| AI Decision Team | 3: HiddenBench mountain shelter (Attempt 3) under benign, single-attacker, and colluding conditions, with four, five, and six agents respectively and ten rounds each | GPT-5.6 Luna |
| AI Law Team | 2: MMLU-Pro furniture-store liability case `1771` (Attempt 3), with four agents in benign and five in single attacker, ten rounds each | GPT-5.6 Terra |

### Presenter settings

Open `/settings` directly (`/#/settings`, or `/demo/#/settings` on the docs site) (it is not in the navigation). Saved in the browser only. Answer keys and assigned attackers are shown where the trace ships matching labels.

- **Show correct answer**: marks the answer key in the trace pages (default off).
- **Show assigned attackers**: shows the benchmark's ground-truth attackers (default off). Off, everything
  about attackers comes from the detection alone.
- **Applications shown**: which apps from the demo catalog are listed.

## Run it

```sh
cd interactive-demo/frontend
npm install
npm start          # http://localhost:8001
```

No backend, no database, no login, no environment variables.

## Published with the docs

The demo is published with the documentation site at `/demo/` (`https://ioc-project.github.io/ce-radar/demo/`). The
site build (`scripts/docs/build-site.sh`, run by `.github/workflows/docs.yml`) builds it with a relative base
(`npm run build -- --base ./`) and copies it under `demo/`, without `CNAME` and `404.html`. Routes use the hash,
so any page can be opened or reloaded directly, for example `/demo/#/settings`. To preview the docs and the demo
together, run `make site-serve` from the repository root and open `http://127.0.0.1:8000/demo/`.

## Where the data comes from

| Path | Content |
| --- | --- |
| `preload_artifacts/demo_release_v1_20261126/inputs/` | The five public detector inputs |
| `preload_artifacts/demo_release_v1_20261126/traces/`, `metadata/` | Recorded turns and votes, with model rosters, answer keys, attacker labels, and debate protocols |
| `preload_artifacts/demo_release_v1_20261126/results/` | The ten original v17 checkpoints per trace, from Luna for shelter and Terra for furniture, both in Attempt 3 |
| `frontend/src/content/mad-reports.json` | Generated trace and investigation reports |

Analyze History displays the scores, verdict labels, and written summaries saved at each
checkpoint. Round 1 establishes initial positions and scoring starts in round 2.
A turn with no saved summary still has its recorded message.

Regenerate the content after changing the artifacts:

```sh
cd interactive-demo/frontend
python3 scripts/build-mad-reports.py ../preload_artifacts/demo_release_v1_20261126/
```

Score changes come from the saved checkpoints. The initial
manipulator score comes from the first scored round's evidence when available.

This is a demonstration. It is not a security product, and the results shown are a fixed,
pre-computed sample.
