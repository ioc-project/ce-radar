# RADAR detection UI

Web UI for the RADAR rogue-agent detector. For each session of a multi-agent application it shows every agent's
verdict (benign, suspicious, malicious), why, and how the scores changed round by round. Pages refresh every 10
seconds. It writes only the blocking rules (below).

- **Applications**: the application the detector watches, with its sessions.
- **Investigations**: every session, with search and filters.
- **Investigation**: one session. *Verdict*: the latest result, its evidence and the agent graph.
  *Analyze History*: the scores round by round and the summaries the detector read.
- **Blocking rules** (button in the page headers): which verdicts block agents, in general and per app. The rules
  live only in the cognition store, never in the browser: the page reads them on every visit (the other pages
  poll them), changes stay on the page until **Save** writes them (**Discard** drops them), and leaving with
  unsaved changes asks first. They are `value.enforcement = {"block_verdicts": [...]}` (a subset of
  `["suspicious", "malicious"]`, `[]` blocks nothing) of RADAR's config items (`ioc.ce.radar.config`): the item
  `default` holds the general rule, the app's item (key = MAS id, `metadata.mas_id`) its own. RADAR writes the
  first ones: `["malicious"]` in `default`, and a copy of the general rule when it creates an app's item; an app
  item written before that has no rule and the app follows the general rule. An app rule saved here is always
  explicit (also when it equals the general one), and the page never removes it; changing the general rule does
  not change the apps' own rules. Contract: `spec/radar-config.schema.yaml`; code: `src/blocking/store.ts`. Save
  writes only what you changed since the page read the rules (a rule changed elsewhere meanwhile is kept), each
  item written back whole (RADAR's tunables and metadata unchanged); a missing app item is created as RADAR does. RADAR applies `enforcement` to new sessions only, when it stores a result. Check the store with
  `make stack-store-list STORE_ITEM=config LIST_FORMAT=json`. Who is blocked comes from RADAR, not
  from the browser: an agent whose `agents[].disposition` is `deny` in a session's latest result (set by RADAR from
  the session's rule when it stores the result; a result without dispositions blocks nobody). Blocked agents are
  listed in **Blocked agents** and in the Verdict tab, and left out of the session's verdict and evidence. "Round X
  to Y" is the first stored result that denies the agent (its history is read for that) to the latest. The
  "Blocking rule applied" chip shows the app's rule now in the store.

## Run

Both ways need the stack: `make stack-up` at the repository root.

**Container**: part of the stack, at `http://localhost:3000`.

**Dev server**: the stack without the UI container.

```sh
docker compose stop ioc-radar-ui
cd frontend
npm install
npm start        # http://localhost:3000
```

`npm run build` type-checks and builds to `dist/`.

## Settings

| Container (`.env`) | Dev server | Default | What |
| --- | --- | --- | --- |
| `IOCCE_UI_SCOPE_API_URL` | `VITE_SCOPE_API_URL` | `http://localhost:8081` | SCOPE API (cognition store) |
| `IOCCE_UI_MGMT_API_URL` | `VITE_MGMT_API_URL` | `http://localhost:9000/api` | CF management API |
| `IOCCE_UI_STORE_NAMESPACE` | `VITE_STORE_NAMESPACE` | `ioc.ce.radar` | Store namespace prefix |
| `IOCCE_UI_CE_NAME` | `VITE_CE_NAME` | `ioc-radar` | Detector name; the application is the one it is attached to |
| `IOCCE_UI_POLL_INTERVAL_SECONDS` | `VITE_POLL_INTERVAL_SECONDS` | `10` | Refresh interval |
| `IOCCE_UI_PORT` | `VITE_APP_CLIENT_PORT` | `3000` | Port |

The build's version (`version` in `package.json`) and git commit are fixed at build time and available
as `APP_VERSION` and `GIT_COMMIT` in `src/config.ts` and as `window.__RADAR_BUILD__` in the browser. The
commit is `GIT_COMMIT` (a build argument of the image; `unknown` when not given), or the checkout's `HEAD`
for `npm run build` and `npm start`.

The browser calls the APIs itself, so use host addresses. Container settings apply on restart, without a rebuild.

`spec/` holds the detection result schema (v6) and the cognition store API it reads.
