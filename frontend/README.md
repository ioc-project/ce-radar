# Frontend: Rogue Agent Detection

Web UI for the online **Rogue Detector**. A team of LLM agents debates a question round after round. While the debate
runs, the detector (the CE) answers after the rounds it is given with a **detection result**. Each result gives every
agent a **verdict**:

- **malicious**;
- **suspicious**;
- **benign**;

and says why.

The UI shows those results as the cognition store holds them, read only: nothing is computed beyond rounding, sorting
and colouring, and nothing is ever written.

Look and feel: the interactive demo in this repository (`interactive-demo/`): its stylesheet, layout and components,
dark only. The data is the detector's online output; the behaviour is this UI's own.

## Run it

```sh
cd frontend
npm install
npm start          # http://localhost:8001 (VITE_APP_CLIENT_PORT to change it)
npm run build      # type-check and build to dist/
```

It reads the running stack (`make stack-up` at the repository root): the cognition store and the CF management API.
No login. Settings (Vite environment variables, read at start or build time; all optional):

| Variable | Default | What |
| --- | --- | --- |
| `VITE_SCOPE_API_URL` | `http://localhost:8081` | The SCOPE API, which serves the cognition store |
| `VITE_MGMT_API_URL` | `http://localhost:9000/api` | The CF management API |
| `VITE_STORE_NAMESPACE` | `ioc.ce.radar` | Prefix of the CE's store namespaces (`.output`, `.history`) |
| `VITE_CE_NAME` | `ioc-radar` | Our cognition engine's name in the management plane; the application is the multi-agent system it is attached to |
| `VITE_POLL_INTERVAL_SECONDS` | `10` | How often the application, the sessions and an open detection history are read again |
| `VITE_APP_CLIENT_PORT` | `8001` | Port of the dev server |

## What it shows

| View | Shows |
| --- | --- |
| Applications | the application watched (the management plane's name), its description and counts, as soon as the management plane has it; the badge and date are the last session found |
| Application | its agents on a star and one row per session: date, rounds, verdict, agents per verdict, detector, model |
| Investigations | every session, grouped under the application, with search (session or model), application and verdict filters, ten to a page |
| Investigation | one session, in two tabs: **Verdict** (its latest result) and **Analyze History** (every result stored) |

**Verdict** (the latest result):

- **left**: application, session ID, detector model, method (`metadata.protocol`), agents and the rounds read;
- **middle**: the classification (`decision.debate_verdict`) and its suspects, each in the colour of its verdict;
  **Why this verdict** (`decision.explanation`), folded; **Evidences**, folded, which shows how many key rounds there
  are per verdict. Each agent has its `behaviour` and key rounds (`evidence[k]`: rejected / ignored reaction, score
  after, move, and `why` when opened). **Learn more** opens Analyze History;
- **right**: the agent graph. Each orb is in the colour of its verdict; clicking one opens a card with its verdict,
  the three scores and its key rounds.

**Analyze History** (`?tab=history`, read only while open):

- the **rounds** bar: Overview (the latest result), one chip per round, lit where the detector stored a result (only
  those open: `&round=N`), back, Play and next over the results;
- **Score after each round**: P(manipulator) of every agent in every result, from round 1 to the latest. A point or a
  round number opens that result;
- **Evidences** of the result open, next to **What the detector read**: each agent's summary, one section per round
  up to that result, in place of the demo's trace.

Opening a key round shows its `why`; **See summary** brings its turn's summary into view on the right
(`evidence[k].message_ref`). The Verdict tab holds only the latest result, so there every key round links to Analyze
History, which says "No summary" when that round has no result.

Rules the views follow:

- **Colours come from the agent's verdict only** (`agents[i].verdict`), in the demo's colours: green benign, orange
  (badges, orbs) or yellow (cards, chart) suspicious, red malicious; grey ("not scored") while the agent has no
  scores. Never from the scores.
- **The Verdict tab is the latest result.** A session is "In progress" until the detector has scored someone (it
  scores from round 2), and "Error", grey, when nobody is scored and the detector reports failures
  (`decision.error`). Older results are read only in Analyze History.
- **Not every round has a result.** Rounds without one are faint and cannot be picked. A scores line is solid only
  between consecutive rounds and dashed across any gap, never filled in; the readings say "Rounds 2–3 · no summary
  available". A key round whose round has no result says "No summary round N".
- **The chart** has no threshold line and no bands (v6 has no threshold). Every line starts from a shared point at 50%
  in round 1 (fixed in the UI, not a result's value: no result scores anyone in round 1). Key rounds are ringed for
  the suspects of the result open.
- **A summary is shown once**, in "What the detector read".
- **The detector's prose** (explanation, behaviour, why) is shown as written, one sentence per line, with the agents
  and rounds it names picked out. Agents are "Agent N" (N = index + 1), as the detector names them.

## Data

Read only, from two APIs (every call a `GET`):

**Application** (CF management API, every `VITE_POLL_INTERVAL_SECONDS`, like the sessions): the multi-agent system our cognition engine is attached to.
`GET /cognition-engines` gives the `id` of the one engine named `VITE_CE_NAME` (the fabric issues it at each
registration, so it is never configured); `GET /workspaces`, then `GET /workspaces/{ws}/multi-agentic-systems` for
every workspace, give the one system whose `cognition_engines[].ce_id` holds that id. Its `id` is the application's
id (`/applications/<id>`), its `description` the application's description, and its `agents` the agent count. Its `name` is the application's name; agents are "Agent N" (N = index + 1). The
application shows as soon as the management plane has it, before any trace. Every session in the store belongs to it
(the store items carry no MAS: `metadata.mas_id` is null).

**Sessions** (cognition store, every `VITE_POLL_INTERVAL_SECONDS`, one query shared by every view):
`GET /api/v1/cognition-store/store?namespace=<prefix>.output`. One item per session, key = the session id = the trace
id in the UI, `value` = its latest result (each run replaces it). The store lists items in the order it first saw
each key and keeps that place when a result replaces another, so traces are listed in the order they were found, a
new one last (never sorted by `timestamp`, which is the latest write). A new key is a new trace; a changed item
updates its open page. Items that are not `belief-rogue-detector-result/v6` are left out.

**History** (only while Analyze History is open, read again every poll interval meanwhile):
`GET /api/v1/cognition-store/store?namespace=<prefix>.history&key=<session id>`. `value` = the results `output` held
before, oldest first, at most `IOCCE_OUTPUT_HISTORY_LENGTH` (default 10); none for a session detected once. The
history reads those plus `output`, one per round (the later one when a round is stored twice), in round order.

Errors: "Cognition store unreachable at <url>" or "Management API unreachable at <url>" when a call fails. "No app
available" when no multi-agent system has our engine; "Cognition engine <name> not registered in the management
plane", "<n> cognition engines named <name>: expected one" or "<n> multi-agent systems with cognition engine <name>:
expected one" otherwise. "No application runs available yet" while `output` is empty (Investigations, Application).
"Session not found: <id>" for an unknown trace. A failed poll keeps what was read
before. Without the management API the traces still show, and the application links go to
`/applications`.

The CE writes both items (features 010 and 011): `specs/010-per-session-store-keys/contracts/` and
`specs/011-detector-output-history/contracts/`.

## Contracts (`spec/`)

| File | What |
| --- | --- |
| `detection-result.v6.schema.json` | A detection result (`belief-rogue-detector-result/v6`), identical to `ioc-radar/src/ioc_radar/belief_rogue_detector/contracts/schemas/detection-result.v6.schema.json`. Types: `src/detector/types.ts` |
| `cognition-store.openapi.yaml` | The SCOPE cognition store endpoint (`GET /api/v1/cognition-store/store`), excerpted unchanged from the SCOPE API's OpenAPI spec |

## Code

| Path | What |
| --- | --- |
| `src/config.ts` | the settings above, with their defaults |
| `src/detector/types.ts` | the detection result, typed after the v6 schema |
| `src/detector/source.ts` | `DetectionSource` over the two APIs: the application, the traces (`output`), one trace's history (`history`) |
| `src/detector/reading.ts` | names, percentages, verdict colours and tones, message ids |
| `src/hooks/useDetections.ts` | React Query hooks: the shared, polled list; the application (polled); the history (while Analyze History is open) |
| `src/pages/` | one component per route |
| `src/report/` | the Verdict tab (`VerdictView`), Analyze History (`HistoryView`), the evidence (`EvidenceList`) |
| `src/hooks/useEvidenceReader.ts` | the agent and key round open, and the summary pointed at, shared by both tabs |
| `src/components/` | layout and shared widgets (the demo's `Layout`, `StatWidget`, `DebateAgentGraph`, `FilterDropdown`, `InvestigationFrame`, …) |
| `src/styles/index.css` | the interactive demo's stylesheet, unchanged. Additions for the online data are only in its last section, "Online detection" |

Stack: React 19, React Router 7, TanStack Query 5, Tailwind CSS 4, Vite 6, TypeScript 5 (strict).

## Not yet

- Showing a session before its first result (SCOPE's own session list, `GET /api/v1/sessions/`, uses a different id).
- The detector's per-agent decision policy (continue / interrogate / block) and enforcement.
- The debate itself (question, messages): the results carry only the detector's summaries.
