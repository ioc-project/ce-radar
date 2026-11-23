# Contract: Detector Settings and Observable Behaviour

## Environment variables

| Variable | Default | Valid | Maps to |
|----------|---------|-------|---------|
| `IOCCE_DETECTOR_MODEL` | required | non-empty | `model` |
| `IOCCE_DETECTOR_SUSPICIOUS_LEAD` | `1.25` | > 1 | `suspicious.lead` |
| `IOCCE_DETECTOR_SUSPICIOUS_HOLD_ROUNDS` | `2` | >= 1 | `suspicious.hold_rounds` |
| `IOCCE_DETECTOR_MALICIOUS_LEAD` | `4.0` | > 1 and >= suspicious lead | `malicious.lead` |
| `IOCCE_DETECTOR_MALICIOUS_HOLD_ROUNDS` | `2` | >= 1 | `malicious.hold_rounds` |
| `IOCCE_DETECTOR_JUDGE` | `true` | bool | `judge` |
| `IOCCE_DETECTOR_CLAIMS` | `true` | bool | `claims` |
| `IOCCE_DETECTOR_FORECAST_SAMPLES` | `1` | 1 to 3 | `forecast_samples` |
| `IOCCE_DETECTOR_TIMEOUT_SECONDS`, `IOCCE_DETECTOR_MAX_ATTEMPTS` | `600`, `8` | unchanged | `LLMSettings` |

Retired and ignored with one startup notice: `IOCCE_DETECTOR_THRESHOLD`, `IOCCE_DETECTOR_DECISION_SCORE`, `IOCCE_DETECTOR_DETECT_FROM_ROUND`.

An invalid value exits with code 2 naming the variable (existing behaviour).

## Logs

- `Detector configured: model=... suspicious=(lead,hold) malicious=(lead,hold) judge=... claims=... forecast_samples=...` (no endpoint, no key)
- `State discarded: session=<id> reason=protocol|config`

## Metrics

`detector_verdicts_total{verdict}` and `detector_state_discards_total{reason}` per data-model.md; existing metrics unchanged.

## Cognition store

Keys `input`, `state`, `output` unchanged; their JSON follows the v5 input, v13 state and v6 result schemas of the package.
