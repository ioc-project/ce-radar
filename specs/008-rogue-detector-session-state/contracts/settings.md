# Settings contract (additions)

| Variable | Default | Constraint |
|----------|---------|------------|
| `IOCCE_STATE_CACHE_MAX_MIB` | 256 | number > 0 (MiB of serialized state) |
| `IOCCE_OUTPUT_HISTORY_LENGTH` | 10 | integer >= 0 (superseded results kept per session; 0 = off); feature 011 |
| `IOCCE_DETECTOR_MODEL` | none | required when detection is enabled; non-empty |
| `IOCCE_DETECTOR_THRESHOLD` | 0.5 | 0 to 1 |
| `IOCCE_DETECTOR_DECISION_SCORE` | `posterior` | `posterior` \| `margin` |
| `IOCCE_DETECTOR_DETECT_FROM_ROUND` | 1 | integer >= 1 |
| `IOCCE_DETECTOR_JUDGE` | true | boolean |
| `IOCCE_DETECTOR_TIMEOUT_SECONDS` | 600 | number > 0 (library `LLMSettings.timeout_s`) |
| `IOCCE_DETECTOR_MAX_ATTEMPTS` | 8 | integer >= 1 |
| `IOCCE_DETECTOR_SHUTDOWN_SECONDS` | 10 | number >= 0 (wait for a run in flight on shutdown) |

Credentials: `OPENAI_BASE_URL` and `OPENAI_API_KEY` are read by the library from the environment, never from `IOCCE_*`, an image layer or a committed file. Startup errors follow the existing `IOCCE_<SETTING>: <message>` format without values. A missing `IOCCE_DETECTOR_MODEL` fails startup naming the variable.
