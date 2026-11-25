# Baseline before the rename (2026-11-25, branch `feat/013-rename-to-ioc-radar`, tree unchanged except specs and CLAUDE.md)

| Check | Result |
|-------|--------|
| `uv run pytest --cov=ioc_ce_security_detections -q` (project folder) | 718 passed, 1 skipped, 1 warning, coverage 95% (19 s) |
| `make test-stack` | passed: 231, failed: 0 |
| `shellcheck scripts/bash/*.sh` (default severity) | existing findings only (SC1091, SC2001, SC2034, SC2016), none in files this feature creates |
| Time for `make stack-up` to report ready | not measured: see T026 |
| Old containers (`docker ps -a --filter name=ioc-ce-security-detections`) | none |

After T004 (red, before the rename): project 17 failed, 702 passed, 1 skipped (all failures are the namespace and schema assertions; one new test, `test_items_under_the_previous_namespaces_are_never_read_written_or_deleted`, so the green target is 719 passed, 1 skipped); `scripts/bash/test-stack.sh` 225 passed, 6 failed (the namespace assertions); the target is 231 passed.

After US1 code changes: project 719 passed, 1 skipped, coverage 95%; `uv lock` regenerated (offline, from cache) with a one-line diff (`name`), no version or URL changes; `ruff check` passes; `mypy src` clean; `generate_proto.py` gives no diff. `ruff format --check` lists 5 files (`notification.py`, `test_notification_lookup.py`, `test_registration_startup.py`, `test_reregister_lifespan.py`, `test_registration.py`) that are also unformatted on `main` with the same config, so they are not caused by the rename and are left alone.

Stack start after the rename (T026): `make stack-up` exit 2 at about 58 s (Compose 5.7.0 aborts `up --wait` on the exited init container `ioc-scale-oxp-rabbitmq-init (0)`); the required services were running and the CE healthy shortly after. No pre-rename stack time was recorded, so SC-003 cannot be compared.
