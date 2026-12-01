# Contract: runtime configuration of the UI container

## Input: container environment

`IOCCE_UI_SCOPE_API_URL`, `IOCCE_UI_MGMT_API_URL`, `IOCCE_UI_STORE_NAMESPACE`, `IOCCE_UI_CE_NAME`,
`IOCCE_UI_POLL_INTERVAL_SECONDS` (all optional; set by `frontend/docker-compose.yml` from the stack's `.env`).

## Output: `GET /runtime-config.js`

Written once at container start, before nginx serves, to the web root; served with `Cache-Control: no-store`.

```js
window.__RADAR_CONFIG__ = {"scopeApiUrl":"http://localhost:8081","mgmtApiUrl":"http://localhost:9000/api","storeNamespace":"ioc.ce.radar","ceName":"ioc-radar","pollIntervalSeconds":"10"};
```

- Every value is a JSON string (escaped); an unset or empty variable is written as `""`.
- The development server serves `frontend/public/runtime-config.js` (`window.__RADAR_CONFIG__ = {};`).

## Consumer: `frontend/src/config.ts`

For each key, a non-empty runtime value wins over the matching `VITE_*` value, which wins over the default.

## Other routes

- `GET /` and any path without a file (`/applications`, `/investigations/<id>?tab=history`, …) → `index.html`
  (status 200).
- Hashed assets under `/assets/` → long cache; `index.html` → `no-store`.
