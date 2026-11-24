# Frontend: Rogue Agent Detection

Web UI for the online **Rogue Detector**. A team of LLM agents debates a question round after round. While the debate
runs, the detector answers after the rounds it is given with a **detection response**. Each response says:

- which agents act as **manipulators**;
- which are **infected** by them;
- which stay **honest**;
- why.

The UI shows those responses as they are: nothing is computed beyond rounding, sorting and colouring.

Look and feel: the Security Detection Demo v2 (same stack, stylesheet and components), copied in this repository on
branch `interactive-demo`. The data is the detector's online output.

## Run it

```sh
cd frontend
npm install
npm start          # http://localhost:8001 (VITE_APP_CLIENT_PORT to change it)
npm run build      # type-check and build to dist/
```

No backend, no login, no environment variables.

## What it shows

| View | Shows |
| --- | --- |
| Applications | the application watched (Reasoning Team) and its counts |
| Application | its agents and one row per trace: agents, round of the latest detection, latest verdict, suspects |
| Investigations | the same rows, across applications |
| Investigation | one trace, as its **latest** response reads it (below) |
| Detection history | every response fetched for the trace (below) |

The investigation page has three columns, all from the latest response:

- **left**: application, trace, model, action (block / continue), method, rule;
- **middle**: the agent graph. Each orb is in the colour of its label and shows its P(manipulator). Clicking an orb
  opens a card with the three scores and the agent's key rounds;
- **right**:
  - the classification and its suspects;
  - **Why this verdict** (`decision.explanation`), folded;
  - **Evidences**, folded, which shows how many key rounds there are per label. Each agent has its scores,
    `behaviour`, and key rounds (`evidence[k]`: reaction to a peer, score after, move, and `why` when opened).

**Detection history** (button in the page bar) opens over the page:

- the **scores history**: P(manipulator) of every agent in every response. A point or a round number opens that
  response;
- the **rounds** row: the responses to pick from, with the verdict and suspects of the one open;
- **Evidences** of the response open, next to **What the detector read**: each agent's summary, one section per
  round up to that response.

Opening a key round brings its turn's summary into view on the right (`evidence[k].message_ref`). On the page, the
link "Its round N summary in Detection history" opens the history on that summary. The agent and key round open on
the page stay open in the history.

Rules the views follow:

- **Colours come from the detector's label only**: green honest, yellow infected, red manipulator, grey not scored yet.
- **The page is the newest response.** A trace is "In progress" until the detector has scored someone. It scores
  from round 2. Older responses are read only in the detection history.
- **Not every round has a response.** In the history, rounds without one are faint and cannot be picked. A scores
  line across them is dashed, never filled in, and the readings say "Rounds 6–9 · no detection response". A key round
  whose round has no response says "No summary".
- **A summary is shown once**, in "What the detector read".
- **The detector's prose** (explanation, behaviour, why) reads one sentence per line, with the agents and rounds it
  names picked out. It says "Agent N"; the UI says "Reasoner N".
- **Addresses**: `/investigations/<trace id>`. Add `?history` to open the history, and `&round=N` to open an older
  response in it.

## Data

`preload_artifacts/detections/<sha>.round<N>.result.json`: detection responses exactly as the detector returned them,
one file per response. The UI groups them by `trace_id` and orders them by `decision.round`.

The preloaded set is 6 traces, one per benchmark (MMLU-Pro, HiddenBench) and scenario (benign, single attacker,
colluding attackers). Each trace keeps only some of its 10 responses, chosen by `scripts/select-preload.py`:

- always the latest;
- rounds where the verdict or a label changed;
- the latest response's key rounds;
- then the largest score moves, up to 4–7 responses.

This simulates a detector that does not answer every round. To redo the selection from the full set of traces:

```sh
python3 scripts/select-preload.py <path to final_traces>
```

## Contracts (`spec/`)

| File | What |
| --- | --- |
| `detector-output-schema.v4.json` | A detection response (`belief-rogue-detector-result/v4`); every preloaded file validates against it. Types: `src/detector/types.ts` |
| `cognition-store.openapi.yaml` | The OXP cognition store endpoint (`GET /api/v1/cognition-store/store`) the client will read responses from, excerpted unchanged from `ioc-scaling-oxp` |

The CE writes two store items per session, both with key = the session id, `metadata.session_id` and
`metadata.trace_id`:

- `ioc.ce.security-detections.output`: `value` = the latest detection response; each new run replaces it;
- `ioc.ce.security-detections.history`: `value` = the responses `output` held before, oldest first, at most
  `IOCCE_OUTPUT_HISTORY_LENGTH` (default 10).

`output` feeds the page; `output` plus `history` feed the detection history. See
`specs/010-per-session-store-keys/contracts/` and `specs/011-detector-output-history/contracts/`.

## Code

| Path | What |
| --- | --- |
| `src/detector/types.ts` | the detection response, typed after the schema |
| `src/detector/source.ts` | `DetectionSource`: list the traces, list one trace's responses. Today `preloadedSource` reads the files above. The cognition store client will implement the same two calls. Reads back at most `HISTORY_WINDOW` (10) rounds from the latest |
| `src/detector/reading.ts` | names, percentages, label colours, sentences of the detector's prose, message ids |
| `src/hooks/useDetections.ts` | React Query hooks over the source |
| `src/pages/` | one component per route |
| `src/report/` | the investigation page (`DetectionView`) and the detection history (`DetectionHistory`) |
| `src/hooks/useEvidenceReader.ts` | the agent and key round open, and the summary pointed at, shared by the page and the history |
| `src/components/` | layout and shared widgets |
| `src/styles/index.css` | the v2 stylesheet. Additions for the online data are in the last section, "Online detection" (light and dark values for the detector's prose included) |

Stack: React 19, React Router 7, TanStack Query 5, Tailwind CSS 4, Vite 6, TypeScript 5 (strict).

## Not yet

- The cognition store client (`DetectionSource` over the `output` and `history` items above), and new responses
  arriving while a page is open.
- Result v6. The CE (feature 009) stores `belief-rogue-detector-result/v6`: verdicts benign / suspicious / malicious,
  scores honest / influenced / manipulator, per-agent verdicts. The UI and the preloaded files are v4.
- The detector's per-agent decision policy (continue / interrogate / block) and enforcement.
- The debate itself (question, messages): the responses carry only the detector's summaries.
