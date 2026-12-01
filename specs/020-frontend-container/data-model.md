# Data model: UI settings

Stateless feature: no stored data. The only entity is the set of settings the UI reads at start.

| Setting (stack `.env`) | Default | App key (`window.__RADAR_CONFIG__`) | Dev server equivalent |
| --- | --- | --- | --- |
| `IOCCE_UI_PORT` | `3000` | — (host port only) | `VITE_APP_CLIENT_PORT` (3000) |
| `IOCCE_UI_SCOPE_API_URL` | `http://localhost:8081` | `scopeApiUrl` | `VITE_SCOPE_API_URL` |
| `IOCCE_UI_MGMT_API_URL` | `http://localhost:9000/api` | `mgmtApiUrl` | `VITE_MGMT_API_URL` |
| `IOCCE_UI_STORE_NAMESPACE` | `ioc.ce.radar` | `storeNamespace` | `VITE_STORE_NAMESPACE` |
| `IOCCE_UI_CE_NAME` | `IOCCE_CE_NAME`, else `ioc-radar` | `ceName` | `VITE_CE_NAME` |
| `IOCCE_UI_POLL_INTERVAL_SECONDS` | `10` | `pollIntervalSeconds` | `VITE_POLL_INTERVAL_SECONDS` |

Validation (unchanged from `src/config.ts`): URLs lose their trailing slashes; empty values take the default; a
polling interval that is not a positive number takes the default.

Precedence in the app: `window.__RADAR_CONFIG__` value (non-empty) → `import.meta.env.VITE_*` → default.
