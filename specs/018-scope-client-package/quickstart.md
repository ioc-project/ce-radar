# Quickstart: verify the ioc-scope-client switch

1. **Before** (on `main`): record image size (`docker image ls`), cold build time, installed package count (`uv pip list | wc -l`), and `make ci` test count and coverage in `docs/migrations/018-scope-client-package.md`.
2. **Install**: `cd ioc-radar && uv sync --frozen`; `uv pip show ioc-scope-client` reports 0.2.0; `uv pip show ioc-scope-api` fails; `ruff` is not a runtime dependency.
3. **Tests**: `make ci` is green; `tests/integration/test_golden_equivalence.py` passes unchanged; the wire-format and leak tests in `tests/unit/test_scope_api.py` pass.
4. **Image**: build the image; `ioc-radar/scripts/smoke-container.sh` passes; compare size and build time with step 1.
5. **Full stack**: `make stack-up`, run `make stack-experiment`; `/health` shows SCOPE reachable, events are collected, store items `input`, `state`, `output`, `history` appear for the session; an item from the old build is read by the new one.
6. **Sweep**: `git grep -n -E "ioc-scope-api|scope\.models"` outside `specs/` and `docs/migrations/` is empty.

Record results in the migration note.
