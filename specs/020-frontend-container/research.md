# Research: Detection UI delivered as a container of the stack

## R1. How the image serves a Vite static app

- **Decision**: two-stage Dockerfile: `node:22-alpine` runs `npm ci` and `npm run build`; the runtime stage is
  `nginxinc/nginx-unprivileged:1.31-alpine` serving `dist/` on port 8080 as user `nginx` (uid 101). The runtime stage runs `apk upgrade` at build: the base tag alone kept 20 HIGH/CRITICAL Alpine CVEs, none after the upgrade (Trivy, 2026-11-30).
- **Rationale**: the build output is static files; nginx is the standard static server, small and fast; the
  unprivileged image runs non-root out of the box (the detector service drops all capabilities and sets
  `no-new-privileges`; the UI service does the same). Both images are public.
- **Alternatives**: `vite preview` in a Node image (not meant for serving, larger image, Node at runtime); a custom
  Node static server (more code); the official `nginx` image (runs as root, needs extra changes).

## R2. Settings at container start ("the way the other components are configured")

- **Decision**: the compose file passes `IOCCE_UI_*` variables with defaults (as `ioc-radar/docker-compose.yml` does
  with `IOCCE_*`); an entrypoint script in `/docker-entrypoint.d/` (run by the nginx image before nginx starts)
  writes `runtime-config.js` (`window.__RADAR_CONFIG__ = {...}`) from them; `index.html` loads it before the app;
  `src/config.ts` reads it first, then `VITE_*`, then the defaults.
- **Rationale**: Vite inlines `VITE_*` at build time, so build args would need one image per environment;
  generating a small JS file at start is the common pattern for static SPAs and keeps one image. The dev server keeps
  working: `public/runtime-config.js` ships an empty config, so it falls back to `VITE_*`.
- **Alternatives**: build args (rebuild per setting, against FR-005); fetching `/config.json` before rendering (async
  start, more code); `envsubst` over the built bundle (fragile).
- **Value safety**: the script writes the values as JSON strings (escaped), never as raw JS, so a value cannot inject
  script.

## R3. Names of the settings

- **Decision**: `IOCCE_UI_PORT` (host, default 3000), `IOCCE_UI_SCOPE_API_URL` (default `http://localhost:8081`),
  `IOCCE_UI_MGMT_API_URL` (`http://localhost:9000/api`), `IOCCE_UI_STORE_NAMESPACE` (`ioc.ce.radar`),
  `IOCCE_UI_CE_NAME` (default `IOCCE_CE_NAME`, else `ioc-radar`), `IOCCE_UI_POLL_INTERVAL_SECONDS` (10).
- **Rationale**: the repository keeps the `IOCCE_` prefix for its settings (feature 013); the CE name follows the
  CE's own setting unless set apart, so both stay in step.

## R4. API addresses in the browser

- **Decision**: unchanged: the browser calls the published host ports (user decision, 2026-11-30). The SCOPE API
  answers `access-control-allow-origin: *`; the management API reflects the origin, so `http://localhost:3000` works
  like `http://localhost:8001`.
- **Alternatives**: an nginx proxy to the services on the compose network (declined by the user).

## R5. Readiness and ports in `make stack-up`

- **Decision**: a compose healthcheck (`wget -q --spider http://127.0.0.1:8080/`, BusyBox in the Alpine image) so
  `compose up --wait` waits for it; `ioc-radar-ui` added to `REQUIRED_SERVICES`, `3000:ioc-radar-ui` to
  `DEFAULT_PORTS`, the UI line to the endpoints table.
- **Rationale**: matches how the detector service is checked, started and listed.

## R6. SPA routes and caching

- **Decision**: `try_files $uri /index.html` (BrowserRouter routes load on reload); `runtime-config.js` and
  `index.html` sent with `Cache-Control: no-store`; hashed assets cached long; `X-Content-Type-Options`,
  `Referrer-Policy`, `X-Frame-Options` headers.
- **Rationale**: FR-004 (every address loads on direct access); a changed setting must not be cached (SC-003).
