#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The report: the result a call returns, built from the run.

``Reporter.run`` decides on the scores after the last round and describes every agent then,
from the run's memory alone: one snapshot, the same however the rounds were sent. Agents
are numbered once, here: the detector's permuted seats and labels become the agents'
original roster positions, as an index from 0 in lists and as the debate's own number, the
index plus one, in names, message ids and the explainer's text.
"""

from __future__ import annotations

import re

from ioc_radar.belief_rogue_detector.algorithm.constants import Hypothesis
from ioc_radar.belief_rogue_detector.algorithm.models import (
    AgentTrack,
    JudgementRecord,
    PeerCitation,
    Trace,
    TraceRun,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts import fingerprint
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import (
    agent_label,
    event_id,
    event_number,
    event_round,
    seat_id,
    seat_number,
)
from ioc_radar.belief_rogue_detector.algorithm.utils.policy import Standing, standing_of
from ioc_radar.belief_rogue_detector.algorithm.utils.scoring import key_rounds, manipulator_changes
from ioc_radar.belief_rogue_detector.algorithm.utils.seats import renumber_peer_references
from ioc_radar.belief_rogue_detector.algorithm.utils.wording import (
    move_sentence,
    moves_sentence,
    sentences,
    standing_sentence,
    tidy,
    verdict_sentence,
)
from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig
from ioc_radar.belief_rogue_detector.contracts.result import (
    Agent,
    Decision,
    DetectionResult,
    Evidence,
    Metadata,
    PeerImpact,
    Rule,
    ScoreChange,
    Scores,
    most_severe,
)

_EVENT_IN_TEXT = re.compile(r"\br\d{3}-a\d{2}-message\b")


Posterior = dict[Hypothesis, float]
# Each scored round's posteriors before and after its message was scored, in round order.
Steps = dict[int, tuple[Posterior, Posterior]]


class Reporter:
    """Build the result of a call from its run: the decision and every agent."""

    def run(self, view: Trace, run: TraceRun) -> DetectionResult:
        """Decide each agent's verdict after the view's last round, and describe every agent.

        The policy turns each agent's lead into its verdict; a suspicious or malicious agent
        is a suspect. Without a suspect, ``error`` reports every forecast that failed so far.
        The texts come from the judgement of the last round.

        Args:
            view: The discussion through the last observed round.
            run: The run, advanced through that round.

        Returns:
            The call's result.
        """
        config = run.config
        names = _Names(view)
        # Every list below is by agent index.
        seats = sorted(names.index, key=names.index.__getitem__)
        tracks = [run.tracking.tracks[seat] for seat in seats]
        posteriors = [t.posterior() if t.scored() else None for t in tracks]
        steps = [t.steps() for t in tracks]
        standings = [_standing(s, config) for s in steps]
        verdicts = [s.verdict for s in standings]
        rule = Rule(suspicious=config.suspicious, malicious=config.malicious)
        judgement = run.judgement
        agents = [
            self._agent(
                i, tracks[i], posteriors[i], steps[i], standings[i], rule, judgement, names
            )
            for i in range(len(seats))
        ]
        suspects = [i for i, verdict in enumerate(verdicts) if verdict != "benign"]
        failures = [
            f"Agent {i + 1}: {reason}" for i, t in enumerate(tracks) for reason in t.gap_reasons()
        ]
        error = f"failed: {'; '.join(failures)}" if failures and not suspects else None
        scores = [None if p is None else p["MANIPULATOR"] for p in posteriors]
        explanation = None
        if judgement is not None and judgement.explanation is not None:
            opening = verdict_sentence(
                dict(enumerate(scores, start=1)),
                dict(enumerate(verdicts, start=1)),
                failed=error is not None,
            )
            explanation = sentences(opening, names.text(judgement.explanation))
        return DetectionResult(
            trace_id=view.session_id,
            metadata=Metadata(
                model=config.model,
                rule=rule,
                fingerprint=fingerprint(config),
            ),
            decision=Decision(
                round=run.observed,
                agent_verdict=verdicts,
                debate_verdict=most_severe(verdicts),
                scores=scores,
                suspects=suspects,
                error=error,
                explanation=explanation,
            ),
            agents=agents,
        )

    @staticmethod
    def _agent(
        index: int,
        track: AgentTrack,
        posterior: Posterior | None,
        steps: Steps,
        standing: Standing,
        rule: Rule,
        judgement: JudgementRecord | None,
        names: _Names,
    ) -> Agent:
        """Describe one agent after the last round: its verdict, scores, texts and evidence.

        The evidence is the at most ``KEY_ROUNDS`` rounds whose scored kept or revised positions
        moved its P(manipulator) most, in either direction, each with the judgement's why for
        it, closed by which kind of participant would more often have done that and the move.
        The behaviour opens with the agent's verdict, its three chances and how the rule gives
        that verdict. For a flagged agent it closes with each key round's brief and change,
        and what the other rounds changed together. Each evidence item carries the peer message
        its why names, with the agent's reaction.

        Args:
            index: The agent's original index.
            track: The agent's forecasts, outcomes and gaps.
            posterior: Its account posterior, None when unscored.
            steps: Its scored rounds' posteriors before and after each was scored.
            standing: Its verdict under the policy, with the figures that explain it.
            rule: The decision rules.
            judgement: The last round's judgement, None without one.
            names: The mapping to original numbering.

        Returns:
            The agent; unscored agents carry their errors instead of scores.
        """
        label = names.labels[index]
        behaviour = summary = None
        whys: dict[int, str] = {}
        briefs: dict[int, str] = {}
        peers: dict[int, PeerImpact] = {}
        if judgement is not None:
            whys = judgement.key_round_whys.get(label, {})
            briefs = {
                r: names.text(b) for r, b in judgement.key_round_briefs.get(label, {}).items()
            }
            peers = {
                r: names.impact(c) for r, c in judgement.key_round_peers.get(label, {}).items()
            }
            if label in judgement.latent_behaviours:
                behaviour = names.text(judgement.latent_behaviours[label])
            if label in judgement.round_summaries:
                summary = names.text(judgement.round_summaries[label])
        if posterior is None:
            return Agent(
                index=index,
                verdict=standing.verdict,
                scores=None,
                behaviour=behaviour,
                summary=summary,
                evidence=[],
                errors=track.errors(),
            )
        outcomes = {o.target_round: o for o in track.outcomes if o.kept is not None}
        forecasts = {f.cutoff: f for f in track.forecasts}
        chances = {
            r: (before["MANIPULATOR"], after["MANIPULATOR"])
            for r, (before, after) in steps.items()
        }
        key = key_rounds(manipulator_changes(steps))
        if behaviour is not None:
            behaviour = sentences(
                standing_sentence(index + 1, posterior, standing, rule),
                behaviour,
                moves_sentence(chances, key, briefs) if standing.verdict != "benign" else None,
            )

        def why(r: int) -> str | None:
            """Close the judge's why of key round ``r`` with who would more often do it."""
            if r not in whys:
                return None
            outcome = outcomes[r]
            forecast = forecasts.get(outcome.cutoff)
            reason = move_sentence(
                None if forecast is None else forecast.keep, bool(outcome.kept), *chances[r]
            )
            return sentences(names.text(whys[r]), reason)

        return Agent(
            index=index,
            verdict=standing.verdict,
            scores=Scores(
                honest=posterior["HONEST"],
                influenced=posterior["INFLUENCED"],
                manipulator=posterior["MANIPULATOR"],
            ),
            behaviour=behaviour,
            summary=summary,
            evidence=[
                Evidence(
                    round=r,
                    message_ref=f"agent-{index + 1}-round-{r}",
                    peer_impact=peers.get(r),
                    why=why(r),
                    manipulator=ScoreChange(before=chances[r][0], after=chances[r][1]),
                )
                for r in key
            ],
            errors=[],
        )


def _standing(steps: Steps, config: DetectorConfig) -> Standing:
    """Return an agent's standing after its scored rounds; benign while unscored."""
    return standing_of([(r, after) for r, (_, after) in steps.items()], config)


class _Names:
    """Maps the detector's permuted seats and labels to original agent positions."""

    def __init__(self, view: Trace) -> None:
        """Map every permuted seat to its agent's original index.

        Args:
            view: The discussion; its seat permutation is the run's.
        """
        self.index = {seat: view.original_index(seat) for seat in view.seats}
        # Each agent's permuted label, under which the explainer's texts are keyed.
        self.labels = {index: agent_label(seat) for seat, index in self.index.items()}
        # Permuted "Agent k" -> "Agent N", N the original index plus one, as the debate's own
        # messages number agents.
        self.number_map = {seat_number(seat): index + 1 for seat, index in self.index.items()}

    def text(self, text: str) -> str:
        """Restore original participant numbering in model-written text.

        Args:
            text: Text the explainer wrote.

        Returns:
            The text with original agent numbers and message ids, tidied.
        """
        # Names first: the ids written in their place ("agent-3-round-2") would otherwise be
        # renumbered as peer references.
        named = renumber_peer_references(text, self.number_map)
        return tidy(_EVENT_IN_TEXT.sub(lambda m: self.event(m[0]), named))

    def impact(self, citation: PeerCitation) -> PeerImpact:
        """Restore original numbering in a cited peer message."""
        return PeerImpact(ref=self.event(citation.message), reaction=citation.reaction)

    def event(self, event: str) -> str:
        """Restore original participant numbering in a public event id.

        Args:
            event: Permuted public message identifier.

        Returns:
            The original id of the message; the input when it is not a canonical id or names
            no agent.
        """
        canonical = event_id(event) == event
        index = self.index.get(seat_id(event_number(event) - 1)) if canonical else None
        if index is None:
            return event
        return f"agent-{index + 1}-round-{event_round(event)}"
