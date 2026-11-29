# Contract: configuration reference page and its check

## Page format (`docs/configuration/index.md`)

- Settings are listed in Markdown tables under `##` headings by group (for example Service, SCOPE and sessions, CFN, Detector, Store).
- The first column header is `Setting`; each cell holds exactly one environment variable in backticks, `` `IOCCE_NAME` ``.
- Columns: `Setting | Meaning | Default | Notes`. Default is the literal default or `required`.
- A final heading `## Retired settings` holds the settings the service ignores with a notice; its table is not checked against `Settings`.
- Variables outside the `IOCCE_` prefix (`OPENAI_BASE_URL`, `OPENAI_API_KEY`) are described in a prose section titled `Model credentials` and are not in a table.

## Check (`scripts/docs/check-config-reference.py`)

**Input**: the page above; `ioc_radar.config.Settings` and `ioc_radar.config.ENV_PREFIX`.
**Run by**: `scripts/bash/check-config-reference.sh` (`uv run --project ioc-radar python scripts/docs/check-config-reference.py`), `make ci-docs`, the `check` job of `docs.yml`.

| Outcome | Exit | Output |
|---------|------|--------|
| Sets equal | 0 | one line: count of settings checked |
| Missing from page | 1 | `missing from docs/configuration/index.md: IOCCE_A, IOCCE_B` |
| Unknown on page | 1 | `not read by the service: IOCCE_X` |
| Page unreadable or no `Setting` table | 2 | a message naming the problem |

The output never prints setting values; the check does not read the environment or `.env`.

## Self-test (`scripts/bash/test-check-config-reference.sh`)

Runs the Python check against three fixture pages in a temporary directory (the script accepts the page path as an optional argument, default the real page): complete (exit 0), one setting removed (exit 1, names it), one invented setting added (exit 1, names it). Prints nothing on success when run by `make`, as the other self-tests do.
