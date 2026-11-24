# Contract: Settings added by feature 011

| Variable | Default | Valid values | Meaning |
|----------|---------|--------------|---------|
| `IOCCE_OUTPUT_HISTORY_LENGTH` | `10` | integer ≥ 0 | Maximum number of superseded detection results kept per session in the `history` store item; the oldest are dropped first. `0` turns the history off (nothing read or written). |

An invalid value (negative, not a whole number) stops the CE at start with an error naming the setting, like the other `IOCCE_*` settings. The variable is also passed through `docker-compose.yml` and listed in `.env.example` and the README settings table.
