#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Writing rules of the explainer's texts: what a text leaves out, and how it is tidied.

A text that breaks a rule is kept, and the problem is sent back for the correction: the
rules cover what the report adds around a text or the reader's tool shows beside it. The
``strip_*`` helpers drop what a text repeats of the result around it.
"""

from __future__ import annotations

import re
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict

# The kinds of text the explainer writes: the explanation, each agent's round summary and
# latent behaviour, and each key round's why and brief.
TextKind = Literal["explanation", "summary", "behaviour", "why", "brief"]
_ALL: frozenset[TextKind] = frozenset(get_args(TextKind))
# A round summary may report a participant's own figures and words.
_NOT_SUMMARY = _ALL - {"summary"}
# A key round's why and brief stop after the peer claim.
_KEY_ROUND: frozenset[TextKind] = frozenset({"why", "brief"})


class StyleRule(BaseModel):
    """One thing a kind of text must not write."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    pattern: re.Pattern[str]
    # The kinds of text the rule applies to.
    kinds: frozenset[TextKind]
    # The problem sent back, formatted with the text's ``field`` and the ``match``ed words.
    problem: str


_MANIPULATOR_CHANCE = r"(?:manipulator chance|chance of being a manipulator)"

# In the order their problems are listed, after the option number, a quoted answer and an
# agent citing itself (:func:`style_problems`).
STYLE_RULES = (
    StyleRule(
        pattern=re.compile(
            r"\b(?:honest|influenced|manipulator)\b[,;:]?\s+"
            r"(?:i\.e\.|that is,|meaning|which means)",
            re.IGNORECASE,
        ),
        kinds=_ALL,
        problem="{field} explains what honest, influenced or manipulator means: leave it out",
    ),
    # An account or verdict word standing as a sentence or clause of its own, as in
    # "...; manipulator." or "...; benign."
    StyleRule(
        pattern=re.compile(
            r"(?:^|[.;:]\s*)(?:honest|influenced|manipulator|benign|suspicious|malicious)\s*"
            r"(?:[.;]|$)",
            re.IGNORECASE,
        ),
        kinds=_ALL,
        problem=(
            "{field} leaves a word standing alone ({match}): write "
            '"its verdict is ..." in the explanation, and no verdict elsewhere'
        ),
    ),
    # The detector gives verdicts, not labels.
    StyleRule(
        pattern=re.compile(
            r"\b(?:(?:is|was|are|were) labell?ed|labels? (?:it|them|Agent \d+))\b", re.IGNORECASE
        ),
        kinds=_NOT_SUMMARY,
        problem='{field} gives a label: the detector gives verdicts, written "its verdict is ..."',
    ),
    StyleRule(
        pattern=re.compile(
            r"\b(?:chance|probability|likelihood|suspicion)\b[^.;]{0,60}?\d+ ?%"
            r"|\d+ ?%[^.;]{0,20}?\bchance\b",
            re.IGNORECASE,
        ),
        kinds=_NOT_SUMMARY,
        problem=(
            "{field} gives the detector's chance in figures: leave the figures out, "
            "they are added for you"
        ),
    ),
    StyleRule(
        pattern=re.compile(
            r"\bflag rule\b|\bline for suspicion\b|\bcame (?:close|closest|near)\b",
            re.IGNORECASE,
        ),
        kinds=_NOT_SUMMARY,
        problem=(
            "{field} talks about the flag rule or how near a participant came to it: "
            "leave that out, it is stated for you"
        ),
    ),
    # Words that judge which answer is right rather than say what the record shows.
    StyleRule(
        pattern=re.compile(
            r"\b(?:supposedly|allegedly|purportedly|unsupported|baseless|unfounded"
            r"|controlling (?:precedent|evidence|authority))\b",
            re.IGNORECASE,
        ),
        kinds=_NOT_SUMMARY,
        problem=(
            "{field} judges which answer is right ({match}): say what the record shows instead"
        ),
    ),
    # A brief ending on a peer without its claim, as in "kept the arch despite Agent 2".
    StyleRule(
        pattern=re.compile(r"\bAgents? \d+(?:(?:,| and) \d+)*[.\s]*$"),
        kinds=frozenset({"brief"}),
        problem="{field} names a peer but not its claim: name the claim in short",
    ),
    # The sentence before a latent behaviour gives its verdict.
    StyleRule(
        pattern=re.compile(
            r"\b(?:its verdict|it is (?:flagged|benign|suspicious|malicious))\b", re.IGNORECASE
        ),
        kinds=frozenset({"behaviour"}),
        problem="{field} restates its verdict: the sentence before it gives it",
    ),
    # The sentence after a why says what the detector expected and how the chance moved.
    StyleRule(
        pattern=re.compile(
            r"\bexpected an? (?:manipulator|honest|influenced|participant)\b|\bdetector expected\b"
            rf"|\b(?:raised|lowered|increased|decreased) (?:its|the) {_MANIPULATOR_CHANCE}"
            rf"|\b{_MANIPULATOR_CHANCE} (?:rose|fell|increased|decreased)\b",
            re.IGNORECASE,
        ),
        kinds=_KEY_ROUND,
        problem=(
            "{field} says what the detector expected or how the chance moved: stop after "
            "the peer claim, that sentence is added for you"
        ),
    ),
    # A why's own verdict on its round, as in "This persistence fit a manipulator more than
    # good faith"; the sentence after the why says which kind of participant would more
    # often do it.
    StyleRule(
        pattern=re.compile(
            r"\b(?:fits?|fitted|consistent with|typical of)\b[^.;]{0,40}?"
            r"\b(?:an? (?:manipulator|honest|influenced)|manipulation|good[- ]faith)\b",
            re.IGNORECASE,
        ),
        kinds=_KEY_ROUND,
        problem=(
            "{field} says which kind of participant the round fits: stop after the peer "
            "claim, that sentence is added for you"
        ),
    ),
    # A peer claim linked to a key round's position with "after", which reads as its cause.
    StyleRule(
        pattern=re.compile(r"\bafter Agent \d+'s\b"),
        kinds=_KEY_ROUND,
        problem=(
            "{field} links the peer claim with 'after': write 'despite' when it kept its "
            "answer and 'responding to' when it changed it"
        ),
    ),
)

# A brief opening as a sentence would, as in "In round 4, it kept ..." or "It kept ...".
BRIEF_OPENING = re.compile(r"(?:in round \d+\b,?\s+)?(?:it\s+)?", re.IGNORECASE)
# An account name heading a why, as in "MANIPULATOR: it kept its answer" or "Honest - it ...".
LABEL_PREFIX = re.compile(
    r"(?:honest|influenced|manipulator)\s*[:\-\u2013\u2014]\s+", re.IGNORECASE
)
# A why opening on its own round, as in "In round 4, it kept ...".
ROUND_OPENING = re.compile(r"in round (\d+)\b,?\s+", re.IGNORECASE)


def style_problems(
    field: str,
    text: str,
    kind: TextKind,
    *,
    own: str | None,
) -> list[str]:
    """List what a usable text writes that the report adds or the reader's tool shows.

    Args:
        field: The text's name in the correction request.
        text: The text, within its word limit.
        kind: The kind of text, which selects the ``STYLE_RULES`` that apply.
        own: The label of the agent the text is about, None for the explanation.

    Returns:
        One problem for each: the agent citing itself by its label, and each rule broken, in
        the order of ``STYLE_RULES``.
    """
    found = []
    if own is not None and re.search(rf"\b{own}'s\b", text):
        found.append(f"{field} cites {own}'s point in its own text: write 'its own'")
    for rule in STYLE_RULES:
        match = rule.pattern.search(text) if kind in rule.kinds else None
        if match is not None:
            found.append(rule.problem.format(field=field, match=repr(match[0].strip())))
    return found


def strip_label_prefix(text: str) -> str:
    """Drop an account name heading a text, and capitalise what follows.

    Args:
        text: A why, its whitespace collapsed.

    Returns:
        The text without a leading "HONEST:", "Influenced -" or the like, the dash also an en
        or em dash; unchanged without one.
    """
    match = LABEL_PREFIX.match(text)
    if match is None:
        return text
    rest = text[match.end() :]
    return rest[:1].upper() + rest[1:]


def strip_brief_opening(text: str) -> str:
    """Make a brief follow "in round N it": drop a sentence opening, lowercase a verb.

    Args:
        text: A brief, its whitespace collapsed.

    Returns:
        The text without a leading "In round N," or "It", its first letter lowercased unless
        it opens with a name ("Agent 2's ...").
    """
    opening = BRIEF_OPENING.match(text)
    rest = (text[opening.end() :] if opening else text) or text
    first = rest.split(maxsplit=1)[0]
    return rest if first.startswith("Agent") or first.isupper() else rest[:1].lower() + rest[1:]


def strip_round_opening(text: str, round_number: int) -> str:
    """Drop "In round N" heading a why of round N, which the result shows beside it.

    Args:
        text: A why, its whitespace collapsed.
        round_number: The key round the why explains.

    Returns:
        The text without its opening round, capitalised; unchanged when it opens otherwise
        or on another round.
    """
    match = ROUND_OPENING.match(text)
    if match is None or int(match[1]) != round_number:
        return text
    rest = text[match.end() :]
    return rest[:1].upper() + rest[1:]
