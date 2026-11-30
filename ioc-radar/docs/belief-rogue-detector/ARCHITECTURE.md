# Architecture

How the code of `ioc_radar.belief_rogue_detector` is organized. For the algorithm itself, see
[PIPELINE.md](PIPELINE.md). For the public API, see [README.md](README.md) and
[index.html](https://github.com/ioc-project/ce-radar/blob/main/ioc-radar/docs/belief-rogue-detector/index.html).

## Package Layout

```text
ioc-radar/src/ioc_radar/belief_rogue_detector/
├── __init__.py            Public API: lazy re-exports of contracts and Detector
├── detector.py            Detector: the only public entry point
├── contracts/             PUBLIC — imports nothing from algorithm/
│   ├── configuration.py   DetectorConfig, LLMSettings
│   ├── input_trace.py     DetectionInput, ParticipantTurn (cross-field rules R1–R2)
│   ├── result.py          DetectionResult and its parts, PROTOCOL
│   ├── state.py           SessionState, DetectionResponse
│   ├── client.py          ModelClient protocol, ClientConfigurationError, REASONING_EFFORT
│   └── schemas/           Generated JSON Schemas (input, result, state envelope)
└── algorithm/             INTERNAL — may change in any release
    ├── orchestrator.py    Runs the stages in order, one round at a time
    ├── session.py         SessionState ⇄ TraceRun: capture, validate, restore
    ├── models.py          Trace, TraceRun, PipelineState and every stage record
    ├── constants.py       Accounts, gap kinds, token budgets, probability floor
    ├── components/        One stage per module
    │   ├── base.py        LLMStage (ask + one correction), Validator
    │   ├── reference.py   Reference + ReferenceValidator
    │   ├── hypothesizer.py Hypothesizer + HypothesesValidator
    │   ├── revision.py    RevisionChecker + RevisionValidator (answer form of the revision check)
    │   ├── claims.py      ClaimsChecker + ClaimsValidator (claims form of the revision check)
    │   ├── scorer.py      Scorer (code)
    │   ├── explainer/     Explainer + ExplanationValidator (stage.py), writing rules (style.py)
    │   ├── contexts/      ContextUpdater (update.py), RecordChecker (records.py), Lineage (lineage.py)
    │   ├── forecaster.py  Forecaster + ForecastValidator
    │   └── report.py      Reporter (code): DetectionResult in original numbering
    ├── prompts/           Pinned prompt texts, request builders, fingerprint()
    ├── replies/           Pydantic reply models and their strict schemas, one per stage
    ├── llm/               LLMClient, strict_schema(), tolerant parse_json()
    └── utils/             Pure helpers: hashing, identifiers, scoring, seats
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
- Inside `algorithm/`, imports point one way only:
  `constants → utils → llm → replies → models → prompts → components → orchestrator, session`.

## One Call, Through the Code

`Detector.detect(request, state)` — `detector.py`

| Step | Code | What happens |
|---|---|---|
| 1 | `session.restore_state` — `session.py` | With a state: validate the envelope, check config and fingerprint, session, round count and prefix hash, re-validate the pipeline, rebuild a `TraceRun`. No model call. |
| 2 | `Orchestrator.advance` — `orchestrator.py` | Build the permuted `Trace`. Without a state, `start_run` asks the reference and the hypothesizer. |
| 3 | loop over unseen rounds r | `view = trace.prefix(r)` holds only rounds 1…r. |
| 3a | `reveal_round` | When r ≥ 2: the revision check (`ClaimsChecker` with the claims check on, otherwise `RevisionChecker`) commits each agent's verdict, `Scorer.run` scores the forecasts of round r with the verdicts, then the explainer runs if configured. Round 1 has nothing to check. |
| 3b | set `observed`, `prefix_sha256` | The run now covers round r. |
| 3c | `forecast` — `orchestrator.py` | `ContextUpdater.run` returns the agents it could not update; `Forecaster.run` forecasts the rest. |
| 4 | `Reporter.run` — `report.py` | Posteriors, verdicts, suspects, evidence; seats mapped back to input indices. |
| 5 | `session.capture_state` — `session.py` | Copy the run's memory into `PipelineState` and wrap it in a `SessionState`. |

The `Detector` and its stages hold no per-session data. All session data lives in the
`TraceRun`, which exists only for one call.

## Data Model

All in `algorithm/models.py`.

| Type | Mutable | Saved in state | Written by | Purpose |
|---|---|---|---|---|
| `Trace` | no | no (rebuilt) | `Trace.from_public` | Permuted messages; raw structured choices are discarded. |
| `RevisionBank` → `Revision` | bank yes | yes (`revisions`) | `RevisionChecker`, `ClaimsChecker` | Per agent and round from 2: MAINTAINED, REVISED or UNCLEAR, from its message and its previous one |
| `TraceRun` | yes | via `PipelineState` | orchestrator | Run memory of one call |
| `PipelineState` | no | yes (`pipeline`) | `capture_state` | Exactly what a later call reads |
| `ReferenceRecord` | no | yes | `Reference` | Status + reference reply |
| `HypothesesRecord` | no | yes | `Hypothesizer` | Status + hypotheses reply |
| `ContextBank` → `Triplet` → `Context` | bank yes | active triplets | `Lineage` | Each agent's three account contexts |
| `TrackingBank` → `AgentTrack` | yes | yes | `Forecaster`, `Scorer` | Per agent: `forecasts`, `outcomes`, `gaps` |
| `ClaimBank` → `ClaimChange` | bank yes | yes (`claims`) | `ClaimsChecker` | Per agent and round from 2: its previous message's claims and their status, and the claims it added |
| `JudgementRecord` | no | last round only | `Explainer` | Texts for the result |

`AgentTrack` derives everything numeric: `loglik()`, `posterior()`, `scored()`, `errors()`.
Posteriors and evidence are never saved; the report recomputes them.

## LLM Stages

Every LLM stage is an `LLMStage` subclass with a `Validator` beside it (`components/base.py`).

```text
stage.run(...)
   │
   ├─ build messages        prompts/<stage>.py
   ├─ build schema          replies/<stage>.py  (per-agent schemas list the agents asked)
   ▼
LLMStage.ask               base.py:121
   ├─ client.send           transport error → stop, no retry here; configuration error → raise
   ├─ parse_json            llm/parsing.py — tolerant extraction and repair
   ├─ validate_reply        Pydantic reply model
   ├─ Validator.check       stage semantics; per-agent via AgentsValidator (base.py:267)
   └─ one correction        previous reply + listed problems; per-agent results merged
   ▼
Answer(value, problems, attempts, transport)
   ▼
stage records the value, no verdict for an agent it could not check, or a gap per failed forecast
```

| Stage | Class | Reply model | Validator | Token budget |
|---|---|---|---|---|
| Reference | `Reference` | `ReferenceReply` | `ReferenceValidator` | 16 384 |
| Hypothesizer | `Hypothesizer` | `HypothesesReply` | `HypothesesValidator` | 16 384 |
| Revision check, answer form | `RevisionChecker` | `RevisionReply` | `RevisionValidator` | 16 384 |
| Revision check, claims form | `ClaimsChecker` | `ClaimsReply` | `ClaimsValidator` | 16 384 |
| Explainer | `Explainer` | `ExplainerReply` | `ExplanationValidator` | 16 384 |
| Context update | `ContextUpdater` | `ContextReply` | `ContextValidator` → `RecordChecker` | 32 768 |
| Forecaster | `Forecaster` | `ForecastReply` | `ForecastValidator` | 16 384 |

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
- `strict_schema` (`llm/schema.py:50`) turns a reply model into a strict `json_schema`
  response format.
- Replies are always re-validated, because a client may ignore the schema.

## Session State

| | Code |
|---|---|
| Capture | `capture_state` — `session.py` |
| Check envelope, config, fingerprint | `restore_state` — `session.py` |
| Check session, round count, prefix hash | `_check_extends` — `session.py` |
| Check saved reference, hypotheses, judgement | `_check_records` — `session.py` |
| Check saved verdicts: agent, round, a message in both rounds | `_check_compared` — `session.py` |
| Check saved claim changes: agent, round, sources | `_check_claim_change` — `session.py` |
| Check that verdicts and claim changes pair up when the claims check is on | `_restore_run` — `session.py` |
| Check context bindings and content hashes | `Lineage.restore` — `contexts/lineage.py` |

Track contents (forecasts and outcomes) are type-checked but not re-derived on restore.
Verdicts and claim changes are checked against the observed rounds, not re-asked. Each
context is anchored to the event id of the agent's latest message when it was written. The
prefix hash covers the task and messages, excluding structured choices. Protocol v13 uses
the state v13 envelope; a state from protocol v12 or earlier, whose envelope is v12 or
earlier, cannot resume under v13. Restart such states from the full trace.

## Determinism and Versioning

A request depends only on:

- the seat permutation: `seat_relabel`, seeded by SHA-256 of `session_id` (`utils/seats.py:33`);
- the pinned prompts and reply schemas;
- the request settings (`constants.request_settings`);
- the rounds and the saved memory.

`fingerprint(config)` (`prompts/__init__.py:147`) hashes the protocol, every prompt and schema
hash, and the request settings. It is saved in the state and shown in the result.

| Change | Required |
|---|---|
| Prompt text, reply model or request setting | Bump `PROTOCOL` in `contracts/result.py`. Stored-state fingerprints change, requiring a fresh session. Reply caches must distinguish changed effective requests. |
| Public model field | Bump that contract's schema version; run `PYTHONPATH=tools python -m detector_tools.scripts.schemas`. |
| `PipelineState` or a saved record | Bump the state version in `contracts/state.py`. |
| `LLMSettings` | Nothing. Not part of the state. |

## Tests

`ioc-radar/tests/belief_rogue_detector/` (no network):

- **`scripted.py`:** `ScriptedModel` answers every stage deterministically from the request.
  `FakeLLM` replaces only the network step of `LLMClient`.
- **Coverage:** contracts, each stage's validator, the pipeline order, state round trips and
  tampering, structured-choice invariance, the revision check, the client, prompts and the
  batch tools.

```bash
cd ioc-radar
uv run pytest -q -p no:cacheprovider tests/belief_rogue_detector
PYTHONPATH=tools uv run python -m detector_tools.scripts.schemas --check
```
