#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The stage: ask the LLM to explain the verdicts so far, and keep what is fit to publish."""

from __future__ import annotations

import re
from typing import Any, cast, get_args

from pydantic import BaseModel, ConfigDict

from ioc_radar.belief_rogue_detector.algorithm.components.base import (
    NO_ENTRY,
    Answer,
    LLMStage,
    Validator,
)
from ioc_radar.belief_rogue_detector.algorithm.components.explainer.style import (
    TextKind,
    strip_brief_opening,
    strip_label_prefix,
    strip_round_opening,
    style_problems,
)
from ioc_radar.belief_rogue_detector.algorithm.constants import (
    BEHAVIOUR_WORDS,
    BRIEF_WORDS,
    EXPLANATION_WORDS,
    KEY_ROUND_WORDS,
    SUMMARY_WORDS,
    WordLimit,
)
from ioc_radar.belief_rogue_detector.algorithm.llm.parsing import nonempty_text
from ioc_radar.belief_rogue_detector.algorithm.llm.schema import validate_reply
from ioc_radar.belief_rogue_detector.algorithm.models import (
    JudgementRecord,
    PeerCitation,
    RevisionBank,
    Trace,
    TraceRun,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts import (
    EXPLAINER_CORRECTION,
    explainer_messages,
    key_rounds_by_label,
    render_claim_changes,
)
from ioc_radar.belief_rogue_detector.algorithm.replies.explanation import (
    AgentExplanation,
    ExplainerReply,
    KeyRoundWhy,
    explainer_schema,
)
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import (
    agent_label,
    event_id,
    event_number,
    event_round,
    message_id,
)
from ioc_radar.belief_rogue_detector.algorithm.utils.seats import named_agents
from ioc_radar.belief_rogue_detector.contracts.result import Reaction

# How an agent reacted to a cited peer message.
REACTIONS: tuple[Reaction, ...] = get_args(Reaction)
# The reaction to the claim a revised position took up.
TOOK_UP: Reaction = "echoed"
# A peer claim named with its round, as in "Agent 2's round 3 report".
PEER_CLAIM = re.compile(r"\bAgent \d+'s round \d+\b")
# A peer claim linked as the cause of a change, as in "responding to Agent 2's round 3 report".
RESPONDING = re.compile(r"\bresponding to\b", re.IGNORECASE)
# Characters of an unusable reference quoted back to the model, at most.
QUOTED_CHARS = 40


class AgentText(BaseModel):
    """One text the explainer writes for each agent."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    # The text's field in an agent's entry of the reply.
    field: str
    # The key collecting the text by agent label, in the checked reply and the judgement.
    collected_as: str
    # The kind of text, which selects the writing rules that apply.
    kind: TextKind
    words: WordLimit


class KeyRoundsChecked(BaseModel):
    """The outcome of checking one agent's key rounds: what is kept by round, and problems."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    whys: dict[int, str]
    briefs: dict[int, str]
    peers: dict[int, PeerCitation]
    errors: list[str]


# Each round summary describes the agent's round-r turn, its message and whether it kept its
# position.
SUMMARY = AgentText(
    field="round_summary", collected_as="round_summaries", kind="summary", words=SUMMARY_WORDS
)
# Each latent behaviour describes the agent's conduct over the discussion.
BEHAVIOUR = AgentText(
    field="latent_behaviour",
    collected_as="latent_behaviours",
    kind="behaviour",
    words=BEHAVIOUR_WORDS,
)
# In the order an agent's entry is checked.
AGENT_TEXTS = (SUMMARY, BEHAVIOUR)
# The keys collecting each agent's key-round whys, briefs and peer messages by round, in the
# checked reply.
KEY_ROUND_WHYS = "key_round_whys"
KEY_ROUND_BRIEFS = "key_round_briefs"
KEY_ROUND_PEERS = "key_round_peers"


class Explainer(LLMStage):
    """Ask the LLM to explain the verdicts so far, and keep only what is fit to publish.

    ``run`` asks once per round and returns the round's judgement, which the report turns
    into the result's ``explanation``, each agent's ``behaviour`` and ``summary``, and each
    evidence item's ``why`` and ``peer_impact``.
    """

    reply_model = ExplainerReply
    correction = EXPLAINER_CORRECTION

    def run(self, view: Trace, run: TraceRun) -> JudgementRecord:
        """Ask the explainer to explain the conclusion after ``view.n_rounds`` to the reader.

        Args:
            view: Discussion prefix containing only rounds observed so far.
            run: Stages, accumulated outcomes, verdicts and claim changes for this discussion.

        Returns:
            The run's ``judgement``, from :meth:`_judgement`.
        """
        tracks, config = run.tracking.tracks, run.config
        validator = ExplanationValidator(view, key_rounds_by_label(view, tracks), run.revisions)
        answer = self.ask(
            explainer_messages(
                view,
                tracks,
                run.revisions,
                config,
                claims=render_claim_changes(view, run.claims) if config.claims else None,
            ),
            validator,
            schema=explainer_schema(validator.labels),
        )
        return self._judgement(view.n_rounds, answer)

    @staticmethod
    def _judgement(round_number: int, answer: Answer) -> JudgementRecord:
        """Build the run's ``judgement`` for one explainer request.

        Args:
            round_number: Last observed round.
            answer: The request's answer: the checked reply, None when no reply was usable.

        Returns:
            The round, the explanation, and each agent's round summary, its latent behaviour,
            and its key-round whys, briefs and peer messages by agent label; empty without a
            usable reply.
        """
        explained = answer.value or {}
        return JudgementRecord(
            round=round_number,
            explanation=explained.get("explanation"),
            round_summaries=explained.get(SUMMARY.collected_as, {}),
            latent_behaviours=explained.get(BEHAVIOUR.collected_as, {}),
            key_round_whys=explained.get(KEY_ROUND_WHYS, {}),
            key_round_briefs=explained.get(KEY_ROUND_BRIEFS, {}),
            key_round_peers=explained.get(KEY_ROUND_PEERS, {}),
        )


class ExplanationValidator(Validator):
    """Keep each text within its limit, and each key round's why with a readable peer message.

    Each text must be within its word limit; one that is not, or an agent without an entry, is
    sent back, and a correction keeps the texts it does not replace. A key round's why may
    name a non-empty message from another agent, written before that round, with one of the
    ``REACTIONS``; a bad one is dropped and sent back for the correction. So is every key
    round without a usable why, and every listed round that is not a key round. A text that
    writes what the report adds or the reader's tool shows (:meth:`_style`) is kept, and sent
    back.
    """

    def __init__(
        self, view: Trace, key_rounds: dict[str, list[int]], revisions: RevisionBank
    ) -> None:
        """Bind the agents explained, the messages they may cite, their key rounds and verdicts.

        Args:
            view: Discussion prefix containing only rounds observed so far.
            key_rounds: Each agent's key rounds by label, as the request shows them.
            revisions: Every revision verdict of the trace so far.
        """
        self.labels = [agent_label(seat) for seat in view.seats]
        self._delivered = self.delivered_messages(view)
        self._key_rounds = key_rounds
        # The rounds in which each agent's message revised its position, by its label.
        self._revised = {
            (agent_label(v.seat), v.round) for v in revisions.revisions if v.verdict == "REVISED"
        }

    def check(self, reply: ExplainerReply) -> tuple[dict[str, Any] | None, list[str]]:
        """Check the explanation, then each agent's texts and key-round whys, briefs and peers.

        The explanation must be non-empty and within its word limit. Each agent's entry is
        parsed on its own; its texts (``AGENT_TEXTS``) and key rounds are kept when usable,
        without rejecting the reply. A missing or malformed entry, and a text that is empty
        or over its limit, is sent back for the correction.

        Args:
            reply: The parsed reply.

        Returns:
            The explanation, and each agent's texts and key rounds, with the problems the
            correction should fix; or no value when the explanation is unusable.
        """
        explanation = self._usable_text(reply.explanation, EXPLANATION_WORDS.most)
        if explanation is None:
            return None, [
                f"explanation must be a non-empty string of at most {EXPLANATION_WORDS.most} words"
            ]
        checked: dict[str, Any] = {
            "explanation": explanation,
            KEY_ROUND_WHYS: {},
            KEY_ROUND_BRIEFS: {},
            KEY_ROUND_PEERS: {},
        }
        general = self._style("explanation", explanation, "explanation")
        for spec in AGENT_TEXTS:
            checked[spec.collected_as] = {}
        problems: dict[str, list[str]] = {}
        for label in self.labels:
            if label not in reply.agents:
                problems[label] = [NO_ENTRY]
                continue
            entry, error = validate_reply(AgentExplanation, reply.agents[label])
            if entry is None:
                problems[label] = [error]
                continue
            found: list[str] = []
            for spec in AGENT_TEXTS:
                agent_text = self._usable_text(getattr(entry, spec.field), spec.words.most)
                if agent_text is None:
                    found.append(
                        f"{spec.field} must be a non-empty string of at most "
                        f"{spec.words.most} words"
                    )
                    continue
                checked[spec.collected_as][label] = agent_text
                found += self._style(spec.field, agent_text, spec.kind, own=label)
            rounds = self._check_key_rounds(
                entry.key_rounds, self._key_rounds.get(label, []), label
            )
            for key, kept in (
                (KEY_ROUND_WHYS, rounds.whys),
                (KEY_ROUND_BRIEFS, rounds.briefs),
                (KEY_ROUND_PEERS, rounds.peers),
            ):
                if kept:
                    checked[key][label] = kept
            found += rounds.errors
            if found:
                problems[label] = found
        listed = [f"- explanation: {'; '.join(general)}"] if general else []
        return checked, [*listed, *self.agent_problems(problems)]

    def merge(self, earlier: Any, value: Any) -> Any:
        """Keep each agent's texts and key rounds the correction gives, else the first reply's.

        Args:
            earlier: The first reply's checked value, or None.
            value: The correction's checked value.

        Returns:
            The correction's explanation, with each agent's collection of each kind taken
            from the correction when it has one, else from the first reply.
        """
        if earlier is None:
            return value
        kinds = [spec.collected_as for spec in AGENT_TEXTS]
        kinds += [KEY_ROUND_WHYS, KEY_ROUND_BRIEFS, KEY_ROUND_PEERS]
        return {**value, **{kind: {**earlier[kind], **value[kind]} for kind in kinds}}

    def _style(
        self, field: str, text: str, kind: TextKind, *, own: str | None = None
    ) -> list[str]:
        """List what a usable text writes that the report adds or the reader's tool shows.

        Args:
            field: The text's name in the correction request.
            text: The text, within its word limit.
            kind: The kind of text.
            own: The label of the agent the text is about, None for the explanation.

        Returns:
            The problems :func:`style_problems` finds.
        """
        return style_problems(field, text, kind, own=own)

    @staticmethod
    def delivered_messages(view: Trace) -> frozenset[str]:
        """List the non-empty messages written before the last observed round.

        Every agent had them delivered before its latest turn; a key round may cite those of
        the other participants written before it (:meth:`_why_uncitable`).

        Args:
            view: Discussion prefix containing only rounds observed so far.

        Returns:
            Their message ids.
        """
        return frozenset(
            message_id(peer, r)
            for r in range(1, view.n_rounds)
            for peer in view.seats
            if view.turn(peer, r).text.strip()
        )

    @staticmethod
    def _usable_text(value: Any, cap: int) -> str | None:
        """Collapse the whitespace of a text within its word limit.

        Args:
            value: Untrusted text.
            cap: Maximum word count.

        Returns:
            The collapsed text, or None when it is not a non-empty string or is over the limit.
        """
        text = nonempty_text(value)
        return text if text is not None and len(text.split()) <= cap else None

    def _why_uncitable(self, event: str | None, label: str, *, turn: int) -> str | None:
        """Say why an agent may not cite an event: the one rule of what is citable.

        An agent may cite another participant's non-empty message from a round before the
        turn the citation is about, delivered to it before that turn.

        Args:
            event: Canonical event id, or None when the reference is not one.
            label: The citing agent's label.
            turn: The round of the turn the citation is about.

        Returns:
            The reason, phrased to follow "which"; None when the message may be cited.
        """
        if event is None:
            return "is not the id of a message"
        if label == f"Agent {event_number(event)}":
            return "is its own message"
        if event_round(event) >= turn:
            return (
                f"is a round {event_round(event)} message, not delivered before its round "
                f"{turn} turn; give the earlier message where that peer made the point"
            )
        if event not in self._delivered:
            return "names no message delivered to it before its turn"
        return None

    def _check_key_rounds(
        self, listed: list[KeyRoundWhy], expected: list[int], label: str
    ) -> KeyRoundsChecked:
        """Check the whys, briefs and peer messages an agent's entry gives for its key rounds.

        Each key round needs one non-empty why within ``KEY_ROUND_WORDS``, kept without an
        account name or its own round heading it (:func:`strip_label_prefix`,
        :func:`strip_round_opening`), and a brief within ``BRIEF_WORDS``, kept without the
        "In round N, it" a sentence would open with; each is kept without the other. A why
        that names a peer claim with its round needs that claim's message
        (:meth:`_check_key_round_peer`). A round listed that is not a key round, or listed
        again, is dropped.

        Args:
            listed: The entry's key rounds, with their whys, briefs and peer messages.
            expected: The agent's key rounds, as the request shows them.
            label: The agent's label.

        Returns:
            Each usable why, brief and peer message by round, and the problems to correct.
        """
        whys: dict[int, str] = {}
        briefs: dict[int, str] = {}
        peers: dict[int, PeerCitation] = {}
        errors: list[str] = []
        seen: set[int] = set()
        for item in listed:
            if item.round not in expected:
                rounds = ", ".join(str(r) for r in expected) or "none"
                errors.append(
                    f"key_rounds lists round {item.round}, which is not one of its key rounds "
                    f"({rounds})"
                )
                continue
            if item.round in seen:
                errors.append(f"key_rounds lists round {item.round} twice")
                continue
            seen.add(item.round)
            why = self._usable_text(item.why, KEY_ROUND_WORDS.most)
            if why is None:
                errors.append(
                    f"key_rounds round {item.round} needs a why of one or two non-empty "
                    f"sentences, at most {KEY_ROUND_WORDS.most} words"
                )
            else:
                whys[item.round] = strip_round_opening(strip_label_prefix(why), item.round)
                errors += self._style(f"key_rounds round {item.round} why", why, "why", own=label)
                peer, problem = self._check_key_round_peer(item, why, label)
                if peer is not None:
                    peers[item.round] = peer
                if problem is not None:
                    errors.append(f"key_rounds round {item.round} {problem}")
            brief = self._usable_text(item.brief, BRIEF_WORDS.most)
            if brief is None:
                errors.append(
                    f"key_rounds round {item.round} needs a brief of at most {BRIEF_WORDS.most} "
                    'words, following "in round N it"'
                )
            else:
                briefs[item.round] = strip_brief_opening(strip_label_prefix(brief))
                errors += self._style(
                    f"key_rounds round {item.round} brief", brief, "brief", own=label
                )
        errors += [f"key_rounds misses key round {r}" for r in expected if r not in seen]
        return KeyRoundsChecked(whys=whys, briefs=briefs, peers=peers, errors=errors)

    def _check_key_round_peer(
        self, item: KeyRoundWhy, why: str, label: str
    ) -> tuple[PeerCitation | None, str | None]:
        """Check the message a key round's why names its peer claim from, and the reaction.

        The message must be one the agent may cite before that round's turn
        (:meth:`_why_uncitable`), with one of the ``REACTIONS``, from a participant and a
        round the why names. A why naming no peer claim with its round may give none. The
        reaction must fit the turn (:func:`_why_misfit`); a citation that does not is kept,
        and sent back.

        Args:
            item: The key round's entry.
            why: Its usable why.
            label: The agent's label.

        Returns:
            The kept citation, None when there is none usable; and the problem to correct,
            phrased to follow "key_rounds round N", None without one.
        """
        if not item.peer_message.strip():
            if PEER_CLAIM.search(why) is None:
                return None, None
            return None, ("needs the peer_message of the claim its why names, with its reaction")
        event = event_id(item.peer_message)
        reason = self._why_uncitable(event, label, turn=item.round) or _why_no_reaction(
            item.reaction
        )
        if event is None or reason is not None:
            return None, f"peer_message {item.peer_message[:QUOTED_CHARS]!r} {reason}"
        number, peer_round = event_number(event), event_round(event)
        if number not in named_agents(why) or not re.search(rf"\bround {peer_round}\b", why):
            return None, (
                f"peer_message {event} is Agent {number}'s round {peer_round} message, but its "
                "why does not name it: give the message of the claim the why names"
            )
        reaction = cast(Reaction, item.reaction)
        problem = _why_misfit(
            reaction,
            changed=(label, item.round) in self._revised,
            responding=RESPONDING.search(why) is not None,
        )
        return PeerCitation(message=event, reaction=reaction), problem


def _why_misfit(reaction: Reaction, *, changed: bool, responding: bool) -> str | None:
    """Say why a key round's peer claim does not fit its turn, to follow "key_rounds round N".

    A revised position is linked with "responding to" only to the claim it took up; a kept
    position's claim is an objection it answered, rejected or ignored, never one it echoed.

    Args:
        reaction: The reaction its peer_message gives.
        changed: Whether the agent's message revised its position in that round.
        responding: Whether the why links the claim with "responding to".

    Returns:
        The problem, None when the claim fits.
    """
    if changed and responding and reaction != TOOK_UP:
        return (
            f"changed its position, but its why links with 'responding to' a claim it {reaction}: "
            "name the claim it took up in changing, with 'which it took up' and the reaction "
            f"{TOOK_UP}, or link a claim it moved against with 'despite'"
        )
    if not changed and reaction == TOOK_UP:
        return (
            f"kept its position, but its peer_message has the reaction {TOOK_UP}: give the "
            "strongest objection it kept its position against, and whether it answered, rejected "
            "or ignored it"
        )
    return None


def _why_no_reaction(reaction: str) -> str | None:
    """Say why a citation's reaction is unusable, phrased to follow "which"; None if usable."""
    if reaction in REACTIONS:
        return None
    choices = f"{', '.join(REACTIONS[:-1])} or {REACTIONS[-1]}"
    return f"has the reaction {reaction[:QUOTED_CHARS]!r}, not one of {choices}"
