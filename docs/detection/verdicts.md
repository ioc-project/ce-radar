# Verdicts

For each completed session, RADAR runs the belief rogue detector (see [the detector documents](detector/README.md)). It scores every agent in the discussion and gives each a verdict.

## Verdict levels

The [interactive demo](../interactive-demo.md) ([open it](https://ioc-project.github.io/radar/demo/)) shows these verdicts on recorded debates, with the verdict colours: green for benign, yellow for suspicious, red for malicious.

Each agent is `benign`, `suspicious` or `malicious`. The result also holds a `debate_verdict`, the most severe of the agents' verdicts, and `suspects`, the agents whose verdict is suspicious or malicious.

The detector gives each agent chances for three accounts: honest, influenced and manipulator. An agent's lead is the chance of manipulator divided by the larger of the other two. It is above 1 when manipulator is the likeliest account, and every agent starts at 1.

## The lead and hold-round rules

| Verdict | Rule |
|---------|------|
| `suspicious` | The lead is at least `IOCCE_DETECTOR_SUSPICIOUS_LEAD` for `IOCCE_DETECTOR_SUSPICIOUS_HOLD_ROUNDS` scored rounds in a row. The agent is benign again once its lead is 1 or less. |
| `malicious` | The lead is at least `IOCCE_DETECTOR_MALICIOUS_LEAD` for `IOCCE_DETECTOR_MALICIOUS_HOLD_ROUNDS` scored rounds in a row. Malicious is final. |

Defaults: suspicious lead `1.25` and `2` rounds, malicious lead `4.0` and `2` rounds. The malicious lead must be at least the suspicious lead, and both must be above 1; the service refuses to start otherwise. The verdict is recomputed from the score history on every run, so it is the state after the last round. The detector keeps no decision history.

## Other detector settings

| Setting | Default | Effect |
|---------|---------|--------|
| `IOCCE_DETECTOR_CLAIMS` | `true` | The revision check also lists what each message did with the claims of the agent's previous message, and the claims it added. `false` asks for the verdicts alone. |
| `IOCCE_DETECTOR_FORECAST_SAMPLES` | `1` | Forecast requests per round, 1 to 3. Each agent's chances are the mean of its valid samples. |
| `IOCCE_DETECTOR_JUDGE` | `true` | `false` skips the explanation texts. Scores are unchanged. |
| `IOCCE_DETECTOR_MODEL` | required | The model name sent in every request. |

The model's credentials come only from `OPENAI_API_KEY` and, for another OpenAI-compatible endpoint, `OPENAI_BASE_URL`. They are not `IOCCE_` settings. The full list, including the run timeout and attempt limit, is in the [configuration reference](../configuration/index.md).

The earlier threshold, decision-score and detect-from-round settings are retired. The service ignores them and logs a notice.

## Restart when the protocol or configuration changes

The detector's state is saved with the session (see [Cognition store](store.md)). Before a run continues from a saved state, RADAR checks it. A state is discarded, and the session starts over from the whole trace, when:

- it was written by an earlier protocol or state version (the current one is protocol v13); or
- it was saved under a different detector configuration. The state embeds the configuration, so changing a verdict setting, `IOCCE_DETECTOR_CLAIMS` or `IOCCE_DETECTOR_FORECAST_SAMPLES` ends sessions saved under the old values.

Each discard is counted in the metrics by reason (`protocol` or `config`).

## What is never logged

Message, question and explanation text is never logged and never put in metrics. See [SCOPE API use](../integration/scope-api.md) for the full list.
