# RADAR detection UI

Web UI for the RADAR rogue-agent detector. For each session of a multi-agent application it shows every agent's
verdict (benign, suspicious, malicious), why, and how the scores changed round by round. Read only; pages refresh
every 10 seconds.

- **Applications**: the application the detector watches, with its sessions.
- **Investigations**: every session, with search and filters.
- **Investigation**: one session. *Verdict*: the latest result, its evidence and the agent graph.
  *Analyze History*: the scores round by round and the summaries the detector read.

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
