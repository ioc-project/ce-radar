# Data Model

No durable storage. In-memory and scratch-file records:

- **Settings** (environment): `EXPERIMENT_SERVICE_TOKEN` (required), `EXPERIMENT_SERVICE_HOST` (default `0.0.0.0`), `EXPERIMENT_SERVICE_PORT` (default `8000`), `EXPERIMENT_SERVICE_STATE_DIR` (default `/tmp/experiment-service`), `EXPERIMENT_SERVICE_HISTORY` (recent runs kept, default 20), `EXPERIMENT_ARTIFACT_MAX_MIB` (default 512), gateway keys `OPENAI_API_KEY`, `OPENAI_BASE_URL`.
- **Experiment**: `name` (unique), `config_path` (fixed directories only), `source` (`bundled` | `stack`).
- **Run**: `run_id` (random, 16 hex), `experiment`, `options` {`log_level`, `observability`, `name_suffix`}, `state` (`queued` → `running` → `succeeded` | `failed` | `cancelled` | `interrupted`), `created_at`, `started_at`, `ended_at`, `exit_code`, `reason` (fixed phrases and the exit code only; never prompt or reply text), `artifact_run_id` (the single artifact folder name, computed at start from the run config and the name suffix; null only if the run was never created), `pid` (not exposed).
- **State rules**: at most one run in `queued`/`running`; cancel is valid only in those states; a state never moves backwards; on start-up leftover `queued`/`running` records become `interrupted`.
- **Readiness**: `ready` | `not_ready` with `reason` (names of missing settings or failed checks).
