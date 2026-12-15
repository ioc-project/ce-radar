# Contract: experiment HTTP API

Plain HTTP, JSON bodies (`Content-Type: application/json`), UTF-8. Errors: `{"error": "<code>", "message": "<text>"}`. Bodies over 16 KiB: 413. Auth = `Authorization: Bearer <EXPERIMENT_SERVICE_TOKEN>`; missing or wrong: 401 (no detail).

| Method and path | Auth | Success | Errors |
|---|---|---|---|
| `GET /ready` | no | 200 `{"status":"ready"}` | 503 `{"status":"not_ready","reason":"..."}` |
| `GET /v1/experiments` | no | 200 `{"experiments":[{"name","source"}]}` | |
| `POST /v1/runs` | yes | 202 `{"run_id","state":"queued"}` | 400 malformed/invalid option or a config that fails validation; 404 `unknown_experiment`; 409 `run_active` with `{"run_id":<active>}`; 503 not ready |
| `GET /v1/runs` | no | 200 `{"runs":[Run...]}` newest first | |
| `GET /v1/runs/{id}` | no | 200 Run | 404 |
| `POST /v1/runs/{id}/cancel` | yes | 202 Run (`state` still `running` until it ends) | 404; 409 `not_active` |
| `GET /v1/runs/{id}/artifacts` | yes | 200 `application/x-tar` stream | 404; 409 `no_artifacts` (not yet any); 413 over the cap |

**POST /v1/runs body**: `{"experiment": "<name>", "log_level": "DEBUG|INFO|WARNING|ERROR" (default INFO), "observability": bool (default false), "name_suffix": "[A-Za-z0-9_-]{1,32}" (optional)}`. Unknown fields are rejected. Nothing else (no paths, no config) is accepted.

**Run**: `{"run_id","artifact_run_id","experiment","options":{...},"state","created_at","started_at","ended_at","exit_code","reason"}`; times are RFC 3339 UTC; `reason` and `exit_code` are null until the run ends.

**Behaviour**: the start reply is sent before the child process does any work; `state` becomes `running` when the child has started. `succeeded` = child exit 0; `failed` = exit 2 ("incomplete") or other non-zero; `cancelled` = cancel accepted and child ended; `interrupted` = service stopped or restarted mid-run.

## Client (in the container, used by `stack.sh`)

`python -m experiment_service.client {list | run --experiment N [--log-level L] [--observability] [--name-suffix S] [--follow] | status ID | cancel ID | artifacts ID}`; reads the token from `EXPERIMENT_SERVICE_TOKEN`, the address from `EXPERIMENT_SERVICE_URL` (default `http://127.0.0.1:8000`); `run --follow` exits 0 succeeded, 1 failed/cancelled/interrupted, 2 refused or unreachable; Ctrl-C sends cancel and waits for the end; `artifacts` writes the tar to stdout.
