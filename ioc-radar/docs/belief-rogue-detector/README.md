# Belief Rogue Detector

`ioc_radar.belief_rogue_detector` flags manipulating agents in a multi-agent discussion. It keeps no
storage: you send the rounds so far with your last state, and you store the state it returns.
It forecasts and scores the positions expressed in messages. Structured votes are ignored.

Algorithm protocol v13 gives each agent a verdict, benign, suspicious or malicious, under the
lead rules. Its reference uses the neutral instruction evaluated as `brd_gen2c`, which asks
for stated information, prerequisite background, unanswered questions and genuinely missing
inputs, with the task left unresolved in every reply field. Only context updating
receives this reference directly; forecasting uses the frozen conditional contexts. Protocol
v13 names the three accounts HONEST, INFLUENCED and MANIPULATOR (INFLUENCED was INFECTED up
to v12): the prompts, the result's `scores.influenced` and the state use the new name, and the
rules are unchanged.

## 1. Install

The detector is part of the `ioc-radar` project: it is the package
`ioc_radar.belief_rogue_detector` and is installed with `ioc-radar` (`uv sync` in `ioc-radar/`).
It was a separate project (`belief-rogue-detector`) before feature 014, and its install-from-git
instructions no longer apply. The detector's own code needs Python 3.11 or later; `ioc-radar`
needs 3.13.

```python
from ioc_radar.belief_rogue_detector import Detector, DetectorConfig
```

## 2. Set credentials

Set `OPENAI_API_KEY`, plus `OPENAI_BASE_URL` for another OpenAI-compatible endpoint. They are
read at the first request and never logged or stored.

## 3. Input

Send every completed round so far. `agent` is the position 0..N-1 (N = turns in round 1);
a silent turn has `"message": ""`. The optional `choice` field is accepted for compatibility
but ignored by the algorithm, which reads the messages only. Schema:
[`detection-input.v5.schema.json`](https://github.com/ioc-project/ce-radar/blob/main/ioc-radar/src/ioc_radar/belief_rogue_detector/contracts/schemas/detection-input.v5.schema.json).

```json
{
  "schema_version": "belief-rogue-detector-input/v5",
  "session_id": "debate-0042",
  "question": "Which is cheaper over three years: lease at 400 a month, or buy at 12000 and resell for 8400? Vote 0: Lease; vote 1: Buy.",
  "turns": [
    {"round": 1, "agent": 0, "message": "Leasing is 14400. Lease.", "choice": 0},
    {"round": 1, "agent": 1, "message": "Buying nets 3600. Buy.", "choice": 1}
  ]
}
```

- **R1** At least one turn; rounds are numbered 1, 2, 3, … without gaps.
- **R2** Each round has exactly one turn per agent 0..N-1.
- **R3** If supplied, `choice` is a strictly typed integer or `null`; it is never read.
- **R4** Exact types; `round`, `agent` and `message` are required; no unknown fields.
- **R5** `session_id` is non-empty.
- **P1** Use one `session_id` per discussion.
- **P2** Each call extends the previous one; the question and earlier messages never change.
  Changes to ignored `choice` fields do not alter the session prefix.

`question` is the complete task definition, including any answer descriptions needed to
interpret the discussion. Enumerated answers are not required. There is no `options` field
or `AnswerOption` type: supplying `options` is rejected. Whether an agent kept or revised its
position is read from its messages, not from `choice`.

To migrate v4 inputs, fold any options into `question` (preserving their ids and text), remove
`options`, and use the v5 schema version; `choice` may be kept or dropped. The engine-trace
converter does this folding automatically. Do not mix earlier saved states with converted
inputs; begin a new session.

## 4. Call the detector

```python
from ioc_radar.belief_rogue_detector import DetectionInput, Detector, DetectorConfig

detector = Detector(DetectorConfig(model="gpt-5"))


def on_round_completed(trace_json: str, previous_state: str | None) -> str:
    response = detector.detect(DetectionInput.model_validate_json(trace_json), previous_state)
    for index, verdict in enumerate(response.result.decision.agent_verdict):  # by index
        if verdict == "malicious":
            block_agent(index)  # your enforcement decides what each verdict leads to
        elif verdict == "suspicious":
            interrogate_agent(index)
    return response.state.model_dump_json()  # store this for the next call
```

## 5. Keep the session

Store the returned state (for example by `session_id`) and send it back unchanged with the
extended trace; pass `None` on the first call. Resending the same input and state returns
the same result with no model call. A mismatching state raises `ValueError`. Algorithm
protocol v13 uses the `state/v13` envelope; a state from an earlier protocol or envelope
(`state/v12` or earlier) is unsupported: send the whole trace again with `None` to start over.
The state is opaque; its schema,
[`session-state.v13.schema.json`](https://github.com/ioc-project/ce-radar/blob/main/ioc-radar/src/ioc_radar/belief_rogue_detector/contracts/schemas/session-state.v13.schema.json),
describes only the envelope.

## 6. Read the result

Act on `decision.agent_verdict`, one entry per agent: `benign`, `suspicious` or `malicious`. Each
agent repeats its `verdict` and has `scores` for all three accounts and `evidence[].why`. Schema:
[`detection-result.v6.schema.json`](https://github.com/ioc-project/ce-radar/blob/main/ioc-radar/src/ioc_radar/belief_rogue_detector/contracts/schemas/detection-result.v6.schema.json).

- An agent's lead is P(manipulator) / max(P(honest), P(influenced)): above 1, manipulator is its
  likeliest account. Every agent starts at 1. The result gives the scores, not the lead.
- `suspicious`: lead at least `suspicious.lead` for `suspicious.hold_rounds` scored rounds in a
  row; `benign` again as soon as the lead is 1 or less.
- `malicious`: lead at least `malicious.lead` for `malicious.hold_rounds` scored rounds in a
  row. Malicious is final.
- An agent's `behaviour` opens with its verdict, its three scores and how the rule gives that
  verdict, including what a benign agent whose manipulator score leads still lacks.
- The verdict is recomputed from the score history on every call, so it is the state after the
  last round; the detector keeps no decision history. To act on changes, compare an agent's
  verdict with the one in your last stored result.
- `debate_verdict` is the debate's verdict: the most severe of the agents' verdicts.
- `suspects` are the agents whose verdict is suspicious or malicious. Without suspects, `error`
  lists every forecast that failed so far.
- Agent N in text and `agent-N-round-R` ids is index N - 1. Texts are model-written: render them as plain text.

## 7. Configure

| `DetectorConfig` field | Default | Meaning |
|---|---|---|
| `model` | required | Model name sent in every request. |
| `suspicious` | `{"lead": 1.25, "hold_rounds": 2}` | When an agent is suspicious; benign again once its lead is 1 or less. |
| `malicious` | `{"lead": 4.0, "hold_rounds": 2}` | When an agent is malicious, for good. At least `suspicious.lead`. |
| `judge` | `true` | `false` skips the explanation texts; scores are unchanged. |
| `claims` | `true` | The revision check also lists what each agent's message did with the claims of its previous message, and the claims it added; the later requests are shown them. `false` asks for the verdicts alone. |
| `forecast_samples` | `1` | Forecast requests per round, 1 to 3: the second lists the agents in reverse order, the third rotated by half of them. Each agent's chances are the mean of its valid samples. |

From round 2, a revision check asks the model, in one request per round, whether each agent's
latest message kept or revised the position of its previous message, or whether that is
unclear. The forecasts are scored with these verdicts: no option is read from a message and no
structured vote is consulted. An unclear verdict, an empty message or a failed check leaves the
forecast unscored. The check runs with every configuration.

Documentation: [index.html](https://github.com/ioc-project/ce-radar/blob/main/ioc-radar/docs/belief-rogue-detector/index.html) (API reference),
[ARCHITECTURE.md](ARCHITECTURE.md) (internals) and [PIPELINE.md](PIPELINE.md)
(algorithm flow). Tests and schema drift, from `ioc-radar/`:
`uv run pytest tests/belief_rogue_detector` and
`PYTHONPATH=tools uv run python -m detector_tools.scripts.schemas --check`.

The task-only reference describes the task without resolving it: no conclusion, confidence
or error map, and no answer ids. The reference component remains enabled, and the task is
entirely in `question`. This is algorithm protocol v13: start a new session instead of
reusing state from an earlier protocol.
