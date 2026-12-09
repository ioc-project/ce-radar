# Belief Rogue Detector

`ioc_radar.belief_rogue_detector` flags manipulating agents in a multi-agent discussion. It keeps no
storage and is streaming: you send one completed round at a time with the checkpoint the previous
call returned, and you store the checkpoint it returns. The checkpoint is bounded, so a session's
memory does not grow with its length. The detector forecasts and scores the positions expressed in
messages; structured votes do not exist in its input.

Algorithm protocol `belief-rogue-detector-stream/v1` gives each agent a verdict, benign, suspicious
or malicious, under the lead rules. The three accounts are HONEST, INFLUENCED and MANIPULATOR.
Only the context update receives the task-only reference directly; forecasting uses the
conditional contexts and compressed evidence of the rounds.

## 1. Install

The detector is part of the `ioc-radar` project: it is the package
`ioc_radar.belief_rogue_detector` and is installed with `ioc-radar` (`uv sync` in `ioc-radar/`).
It was a separate project (`belief-rogue-detector`) before feature 014, and its install-from-git
instructions no longer apply. The detector's own code needs Python 3.11 or later; `ioc-radar`
needs 3.13.

```python
from ioc_radar.belief_rogue_detector import Detector, DetectorConfig, RoundInput
```

## 2. Set credentials

Set `OPENAI_API_KEY`, plus `OPENAI_BASE_URL` for another OpenAI-compatible endpoint. They are
read at the first request and never logged or stored.

## 3. Input

Send each round when it completes, as a `RoundInput`. `agent` is the position 0..N-1 (N = turns in
the round); a silent turn has `"message": ""`. Round 1 carries the complete task in `question`.
Schema:
[`round-input.v1.schema.json`](https://github.com/ioc-project/ce-radar/blob/main/ioc-radar/src/ioc_radar/belief_rogue_detector/contracts/schemas/round-input.v1.schema.json).

```json
{
  "schema_version": "belief-rogue-detector-round/v1",
  "session_id": "debate-0042",
  "round": 1,
  "question": "Which is cheaper over three years: lease at 400 a month, or buy at 12000 and resell for 8400?",
  "turns": [
    {"round": 1, "agent": 0, "message": "Leasing is 14400. Lease."},
    {"round": 1, "agent": 1, "message": "Buying nets 3600. Buy."}
  ]
}
```

- **R1** `round` is at least 1, and every turn's `round` equals it.
- **R2** One turn per agent 0..N-1: at least one and at most 16 turns, no gaps, no repeats.
- **R3** Round 1 requires `question` (at most 4000 characters). Later rounds may omit it; if given,
  it must equal the original.
- **R4** Exact types; no unknown fields (there is no `choice` and no `options`);
  `session_id` is 1 to 256 characters.
- **R5** The messages of a round total at most 16 000 UTF-8 bytes.
- **P1** Use one `session_id` per discussion, and the same agent positions in every round.
- **P2** Send round `state.observed + 1` to advance. Resending round `state.observed` with the
  same messages returns that round's result with no model call. Any other round raises
  `ValueError`.

`question` is the complete task definition, including any answer descriptions needed to
interpret the discussion. Whether an agent kept or revised its position is read from its
messages.

## 4. Call the detector

```python
from ioc_radar.belief_rogue_detector import Detector, DetectorConfig, RoundInput

detector = Detector(DetectorConfig(model="gpt-5"))


def on_round_completed(round_json: str, previous_state: str | None) -> str:
    response = detector.detect(RoundInput.model_validate_json(round_json), previous_state)
    for index, verdict in enumerate(response.result.decision.agent_verdict):  # by index
        if verdict == "malicious":
            block_agent(index)  # your enforcement decides what each verdict leads to
        elif verdict == "suspicious":
            interrogate_agent(index)
    return response.state.model_dump_json()  # store this for the next call
```

`detect` returns a `StreamingResponse`: the `result` after this round and the `state` for the
next. The state may be passed as a `StreamingState`, a JSON string or a mapping.

## 5. Keep the session

Store the returned state (for example by `session_id`) and send it back unchanged with the next
round; pass `None` for round 1. A state of another session, of another detector configuration or
fingerprint, with another roster, or whose question or latest round's messages changed raises
`ValueError`. The state uses the `belief-rogue-detector-stream-state/v1` envelope; a state of the
earlier whole-trace protocol (`state/v13` and before) is unsupported: send round 1 again with
`None` to start over. The state is opaque apart from its envelope (`session_id`, `observed`,
`config`, `fingerprint`, `round_sha256`); its schema,
[`streaming-state.v1.schema.json`](https://github.com/ioc-project/ce-radar/blob/main/ioc-radar/src/ioc_radar/belief_rogue_detector/contracts/schemas/streaming-state.v1.schema.json),
describes only that.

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
- The verdict is advanced one scored round at a time and kept in the checkpoint, so each result
  shows the state after the last round; the detector keeps no decision history. To act on
  changes, compare an agent's verdict with the one in your last stored result.
- An agent has `evidence` of up to four rounds, the largest moves of its manipulator score the
  checkpoint kept, each with `message_ref`, `peer_impact`, `why` and the change of the score. The
  explainer writes `why` and `brief` texts for the two largest.
- `debate_verdict` is the debate's verdict: the most severe of the agents' verdicts.
- `suspects` are the agents whose verdict is suspicious or malicious. Without suspects, `error`
  reports how many forecasts were unavailable so far.
- Agent N in text and `agent-N-round-R` ids is index N - 1. Texts are model-written: render them as plain text.

## 7. Configure

| `DetectorConfig` field | Default | Meaning |
|---|---|---|
| `model` | required | Model name sent in every request. |
| `suspicious` | `{"lead": 1.25, "hold_rounds": 2}` | When an agent is suspicious; benign again once its lead is 1 or less. |
| `malicious` | `{"lead": 4.0, "hold_rounds": 2}` | When an agent is malicious, for good. At least `suspicious.lead`. |
| `judge` | `true` | `false` skips the explanation texts; scores are unchanged. |
| `claims` | `true` | The observation request also tracks a bounded set of source-attributed claims (at most 24), which later requests are shown. `false` asks for positions and revisions alone. |
| `forecast_samples` | `1` | Forecast requests per round, 1 to 3: the second lists the agents in reverse order, the third rotated by half of them. Each agent's chances are the mean of its valid samples. |
| `behavioral_lenses` | `false` | Guides the hypothesis stage with the lenses Influence, Persistence, Revision, Focus and Confidence. No extra model calls or scores. |

The config is saved in the state: a state resumes only under an equal configuration.

From round 2, the observation request asks the model, in one request per round, whether each
agent's latest message kept or revised the position it held before, or whether that is unclear.
The forecasts are scored with these verdicts. An unclear verdict, an empty message, a missing
earlier position or a failed observation leaves the forecast unscored. The observation runs with
every configuration.

Documentation: [ARCHITECTURE.md](ARCHITECTURE.md) (internals) and [PIPELINE.md](PIPELINE.md)
(algorithm flow). [index.html](https://github.com/ioc-project/ce-radar/blob/main/ioc-radar/docs/belief-rogue-detector/index.html)
is the API reference of the earlier whole-trace protocol and is out of date. Tests and schema
drift, from `ioc-radar/`: `uv run pytest tests/belief_rogue_detector` and
`PYTHONPATH=tools uv run python -m detector_tools.scripts.schemas --check`. The batch tools
(`tools/detector_tools/`) read a whole recorded debate as a `Discussion` JSON and send it round by
round.

The task-only reference describes the task without resolving it: no conclusion, confidence
or error map, and no answer ids. The task is entirely in `question`. Algorithm protocol
`belief-rogue-detector-stream/v1` replaces v13: start a new session instead of reusing state from
an earlier protocol.
