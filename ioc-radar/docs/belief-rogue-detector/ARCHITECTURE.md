# Architecture

How the code of `ioc_radar.belief_rogue_detector` is organized. For the algorithm itself, see
[PIPELINE.md](PIPELINE.md). For the public API, see [README.md](README.md).

## Package Layout

```text
ioc-radar/src/ioc_radar/belief_rogue_detector/
├── __init__.py            Public API: lazy re-exports of contracts and Detector
├── detector.py            Detector: the only public entry point
├── contracts/             PUBLIC — imports nothing from algorithm/
│   ├── configuration.py   DetectorConfig, LLMSettings
│   ├── input_trace.py     RoundInput, ParticipantTurn (one completed round)
│   ├── result.py          DetectionResult and its parts, PROTOCOL
│   ├── state.py           StreamingState (the checkpoint), StreamingResponse
│   ├── client.py          ModelClient protocol, ClientConfigurationError, REASONING_EFFORT
│   └── schemas/           Generated JSON Schemas (round input, result, state envelope)
└── algorithm/             INTERNAL — may change in any release
    ├── constants.py       Accounts, revision verdicts, token budget, probability floor
    ├── components/        Stages shared with the first call
    │   ├── base.py        LLMStage (ask + one correction), Validator, AgentResults
    │   ├── reference.py   Reference + ReferenceValidator
    │   └── hypothesizer.py Hypothesizer + HypothesesValidator
    ├── streaming/         The per-round algorithm
    │   ├── runner.py      StreamingRunner: advance one round, or answer a retry
    │   ├── models.py      Memory, AgentMemory, Claim, KeyRound and every reply model
    │   ├── stages.py      ObservationStage, ContextStage and their validators
    │   ├── scoring.py     advance_agent, account_scores (code)
    │   ├── forecast.py    ForecastStage + compressed-evidence payload
    │   ├── explanation.py ExplanationStage + ExplanationValidator
    │   ├── explanation_evidence.py  Peer evidence recovery for explanations
    │   ├── checkpoint.py  checkpoint_fingerprint, load_checkpoint and its checks
    │   └── report.py      report(): DetectionResult in input numbering (code)
    ├── prompts/           Pinned prompt texts and request builders
    ├── replies/           Reply models and strict schemas of reference, hypotheses, forecast
    ├── llm/               LLMClient, strict_schema(), tolerant parse_json()
    └── utils/             Pure helpers: hashing, identifiers, scoring, policy, wording
```

## Dependency Rules

```text
            ┌──────────────┐
caller ───▶ │  detector.py │
            └──────┬───────┘
          ┌────────┴─────────┐
          ▼                  ▼
   ┌─────────────┐    ┌─────────────┐
   │  contracts  │◀───│  algorithm  │
   └─────────────┘    └─────────────┘
```

- `contracts/` imports nothing from `algorithm/`, so importing a contract never loads the algorithm or the OpenAI SDK.
- `detector.py` is the only module outside `algorithm/` that imports it.
- Inside `algorithm/`, imports point one way: `constants → utils → llm → replies → components → streaming`.
- The rest of RADAR (`ioc_radar.detection`) and the simulation tools use only the public API.

## One Call, Through the Code

`Detector.detect(request, state)` — `detector.py` checks the request is a `RoundInput` and calls
`StreamingRunner.advance` — `streaming/runner.py`.

| Step | Code | What happens |
|---|---|---|
| 1 | `load_checkpoint` — `checkpoint.py` | With a state: decode it, check config, fingerprint, session, round (`observed` or `observed + 1`), roster size, question, and the saved memory. No model call. |
| 1a | retry | If the round is `observed`, its message digest must equal `round_sha256`; the result is rebuilt from the saved memory and returned. |
| 2 | `_initialize` — `runner.py` | Without a state (round 1 with its question only): `Reference` and `Hypothesizer`, then empty memory for the roster. |
| 3 | `ObservationStage.run` | One request: each agent's position, revision verdict and peer link, plus the claim update. |
| 4 | `advance_agent` — `scoring.py` | Scores the pending forecast with the verdict (code), advances the verdict and keeps key rounds. |
| 5 | `ExplanationStage.run` | Round 2 and later, with `judge`. |
| 6 | `ContextStage.run` | Three account contexts per agent. |
| 7 | `ForecastStage.run` | Forecast for the next round from the contexts and compressed evidence. |
| 8 | `StreamingState`, `report` | The new checkpoint (memory and the round's digest) and the `DetectionResult` in input numbering. |

The `Detector` and its stages hold no per-session data. All session data is in the checkpoint's
`memory`, rebuilt from it at every call.

## Data Model

Reply and memory models are in `algorithm/streaming/models.py`.

| Type | Saved in state | Purpose |
|---|---|---|
| `Memory` | `memory` | Question, reference text (≤ 2 400 chars), hypotheses text (≤ 20 000), per-agent memory, claims (≤ 24), latest explanation |
| `AgentMemory` | per agent | Current position and reason, accounts, pending forecast, the three log-likelihoods, verdict and its round, streaks, scored / unscored / gap counts, key rounds (≤ 4) |
| `Observation` | no | One agent's position, revision verdict, reason and peer link for the round |
| `Claim` | in `memory.claims` | Source-attributed paraphrase (`agent-N-round-R`), kind claim, objection or question |
| `KeyRound` | per agent | A scored round whose manipulator score moved: before, after, kept, forecast, position, reason, peer link |
| `Accounts` | per agent | One short context per account |
| `Keep` | pending forecast | P(keep) under each account |
| `ExplanationReply` | `memory.explanation` | Texts for the latest result |

Posteriors are never saved: `account_scores` recomputes them from the three log-likelihoods
(kept normalised so the largest is 0). No transcript is stored: later requests see a bounded
paraphrase of earlier rounds and only the latest round's raw messages.

## LLM Stages

Every LLM stage is an `LLMStage` subclass with a `Validator` beside it (`components/base.py`).

```text
stage.run(...)
   │
   ├─ build messages        prompts/ or streaming/<stage>.py
   ├─ build schema          strict_schema(); per-agent schemas list the agents asked
   ▼
LLMStage.ask               base.py
   ├─ client.send           transport error → stop, no retry here; configuration error → raise
   ├─ parse_json            llm/parsing.py — tolerant extraction and repair
   ├─ validate_reply        Pydantic reply model
   ├─ Validator.check       stage semantics; per-agent via check_agents
   └─ one correction        previous reply + listed problems; valid per-agent results merged
   ▼
Answer(value, problems, attempts, transport)
```

| Stage | Class | Schema name | Notes |
|---|---|---|---|
| Reference | `Reference` | `reference_analysis` | First call only |
| Hypothesizer | `Hypothesizer` | `behaviour_hypotheses` | First call only; optional behavioural lenses |
| Observation | `ObservationStage` | `streaming_observation` | Each agent validated on its own |
| Explanation | `ExplanationStage` | `streaming_explanation` | Peer evidence may be recovered with one more request |
| Context | `ContextStage` | `streaming_context` | One entry per agent label |
| Forecast | `ForecastStage` | `streaming_forecast` | `forecast_samples` requests |

Per-agent replies keep each agent's entry unparsed (`AgentsReply`), so one bad entry fails
only its agent.

## Model Access

- `ModelClient` (`contracts/client.py`) is the only interface the stages use.
- `LLMClient` (`algorithm/llm/client.py`) is the default implementation:
  - creates the OpenAI SDK client lazily, on the first request;
  - leaves retries to the SDK (`max_attempts`, `timeout_s`);
  - raises on refusals and on replies over 100 000 characters;
  - raises `ClientConfigurationError` without credentials, or on a 401, 403 or 404.
- `LLMStage.ask` records any other exception of `send` as a failed request, but lets
  `ClientConfigurationError` and programming errors (`TypeError`, `AttributeError`,
  `NameError`, `ImportError`) fail the `detect` call, which then returns no state.
- Replies are always re-validated, because a client may ignore the schema.

## Session State

The checkpoint (`contracts/state.py`) holds `schema_version`, `session_id`, `observed`, the
`config`, the `fingerprint`, `round_sha256` and the opaque `memory`.

| | Code |
|---|---|
| Decode, check config and fingerprint, session, round, roster, question | `load_checkpoint` — `checkpoint.py` |
| Check saved claims, explanation, counts, verdicts, streaks, key rounds, peer sources | `_check_memory` — `checkpoint.py` |
| Retry check (same round, same messages) | `StreamingRunner.advance` — `runner.py` |

Saved memory is type-checked and cross-checked against the completed rounds; it is not
re-derived. `round_sha256` hashes the last round's number and messages in agent order.
A state of the whole-trace protocol (envelope `state/v13` and earlier) has another
shape and is not accepted.

## Determinism and Versioning

A request depends only on:

- the pinned prompts and reply schemas;
- the request settings (`REASONING_EFFORT`, token budgets);
- the round's messages and the saved memory.

`checkpoint_fingerprint(config)` hashes the protocol, the config, every prompt, schema and
token budget. It is saved in the state and shown in the result's metadata.

| Change | Required |
|---|---|
| Prompt text, reply model or request setting | Bump `PROTOCOL` in `contracts/result.py` if stored sessions must not resume; the fingerprint changes either way. Reply caches must distinguish changed effective requests. Refresh the pinned hashes in `tests/belief_rogue_detector/test_prompts.py` and the golden fixtures. |
| Public model field | Bump that contract's schema version; run `PYTHONPATH=tools python -m detector_tools.scripts.schemas`. |
| `Memory` or a saved record | The memory schema hash is in the fingerprint, so stored sessions stop resuming; update `_check_memory` if it checks the field. |
| `LLMSettings` | Nothing. Not part of the state. |

## Tests

`ioc-radar/tests/belief_rogue_detector/` (no network):

- **`scripted.py`:** `ScriptedModel` answers each stage by the name of its schema with the
  smallest valid reply; tests shape it with `keeps` and `revise`. `FakeLLM` replaces only the
  network step of `LLMClient`. `discussion()` builds a whole `Discussion`.
- **Coverage:** contracts and the input rules, the policy and wording, each reply schema, the
  client, prompts (pinned hashes), the explanation stage, the streaming calls (advance, retry,
  restart from JSON), the wheel, and the batch tools.
- **Golden fixtures:** `golden/` and `tests/integration/golden_scenarios.py` pin whole sessions
  through the CE service.

```bash
cd ioc-radar
uv run pytest -q -p no:cacheprovider tests/belief_rogue_detector
PYTHONPATH=tools uv run python -m detector_tools.scripts.schemas --check
```
