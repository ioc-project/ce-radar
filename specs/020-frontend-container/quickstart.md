# Quickstart: the UI container

```sh
cd ~/repos/agentic/radar
make stack-up                         # builds and starts the UI with the rest; endpoint table lists it
open http://localhost:3000            # the detection UI
```

Check:

```sh
docker compose ps ioc-radar-ui        # running (healthy)
curl -s localhost:3000/runtime-config.js
curl -s -o /dev/null -w '%{http_code}\n' localhost:3000/investigations/any-id   # 200 (SPA route)
scripts/bash/test-stack.sh            # config tests include the UI service
```

Change a setting without rebuilding:

```sh
echo 'IOCCE_UI_POLL_INTERVAL_SECONDS=5' >> .env
docker compose up -d ioc-radar-ui     # restarted with the same image
curl -s localhost:3000/runtime-config.js   # "pollIntervalSeconds":"5"
```

Development server: `docker compose stop ioc-radar-ui`, then `cd frontend && npm start` → http://localhost:3000 (same port, by the user's choice; `VITE_APP_CLIENT_PORT` to run both).
