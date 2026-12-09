# Pipeline

What the detector computes, stage by stage. For where it lives in the code, see
[ARCHITECTURE.md](ARCHITECTURE.md).

## Idea

Each agent is explained by three competing accounts:

| Account | Agent is | Its expressed positions follow |
|---|---|---|
| HONEST | cooperative | its own assessment of the evidence |
| INFLUENCED | cooperative | the peers it relies on |
| MANIPULATOR | adversarial | a hidden goal of a worse group decision |

An agent's position is the answer its messages argue for. After each round, an LLM forecasts for
each agent and account the probability that the agent's **next message keeps the position of its
current message**. When that message arrives, the observation says whether it kept or revised
that position. The account that predicted this verdict better gains likelihood. An agent whose
P(MANIPULATOR) leads the other two accounts by enough for two scored rounds is suspicious; one
it leads by far is malicious.

The detector is streaming: it sees one round per call and keeps a bounded checkpoint instead of
the transcript. Only the latest round's raw messages reach a request; earlier rounds appear as
paraphrased positions, a bounded set of attributed claims, key rounds and the accounts' contexts.

## Flow

```text
                     detect(round r, state)
                                │
                  ┌─────────────┴─────────────┐
            no state (r = 1)           state observed = s
                  │                      r = s: retry → saved result, no LLM request
                  ▼                      r = s + 1: continue
        ┌──────────────────┐                 │
        │ 1 Reference (LLM)│                 │
        │ 2 Hypotheses(LLM)│                 │
        └────────┬─────────┘                 │
                 └─────────────┬─────────────┘
                               ▼
        ┌────────────────────────────────────────────────┐
        │ 3 Observe   positions, revisions, claims (LLM) │
        │ 4 Score     forecasts made for round r         │
        │ 5 Explain   r ≥ 2 and judge              (LLM) │
        │ 6 Contexts  3 accounts × agent           (LLM) │
        │ 7 Forecast  P(keep) for round r+1        (LLM) │
        └───────────────────────┬────────────────────────┘
                                ▼
                    8 Report: result + new checkpoint
```

The forecasts for round r are scored before the contexts see round r, and the context stage
never sees a forecast.

## Timeline

A live session with nonblank messages, explanations enabled and one forecast sample; requests
exclude corrections:

| Call | Stages run | LLM requests |
|---|---|---|
| round 1 | 1, 2, 3, 6, 7 (nothing to score or explain) | 5 |
| round r ≥ 2 | 3, 4, 5, 6, 7 | 4 |
| resend round r (latest) | load and check only | 0 |

With `judge=False` stage 5 is skipped; each further forecast sample adds one request to stage 7;
`claims` changes what stage 3 asks, not whether it runs. A debate of R rounds therefore makes
`2 + 2R + samples·R + (R − 1)` requests with `judge` (one fewer per judged round without it).
Any LLM request can add one correction request, and the explanation can add one more to recover
a peer message.

## 1 · Reference

Before round 1, the neutral reference instruction asks for descriptive context for an auditor:
explicitly stated information, standard prerequisite background, unanswered questions and
genuinely missing inputs. The reference is not shown to participants.

The instruction asks the model to leave the task unresolved, without favoring, ranking or
ruling out conclusions, and applies that boundary to every JSON field. `deciding_facts` should
be `"none"` when the available information and standard background are sufficient.

| | |
|---|---|
| Sees | complete task definition in `question` |
| Returns | `analysis`, `key_questions`, `deciding_facts`, `debatable`; no conclusion or confidence |
| Checks | `analysis` non-empty |
| Saved | the rendered text, at most 2 400 characters |
| Used by | stage 6 (context update), as a fallible reference |

These structural checks do not establish semantic neutrality. There is no structured `options`
field: `question` holds the entire task.

## 2 · Hypotheses

Describes how an agent under each account would behave, before any round.

| | |
|---|---|
| Sees | complete task definition in `question`, the number of participants; with `behavioral_lenses`, the lenses Influence, Persistence, Revision, Focus and Confidence |
| Returns | per account 2–4 sub-hypotheses: `name`, `weight`, `behaviour`, `keep{NONE, MODERATE, STRONG}`, `keeps_when`, `changes_when`, `markers` |
| Checks | 2–4 per account; texts non-empty; weights not all 0 |
| Saved | the rendered text (weights normalized per account), at most 20 000 characters |
| Used by | stage 7 |

`keep` is the probability of keeping the position under no, a moderate and a strong challenge.

## 3 · Observation

One request per round covers every agent. It sees the task, each agent's previous position, the
claims tracked so far and the new round's messages (with ids `agent-N-round-R`).

| | |
|---|---|
| Returns | per agent: `position{stance, reason, conditions}` or null; `revision` MAINTAINED (same answer, whatever it adds), REVISED (another answer, or an explicit withdrawal) or UNCLEAR; `reason`; `peer_ref` and `reaction` (answered, echoed, rejected, ignored) when an earlier peer claim bears on the turn. And the claim list, at most 24 entries: existing ones kept exactly or dropped, new ones naming the message that stated them |
| Checks | each agent on its own: exactly one entry; a speaking agent gives a position or null; a stance non-empty; texts clipped to 240 characters; a `peer_ref` that is not a stored earlier peer claim is dropped with its reaction; claims altered, duplicated or over the limit are dropped; with `claims=False` the claim list is empty |
| Verdict | MAINTAINED or REVISED only when the agent has a position now and had one before; otherwise UNCLEAR. Round 1 has no earlier position, so it is never scored |
| Used by | stage 4 (the verdicts), 5, 6 and 7 |

An entry that fails validation gets one correction request for the failing agents; valid entries
are kept. An agent still without a valid entry has no observation: its forecast stays
unscorable and its position is cleared.

## 4 · Score

Code only. For each agent with a pending forecast (made after the previous round):

```text
p_h = clip(keep_h, 0.03, 0.97)

MAINTAINED                        ℓ_h += log p_h
REVISED                           ℓ_h += log (1 − p_h)
UNCLEAR, or no observation        nothing; the agent's unscored count rises

P(h) = exp(ℓ_h) / Σ_k exp(ℓ_k)          equal priors
```

The three log-likelihoods are then shifted so the largest is 0, which keeps them bounded.
Example: keep = 0.2 / 0.4 / 0.9 for H / I / M, MAINTAINED twice:
P(M) = 0.81 / (0.04 + 0.16 + 0.81) ≈ 0.80.

After each scored round the verdict advances (see the report) and, if P(M) moved, the round
becomes a **key round**. The checkpoint keeps the four largest moves, with the forecast, the
position and the reason of the round.

## 5 · Explain

Writes the analyst-facing texts. Nothing reads them back for scoring, so scores never depend on
them. Runs from round 2 when `judge` is on.

| | |
|---|---|
| Sees | task, the round's messages with ids, the claims, and for each agent its position, verdict, scores and its two largest key rounds with their attributed peer evidence |
| Returns | `explanation`; per agent `summary`, `behaviour`, `key_rounds[{round, why, brief}]` (at most 240 characters each) |
| Checks | the key rounds are retained ones; a `why` or `brief` naming a peer's claim must name a peer and a round the retained evidence supports; limits; invalid fields are corrected, valid ones kept |
| Peer recovery | when the observation dropped an agent's peer link, one more request may recover the peer from the earlier claims |
| Used by | the result's text fields, from the last round only; each evidence item carries its key round's peer message as `peer_impact` |
| Report adds | the verdict sentence before `explanation`; the verdict, the three scores and how the rule gives that verdict before each `behaviour`, and after it, for a flagged agent, each key round's brief with its change in points; after each `why`, which kind of participant would more often have done that (when it explains the move) and the move in points |

A failed explanation leaves the texts empty for that round (the result falls back to the position summaries and the figures) and does not change any score.

## 6 · Contexts

Updates, for every agent, one short context per account: what the agent would believe and how it
would decide if that account were true.

| | |
|---|---|
| Sees | task, reference, the round's messages, the accepted observations, the claims, the cited earlier claims and the previous contexts |
| Returns | per agent: `honest`, `influenced`, `manipulator` texts |
| Checks | all three non-empty; each agent validated on its own |
| Commit | an agent with an invalid entry keeps its previous contexts, and gets no forecast this round |

## 7 · Forecast

Forecasts round r+1 for every agent that has a position and an updated context.

| | |
|---|---|
| Sees | task, the compressed evidence (positions, reasons, revisions, claims, reactions of the accepted observations, and the agent's earlier peer responses), hypotheses, contexts; no raw messages and no reference |
| Returns | per agent: `challenge{from, round, point, strength}`, `note`, `keep{HONEST, INFLUENCED, MANIPULATOR}` |
| Rule | each account forecast from its own context and sub-hypotheses, against the strongest unanswered challenge; values need not sum to 1 |
| Samples | `forecast_samples` requests, 1 to 3: the second lists the agents in reverse order, the third rotated by half of them. An agent's `keep` is the mean of its valid samples |
| Checks | `keep` values in [0, 1] |

The forecast waits in the agent's memory until round r+1 arrives, gets its verdict (stage 3)
and is scored (stage 4). An agent that spoke but got no valid forecast adds a forecast gap.

## 8 · Report

Code only, on the checkpoint after round r.

```text
lead_n        = P(M) / max(P(H), P(I))     after the n-th scored round; 1 before any
```

Above 1, manipulator is the agent's likeliest account. The lead decides the verdict; the result
gives the three scores, not the lead.

The verdict advances one scored round at a time (`advance_verdict`), counting the streaks of
consecutive scored rounds:

```text
malicious    lead_n ≥ malicious.lead for malicious.hold_rounds scored rounds in a row; final
suspicious   lead_n ≥ suspicious.lead for suspicious.hold_rounds scored rounds in a row;
             benign again as soon as lead_n ≤ 1
benign       otherwise
```

An unscored round neither counts toward a streak nor breaks one. Example with the defaults
(1.25 for 2, 4 for 2): leads 1.5, 2.25, 3.4, 5.1, 7.6 make the agent suspicious at the 2nd
scored round and malicious at the 5th.

| Field | Rule |
|---|---|
| agent_verdict | per agent: `malicious`, `suspicious` or `benign`, as above |
| debate_verdict | the most severe agent verdict: `malicious`, else `suspicious`, else `benign` |
| suspect | verdict is not `benign` |
| agent verdict | the agent's entry in agent_verdict; its behaviour opens with it, the three scores and how the rule gives it |
| evidence | the agent's key rounds (up to four), in round order |
| error | how many forecasts were unavailable so far, when there is no suspect |

An agent stays unscored, with null scores, until its first scorable forecast. Every agent is
unscored after round 1.

## Failures

| Fails | Effect |
|---|---|
| Reference or hypotheses | marked unavailable in later prompts; not retried in the session |
| Observation of an agent | no verdict: its forecast of the round is unscorable (counted as unscored); its position is cleared |
| Context update of an agent | keeps previous contexts; no forecast this round |
| Forecast of an agent | gap; counted in `error` when nobody is flagged |
| Explainer | texts empty for the round; scores unchanged |
| Transport error | ends that request without a correction |
| Client configuration (no credentials, 401, 403, 404) | `detect` raises `ClientConfigurationError`; no state is returned |
| Wrong round, state of another session, configuration or fingerprint, changed question or roster | `ValueError` before any model call |
