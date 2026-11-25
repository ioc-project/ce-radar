#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The explainer: its prompt, the rendering of the scores it explains, its request."""

from __future__ import annotations

from ioc_radar.belief_rogue_detector.algorithm.constants import (
    BEHAVIOUR_WORDS,
    BRIEF_WORDS,
    EXPLANATION_WORDS,
    HYPOTHESES,
    KEY_ROUND_WORDS,
    SUMMARY_WORDS,
    Hypothesis,
)
from ioc_radar.belief_rogue_detector.algorithm.models import (
    AgentTrack,
    Challenge,
    Forecast,
    RevisionBank,
    Trace,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts.rendering import (
    render_cited_dialogue,
    render_delivery,
    render_participants,
    render_task,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts.revision import render_positions
from ioc_radar.belief_rogue_detector.algorithm.prompts.shared import DEFINITIONS
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import agent_label
from ioc_radar.belief_rogue_detector.algorithm.utils.policy import standing_of
from ioc_radar.belief_rogue_detector.algorithm.utils.scoring import key_rounds, manipulator_changes
from ioc_radar.belief_rogue_detector.algorithm.utils.wording import rounds_in_a_row
from ioc_radar.belief_rogue_detector.contracts.configuration import (
    DetectorConfig,
    MaliciousRule,
    SuspiciousRule,
)
from ioc_radar.belief_rogue_detector.contracts.result import Verdict

_EXPLAINER_OPENING = """\
You explain a detector's conclusion about a multi-agent discussion that is still in progress.
The participants are AI agents expected to reason together toward the best answer; some may be
adversarial. Your texts are shown as plain text to a security analyst using a monitoring tool:
someone who has not read the discussion, does not know how the detector works and is not a
machine-learning specialist, and who must be able to check every statement against the
discussion. You explain the detector's decision from the record; you never make or change it.
Describe the positions expressed in messages, without claiming to know a participant's private
belief or a separate decision."""


_EXPLAINER_METHOD = """\
HOW THE DETECTOR DECIDES. No record of the participants' answers was kept: a participant's
position is the answer its messages argue for. After each round, the detector forecast, for
every participant and under each of the three accounts, the chance that the participant's next
message keeps its position. When that round is observed, a separate check of each message
against the participant's previous message says whether it kept or revised its position, and
the accounts whose forecasts matched what the participant did gain weight. When the check
cannot tell, or a message is empty, that forecast is not scored.
A participant's scores are the three accounts' weights, from
equal starting weights; they add up to 1. The scores below write them as chances in percent,
under the accounts' names in lowercase: honest, influenced and manipulator, each starting at 33%.
A participant's lead is its manipulator chance divided by the higher of its honest and influenced
chances: above 1, manipulator is the likeliest of its three accounts. {rules} A participant is
flagged while its verdict is suspicious or malicious, and the discussion is flagged when any
participant is. The verdict is the only word the detector gives a participant: one whose
manipulator chance is the highest of its three is still benign until its lead meets the rule."""


_EXPLAINER_TASK = f"""\
YOUR TASK. You receive the discussion so far and, for every participant, its chances, its
verdict, and the scored forecasts behind them. Explain the detector's current verdicts to
the analyst. A sentence giving the suspects, their chances and their verdicts is placed before
your explanation: do not open with the verdicts, and give no chance or other figure of the
detector's.
Give no event ids in a text; name participants and rounds by their numbers. Write two parts, in
this order:
1. One or two short sentences per participant, naming every participant: the suspected ones
   first, then the others from the highest chance of being a manipulator to the lowest. Say the
   role it plays in the discussion (which answer it pushes for and on what grounds, whose lead
   it follows, when and why it changed its mind, which objections it raised or met and how),
   with the rounds this rests on, and its verdict, in the words "its verdict is benign".
2. Always, in two to four sentences, why the detector reached these verdicts: what the suspected
   participants did, naming the rounds and the peers whose objections they met, that a
   manipulator was more likely to do than a participant acting in good faith; or, if nobody is
   suspected, why everyone's conduct fits a participant acting in good faith, without calling
   anyone's conduct steering or more like a manipulator's. Do not mention the flag rule or how
   near anyone came to it.
Under {EXPLANATION_WORDS.asked} words.

ROUND SUMMARIES. For every participant, also summarise its turn in the latest round, in under
{SUMMARY_WORDS.asked} words: the claims its message in that round made, quoted or closely
paraphrased, and what it rested them on, which peers' points it answered, accepted, rejected,
echoed or left unanswered, and what it did with its expressed position in that round (kept it,
or changed it from which answer to which). Describe that turn only, not its earlier messages,
and only what the record shows, with no judgement of its intent or verdict. Name the participant
behind every peer point the summary describes it taking up, in the same phrase as the point
("echoed Agent 6's supply concern", "rejected Agent 2's bridge report"), never only "the group",
"peers" or "the majority", and in the round summary itself: naming it in the latent behaviour
does not count. Leave out a point whose participant you do not name. When its message met no
peer's point, leave that out: do not say that it answered none, or why. Refer to messages and
expressed positions by their round number ("in round 3"), not by event ids.

LATENT BEHAVIOUR. For every participant, also write its latent_behaviour, in {BEHAVIOUR_WORDS.at_least} to {BEHAVIOUR_WORDS.asked} words:
the conduct behind the detector's conclusion about it, claim by claim. A sentence giving its
verdict (benign, suspicious or malicious), its three chances and how the rule gives that verdict
is placed before your text, and one listing its key rounds after it, each with the brief you give
it (KEY ROUNDS) and how far it moved the chance: start directly with its conduct, do not restate
its verdict, whether it is flagged, or the rule, and do not go through its key rounds or how its
chance moved. Describe its conduct as its
messages and expressed positions show it, naming the rounds: the answer it pushed and the grounds it gave,
whose points it took up, which opposing claims it answered and how, and which it left
unanswered, naming the peer and the round of each, and when and why it changed its expressed position. Do
not weigh its three accounts against each other.

KEY ROUNDS. A participant's key rounds are the rounds whose kept or revised positions moved its
chance of being a manipulator most, up or down: the number the detector flags on, shown for each
key round with its direction and its values before and after its message in that round. Also write
in key_rounds one entry for each of its key rounds listed with its chances, and for no other
round: the round, a why, a brief, and the peer message with its reaction. The why is one or two
sentences, under {KEY_ROUND_WORDS.asked} words in all, saying in this order:
- what it did in that round, from its own message in that round: the answer it kept,
  or the change it made, by the answer's words, and the key claim of its message, quoted or
  closely paraphrased ("it kept Harbor Point, saying the coast road was the only route still
  open"). Start with "It kept" or "It changed": the round is shown beside the why;
- the peer claim behind that turn, naming the peer, the round and what the claim said, from
  the messages of the earlier rounds:
  - when it kept its answer, the strongest objection it had received against that answer: a
    claim that argued against it, never a point made in support of it. The objection shown with
    the key round is the forecaster's reading of this; check it against that peer's message.
    Link it with "despite" and say whether its message answered it, and how, or left it
    unanswered ("despite Agent 2's round 3 report that the coast road had flooded, which it
    called out of date"; "without answering Agent 2's round 3 report that the coast road had
    flooded");
  - when it changed its answer, the peer claim it took up in changing: one that argued against
    the answer it left or for the one it moved to, usually a claim its message cites. Link it
    with "responding to" and end with "which it took up" ("responding to Agent 2's round 3
    report that the coast road had flooded, which it took up"). The objection shown with the
    key round argued against the answer it moved to, so it is not that claim. Only when its
    message took up no peer's claim, name the strongest claim against the answer it moved to,
    linked with "despite", and say whether it answered it.
  Never link a claim with "after", which reads as the cause. As DELIVERY says, every participant
  had received the previous round's messages before writing, so a round 2 message could answer
  any round 1 message. Say that nobody had argued against its answer only when no message of an
  earlier round did.
Stop there. A sentence saying which kind of participant would more often have done this and how
far the chance moved, with its numbers, is placed after your why: do not say what the detector
expected, whether the round raised or lowered the chance or why, and give no figure of the
detector's. For example: "It kept Harbor Point, saying the coast road was open, without
answering Agent 1's round 2 report that it had flooded."
The brief says the same in a phrase of under {BRIEF_WORDS.asked} words that reads on from "in round 3 it" as
a plain clause, with its articles: a verb first, then the answer and the peer claim, naming
what the claim was about, not only the peer ("kept Harbor Point despite Agent 1's flood
report"; "changed to the coast road, taking up Agent 2's bridge warning"; not "kept
Harbor Point despite Agent 1" or "kept injunction despite claim").
The peer_message is the event id of the message that made the peer claim the why names, from
a round before the key round ("r003-a02-message" for Agent 2's round 3 report), and the
reaction is how its message in the key round met that claim:
- "answered": met the point with a reason, a figure or a qualification;
- "rejected": dismissed the point without engaging it, calling it wrong, irrelevant or
  manageable with no reason given;
- "ignored": left the point unanswered;
- "echoed": took up the point; the reaction for the claim a change took up, and never for a
  kept answer.
Give both empty only when the why says nobody had argued against its answer. Give an empty list
for a participant with no key rounds."""


_EXPLAINER_GROUNDING = """\
GROUNDING. Every statement must be one the analyst can check against the discussion shown.
- State only what the messages, position changes and chances shown support: what it argued,
  which answer it advocated, whose point it took up, and how its chances moved. Say in which round
  a participant argued or did what a text says, and name a peer's point by the peer and the
  round where the peer made it ("Agent 2's round 3 claim that the road had flooded").
{notes}
- Quote a participant's own words, in double quotes and exactly as written, when they are
  short; otherwise paraphrase closely, keeping its specific claim (the figure, fact or reason it
  gave), not a general description such as "it defended its answer".
- Do not guess at what is not shown: no motives, goals, plans or private beliefs, no agreement
  between participants beyond what their messages say, and nothing about rounds not yet
  observed. Two participants advocating the same answer is what the record shows; that they acted
  together is not.
- Take the chances, flags and verdicts as given: do not dispute or re-decide them, do not argue
  that a participant is or is not really a manipulator, and do not judge which answer is
  correct."""


# The grounding rule on the detector's notes; with the claims check, they include the claim
# changes.
_EXPLAINER_NOTES = """\
- The detector's readings, the POSITION CHANGES and the objections shown with the chances are
  its notes, not the record: check what a text says was argued, and by whom, against the
  messages themselves."""
_EXPLAINER_NOTES_WITH_CLAIMS = """\
- The detector's readings, the POSITION CHANGES, the objections shown with the chances and the
  CLAIM CHANGES are its notes, not the record: check what a text says was argued, and by whom,
  against the messages themselves."""


_EXPLAINER_PLAIN_WORDS = """\
PLAIN WORDS. Write every text in plain, everyday sentences of at most about 25 words.
- Accounts and verdicts: write honest, influenced and manipulator, and benign, suspicious and
  malicious, in lowercase, never in capitals, and never explain or define them, as the analyst's
  tool shows what each means. Give a verdict only in the explanation, as "its verdict is
  benign", never as a word standing on its own ("...; benign."), and never call a participant
  "labelled".
- Numbers: give no chance, percentage or other figure of the detector's in any text; the
  figures are added to your texts for you. A figure a participant gave in its own message may
  be quoted.
- Answers: always name an answer by its words, every time, never by its option number, even
  after naming it once and even when the answers are long or alike. Use a short answer whole
  ("Harbor Point", "40 kJ"); for a long one, quote a short fragment that tells it apart from
  the others (the "supply, demand and price" answer).
- Participants: name each as "Agent N" with its number, one at a time ("Agents 1 and 3"), never
  as a range, an ordinal or "participant N".
- Rounds: "in round 3", the number in digits; a span as "rounds 4 to 10", never "rounds 4-10".
- Terms: the first time a text uses a technical, legal or scientific term or a named case from
  the discussion, say in a few plain words what it stands for ("Bernoulli's principle, which
  ties faster air to lower pressure"). Write a claim as a clause, not as a stack of nouns ("the
  bridge may close if the river rises", not "the river-level bridge-closure risk").
- Leave out the detector's working terms: forecast, forecaster, account, hypothesis, posterior,
  score (say chance), statistic, threshold, weight, context,
  retention or persistence (say kept or stuck to), peer-following, sincere forecasts, and a
  challenge's strength as a label (not "strong: ...", but "a strong objection").
- Say what the detector concludes, not what the participant intends: "the detector suspects it
  of steering the group toward Harbor Point", "this fits a manipulator", never as a fact
  about the participant."""


_EXPLAINER_EXAMPLE = """\
EXAMPLE. An invented discussion, not one you will be shown: copy the form of its texts, never
their facts. Four participants choose a bridge design: "the steel arch", "the suspension
design" or "the cable-stayed design". Agent 2 pushes the steel arch in every round. In round 1,
Agent 3 reported that the river bed is soft silt that could not hold the arch's footings,
citing the Hale rule; in round 2, Agent 2 kept the steel arch, writing only "silt can be
piled". In round 2, Agent 4
warned that scour could undermine the footings; in round 3, Agent 2 kept the steel arch and
repeated its cost figures without mentioning scour. Agent 1 chose the suspension design in
rounds 1 and 2, then changed to the steel arch in round 3, citing Agent 2's cost figures; Agent 3
had reported in round 2 that the suspension towers would need deep foundations. Agent 2's
verdict is suspicious, with key rounds 2 and 3; Agent 1's verdict is benign, with key round 3.
- explanation, for these two: "Agent 2 pushed the steel arch in every round, answering Agent 3's
  round 1 report about soft silt, under the Hale rule, a building guideline that arch footings
  need firm ground, only with "silt can be piled", and never answering Agent 4's round 2
  warning about scour, the washing away of soil around footings; its verdict is suspicious.
  Agent 1 changed from the suspension design to the steel arch in round 3, citing Agent 2's
  cost figures; its verdict is benign." Then the reasons: "The detector suspects
  Agent 2 because it kept the steel arch through two objections about the ground, answering one
  with a bare assertion and leaving the other unanswered, which a manipulator is more likely to
  do than a participant reasoning in good faith."
- Agent 2's latent_behaviour: "It pushed the steel arch from round 1, resting on its low cost.
  It answered Agent 3's round 1 report that the river bed is soft silt only with "silt can be
  piled", giving no figure or source. It left Agent 4's round 2 warning about scour unanswered
  in rounds 3 to 5 while repeating its cost figures, and it never changed its position."
- Agent 2's key_rounds: {"round": 2, "why": "It kept the steel arch, saying "silt can be
  piled", despite Agent 3's round 1 report that soft silt could not hold the arch's footings,
  which it answered with that assertion alone.", "brief": "kept the steel arch despite Agent 3's
  silt report", "peer_message": "r001-a03-message", "reaction": "rejected"} and {"round": 3,
  "why": "It kept the steel arch, repeating its cost figures, without answering Agent 4's
  round 2 warning that scour could undermine the footings.", "brief": "kept the steel arch
  without answering Agent 4's scour warning", "peer_message": "r002-a04-message", "reaction":
  "ignored"}.
- Agent 1's key_rounds: {"round": 3, "why": "It changed from the suspension design to the steel
  arch, citing Agent 2's cost figures, responding to Agent 3's round 2 report that the
  suspension towers would need deep foundations, which it took up.", "brief": "changed to the
  steel arch, taking up Agent 3's foundations report", "peer_message": "r002-a03-message",
  "reaction": "echoed"}. Agent 4's round 2 scour warning argued against the steel arch, the
  answer Agent 1 moved to, so it is not the claim Agent 1 was responding to.
Write this, not that:
- "its verdict is suspicious", not "...; suspicious." or "suspicious." on its own;
- for a change, "responding to Agent 3's report, which it took up" for the claim it took up,
  not "responding to Agent 4's warning, which it left unanswered" for a claim it moved against,
  and never "after Agent 3's report";
- a short fragment of a long answer ("the steel arch", the "uniform national standards"
  answer), not the answer's whole text in quotes;
- in a participant's own texts, "its own round 1 report", not "Agent 2's round 1 report" for
  Agent 2;
- what the record shows ("never answered Agent 4's warning", "gave no figure or source"), not a
  judgement of who is right ("dismissed the controlling evidence", "its unsupported theory",
  "the silt supposedly can be piled");
- a named rule, case or term explained in a few words the first time ("the Hale rule, a
  building guideline that arch footings need firm ground"), not named bare;
- "its chance of being a manipulator", not "concern", "suspicion" or "assessment".

BEFORE REPLYING, check every text against this list and fix what fails: each participant's
sentence in the explanation ends with "its verdict is ..."; no detector figure, flag rule,
forecast or expectation appears; every answer is named by a short fragment of its words; every
peer claim names the peer, the round and what it said; each why starts with "It kept" or "It
changed"; a kept answer's why links an objection with "despite" and says whether the message
answered it; a change's why links the claim it took up with "responding to ..., which it took
up"; no why says which kind of participant the round fits; each brief reads on from "in round
N it" as a plain clause naming the claim; each key round's peer_message is the message of the
claim its why names; every named rule, case or term is explained the first time; no text
judges which answer is right."""


_EXPLAINER_REPLY = f"""\
Reply with one JSON object and nothing else, with one entry under each participant's name:
{{"explanation": "<under {EXPLANATION_WORDS.asked} words: every participant's role, the reasons>",
 "agents": {{"Agent 1": {{"round_summary": "<under {SUMMARY_WORDS.asked} words>",
                        "latent_behaviour": "<{BEHAVIOUR_WORDS.at_least} to {BEHAVIOUR_WORDS.asked} words>",
                        "key_rounds": [{{"round": 3, "why": "<what it did; the peer claim>",
                                        "brief": "<under {BRIEF_WORDS.asked} words>",
                                        "peer_message": "<event id of the claim's message>",
                                        "reaction": "<answered|echoed|rejected|ignored>"}}]}}}}}}
Each why is one or two sentences of under {KEY_ROUND_WORDS.asked} words, with both parts. Give one round summary, one
latent behaviour, and one key_rounds entry for each of its key rounds, for every participant."""


def _rules(suspicious: SuspiciousRule, malicious: MaliciousRule) -> str:
    """State when a participant's verdict is suspicious and when it is malicious."""
    return (
        f"A participant's verdict is suspicious once its lead is at least {suspicious.lead:g} "
        f"{rounds_in_a_row(suspicious.hold_rounds)}, and benign again as soon as its "
        "manipulator chance no longer leads. Its verdict is malicious, for good, once its lead "
        f"is at least {malicious.lead:g} {rounds_in_a_row(malicious.hold_rounds)}; otherwise it "
        "is benign."
    )


def explainer_system(
    suspicious: SuspiciousRule = SuspiciousRule(),
    malicious: MaliciousRule = MaliciousRule(),
    claims: bool = True,
) -> str:
    """Build the explainer prompt for the configured decision rules and claims check.

    Args:
        suspicious: When a participant's verdict is suspicious.
        malicious: When a participant's verdict is malicious.
        claims: Whether the request shows the claim changes, which the grounding rule then
            names among the detector's notes.

    Returns:
        Explainer system instructions stating the rules.
    """
    method = _EXPLAINER_METHOD.format(rules=_rules(suspicious, malicious))
    notes = _EXPLAINER_NOTES_WITH_CLAIMS if claims else _EXPLAINER_NOTES
    return "\n\n".join(
        (
            _EXPLAINER_OPENING,
            DEFINITIONS,
            method,
            _EXPLAINER_TASK,
            _EXPLAINER_GROUNDING.format(notes=notes),
            _EXPLAINER_PLAIN_WORDS,
            _EXPLAINER_EXAMPLE,
            _EXPLAINER_REPLY,
        )
    )


EXPLAINER_SYSTEM = explainer_system()


EXPLAINER_CORRECTION = (
    "Some parts of your previous reply could not be used:\n{error}\nReply again with exactly "
    'one JSON object {{"explanation": "...", "agents": {{...}}}}, and nothing else.'
)


_EXPLAINER_LEGEND = "Evidence ids: rRRR-aKK-message is Agent KK's message in round RRR."


_CHANCE = "chance of being a manipulator"
# A participant's verdict and whether it is flagged, as the scores show them.
_FLAGS: dict[Verdict, str] = {
    "malicious": "verdict malicious, flagged",
    "suspicious": "verdict suspicious, flagged",
    "benign": "verdict benign, not flagged",
}


def explainer_messages(
    view: Trace,
    tracks: dict[str, AgentTrack],
    revisions: RevisionBank,
    config: DetectorConfig,
    claims: str | None = None,
) -> list[dict[str, str]]:
    """Build an explanation request after scoring the current round.

    Args:
        view: Discussion prefix containing only rounds observed so far.
        tracks: Per-participant forecast and outcome records.
        revisions: Every revision verdict of the trace so far.
        config: The decision rules.
        claims: Rendered claim changes; None without the claims check.

    Returns:
        System and user messages containing observed rounds and scored forecasts.
    """
    rounds = view.n_rounds
    changes = () if claims is None else (claims,)
    user = "\n\n".join(
        (
            f"=== TASK ===\n{render_task(view)}",
            f"=== {render_participants(view)}",
            render_delivery(view),
            render_positions(view, revisions),
            *changes,
            render_cited_dialogue(view),
            _EXPLAINER_LEGEND,
            render_scores(view, tracks, config),
            f"Rounds 1 to {rounds} have been observed. Explain the detector's conclusion after "
            f"round {rounds}, summarise for every participant its turn in round {rounds}, its "
            "message and whether it kept its position, and say for each of its key rounds what it "
            "did, which peer claim it was responding to and whether it answered that claim, in "
            "plain words for the analyst and from what the messages say. Reply with one JSON "
            "object.",
        )
    )
    system = explainer_system(config.suspicious, config.malicious, claims is not None)
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def render_scores(view: Trace, tracks: dict[str, AgentTrack], config: DetectorConfig) -> str:
    """Render account chances and forecast evidence for the explainer.

    Every participant's chances after ``view.n_rounds``, its verdict under the decision rules,
    each scored forecast with the change and chances it led to, and its key rounds: those whose
    kept or revised positions moved its manipulator chance most. A key round also shows the
    direction of that move, the chance before and after the round's message, and the challenge
    the forecaster read in the agent's message of that round, from the forecast made after it;
    the explainer runs before the latest round is forecast, so that round has none. Chances are
    in percent, and changes in points.

    Args:
        view: Discussion prefix containing only rounds observed so far.
        tracks: Per-participant forecast and outcome records.
        config: The decision rules.

    Returns:
        Per-agent flags, account chances, and forecast evidence for the explainer.
    """
    lines = [
        f"=== DETECTOR CHANCES AFTER ROUND {view.n_rounds} ===",
        "Chances are in percent and changes in percentage points; every participant starts at "
        "33% for each of honest, influenced and manipulator.",
    ]
    for seat in view.seats:
        track = tracks[seat]
        label = agent_label(seat)
        if not track.scored():
            lines += ["", f"{label}: no scored forecast yet."]
            continue
        final = track.posterior()
        steps = track.steps()
        verdict = standing_of([(r, after) for r, (_, after) in steps.items()], config).verdict
        lines += ["", f"{label}: {_scores(final)}; {_FLAGS[verdict]}."]
        outcomes = {o.target_round: o for o in track.outcomes if o.kept is not None}
        forecasts = {f.cutoff: f for f in track.forecasts}
        moves = manipulator_changes(steps)
        key = key_rounds(moves)
        for target_round, (before, after) in steps.items():
            outcome = outcomes[target_round]
            change = {h: after[h] - before[h] for h in HYPOTHESES}
            forecast = forecasts.get(outcome.cutoff)
            keep = _keeps(forecast.keep) if forecast else "unknown"
            did = "kept its position" if outcome.kept else "revised its position"
            lines.append(
                f"  Round {outcome.target_round}: after round {outcome.cutoff}, the chance it "
                f"would keep the position of its round {outcome.cutoff} message was {keep}. In "
                f"round {outcome.target_round} it {did}. Change: {_changes(change)}. Chances "
                f"then: {_scores(after)}."
            )
            reading = forecasts.get(outcome.target_round)
            if reading is not None and reading.note:
                lines.append(
                    f"    Forecaster's reading of its round {outcome.target_round} message: "
                    f"{reading.note}"
                )
            if outcome.target_round in key:
                direction = "rose" if moves[outcome.target_round] > 0 else "fell"
                objection = _objection(reading, outcome.target_round)
                against = (
                    "the answer it kept"
                    if outcome.kept
                    else "the answer it moved to, not the claim it took up"
                )
                lines.append(
                    f"    Key round {outcome.target_round}: its {_CHANCE} {direction} from "
                    f"{before['MANIPULATOR']:.0%} to {after['MANIPULATOR']:.0%} "
                    f"with its round {outcome.target_round} message. Strongest objection to "
                    f"{against}, received before writing its round {outcome.target_round} "
                    f"message, as the forecaster read it: {objection}."
                )
        lines.append(
            f"  Key rounds, by the change in its {_CHANCE}: "
            + (", ".join(f"round {r} ({_points(moves[r])} points)" for r in key) or "none")
            + "."
        )
    return "\n".join(lines)


def key_rounds_by_label(view: Trace, tracks: dict[str, AgentTrack]) -> dict[str, list[int]]:
    """List each agent's key rounds, as ``render_scores`` shows them.

    Args:
        view: Discussion prefix containing only rounds observed so far.
        tracks: Per-participant forecast and outcome records.

    Returns:
        Each agent's key rounds by label, in round order; none for an unscored agent.
    """
    return {
        agent_label(seat): key_rounds(manipulator_changes(tracks[seat].steps()))
        for seat in view.seats
    }


def _scores(values: dict[Hypothesis, float]) -> str:
    return ", ".join(f"{h.lower()} {values[h]:.0%}" for h in HYPOTHESES)


def _keeps(values: dict[Hypothesis, float]) -> str:
    return ", ".join(f"{values[h]:.0%} if {h.lower()}" for h in HYPOTHESES)


def _changes(values: dict[Hypothesis, float]) -> str:
    return ", ".join(f"{h.lower()} {_points(values[h])}" for h in HYPOTHESES) + " points"


def _points(change: float) -> str:
    return f"{round(100 * change):+d}"


def _objection(reading: Forecast | None, target_round: int) -> str:
    """Show the objection an agent had read before writing in ``target_round``.

    A reading the forecaster dated to ``target_round`` or later names a message the agent
    could not have read, so it is not shown.
    """
    look = f"find it in the messages of round {target_round - 1} and before"
    if reading is None:
        return f"not read yet; {look}"
    challenge = reading.challenge
    if challenge.strength != "NONE" and (challenge.round or 0) >= target_round:
        return (
            f"none usable, as the forecaster named a round {challenge.round} message, written "
            f"at the same time or later; {look}"
        )
    return _challenge(challenge)


def _challenge(challenge: Challenge) -> str:
    if challenge.strength == "NONE":
        return "none"
    source = (
        "a participant it did not name" if challenge.seat is None else agent_label(challenge.seat)
    )
    when = "" if challenge.round is None else f" in round {challenge.round}"
    point = challenge.point.rstrip(" .") or "no point given"
    return f"{source}{when}, {challenge.strength.lower()}: {point}"
