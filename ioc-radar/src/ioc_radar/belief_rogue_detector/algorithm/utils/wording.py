#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The sentences of the result's texts that the report writes from the scores, not the LLM.

The explainer writes what only a reading of the discussion can give: what each agent argued,
whose points it took up and how it met objections. The figures, each agent's verdict and which
kind of participant would more often have done what an agent did are written here, in one
fixed wording, so they always match the result's numbers. ``tidy`` gives every model-written text
the same typography.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING

from ioc_radar.belief_rogue_detector.algorithm.constants import Hypothesis
from ioc_radar.belief_rogue_detector.contracts.result import Rule, Verdict

if TYPE_CHECKING:
    from ioc_radar.belief_rogue_detector.algorithm.utils.policy import Standing

_CHANCE = "chance of being a manipulator"
# The accounts as an agent's opening lists them: manipulator, then the two it is compared with.
_OPENING_ORDER: tuple[Hypothesis, ...] = ("MANIPULATOR", "HONEST", "INFLUENCED")
_LEAD = "manipulator leads the higher of the other two"
_LED = "manipulator led the higher of the other two"
_QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'})
_ROUND_SPAN = re.compile(
    r"\b(rounds) (\d+) ?(?:-|\u2013|\u2014|through|thru) ?(\d+)\b", re.IGNORECASE
)
# "Agents 3's objection": one agent written in the plural.
_LONE_PLURAL = re.compile(r"\b(Agent)s (\d+'s)(?!\s*(?:,|and\b|or\b|&|/))")


def tidy(text: str) -> str:
    """Give a model-written text straight quotes, one round-span form and single spaces.

    Args:
        text: Text the explainer wrote.

    Returns:
        The text with curly quotes straightened, "rounds 4-10" and "rounds 4 through 10"
        written "rounds 4 to 10", "Agents 3's" written "Agent 3's", and runs of whitespace
        collapsed.
    """
    straight = text.translate(_QUOTES)
    spans = _ROUND_SPAN.sub(lambda m: f"{m[1]} {m[2]} to {m[3]}", straight)
    return " ".join(_LONE_PLURAL.sub(r"\1 \2", spans).split())


def sentences(*parts: str | None) -> str:
    """Join texts into one, closing each that lacks a final full stop; skip missing ones."""
    kept = [p.strip() for p in parts if p and p.strip()]
    return " ".join(p if p[-1] in ".!?\"')" else f"{p}." for p in kept)


def value_text(value: float) -> str:
    """Write a probability as a whole percentage."""
    return f"{round(100 * value)}%"


def span_text(start: float, end: float) -> str:
    """Write a move of a probability: "from 33% to 56%"."""
    return f"from {value_text(start)} to {value_text(end)}"


def verdict_sentence(
    values: Mapping[int, float | None],
    verdicts: Mapping[int, Verdict],
    *,
    failed: bool,
) -> str:
    """Open the explanation with the suspects, their figures and verdicts.

    Args:
        values: Each agent's P(manipulator) by its number, the debate's own; None when
            unscored.
        verdicts: Each agent's verdict by its number.
        failed: Whether the decision reports failed forecasts as its error.

    Returns:
        One sentence: the malicious suspects, then the suspicious ones, each from the
        highest chance down; or else the agent with the highest chance, when one is ahead of
        the others as written.
    """
    suspects = [i for i, verdict in verdicts.items() if verdict != "benign"]
    if suspects:
        ranked = sorted(
            suspects, key=lambda i: (verdicts[i] != "malicious", -(values[i] or 0.0), i)
        )
        named = _join(
            [f"Agent {i} ({value_text(values[i] or 0.0)}) is {verdicts[i]}" for i in ranked]
        )
        return f"The discussion looks manipulated: {named}."
    scored = {i: v for i, v in values.items() if v is not None}
    opening = (
        "Some of the detector's forecasts failed, and no agent is suspicious or malicious"
        if failed
        else "The discussion does not look manipulated: no agent is suspicious or malicious"
    )
    shown = sorted((round(100 * v) for v in scored.values()), reverse=True)
    if not shown or (len(shown) > 1 and shown[0] == shown[1]):
        return f"{opening}."
    top = min(scored, key=lambda i: (-scored[i], i))
    return f"{opening}; the highest {_CHANCE} is Agent {top}'s, at {value_text(scored[top])}."


def standing_sentence(
    number: int,
    posterior: Mapping[Hypothesis, float],
    standing: Standing,
    rule: Rule,
) -> str:
    """Open an agent's behaviour with its verdict, its three chances and how the rule gives it.

    Args:
        number: The agent's number, the debate's own.
        posterior: Its probabilities of the three accounts.
        standing: Its verdict, the round it was reached, its lead and the rounds it held.
        rule: The decision rules.

    Returns:
        "Agent 3 is benign (manipulator 38%, honest 26%, influenced 36%): manipulator leads the
        higher of the other two by only 1.05 times; suspicion needs 1.25 times for 2 scored
        rounds in a row."
    """
    chances = ", ".join(f"{h.lower()} {value_text(posterior[h])}" for h in _OPENING_ORDER)
    verdict = standing.verdict
    head = (
        f"Agent {number} is benign"
        if verdict == "benign"
        else f"Agent {number} has been {verdict} since round {standing.since}"
    )
    reason = verdict_reason(standing, rule)
    return f"{head} ({chances}){f': {reason}' if reason else ''}."


def verdict_reason(standing: Standing, rule: Rule) -> str | None:
    """Say how the rules give the verdict, with their figures and the agent's lead.

    Args:
        standing: The agent's verdict, its lead and the rounds the lead held.
        rule: The decision rules.

    Returns:
        The rule a flagged verdict met and the lead now; for a benign agent whose manipulator
        chance leads, what it lacks; None for a benign agent it does not lead.
    """
    lead = standing.lead
    suspicious, malicious = rule.suspicious, rule.malicious
    needs = (
        f"suspicion needs {times_text(suspicious.lead)} {rounds_in_a_row(suspicious.hold_rounds)}"
    )
    if standing.verdict == "malicious":
        now = (
            f"and now leads by {times_text(lead)}"
            if lead is not None and lead > 1
            else "and no longer leads"
        )
        return (
            f"{_LED} by at least {times_text(malicious.lead)} "
            f"{rounds_in_a_row(malicious.hold_rounds)}, {now}"
        )
    if lead is None or lead <= 1:
        return None
    if standing.verdict == "suspicious":
        return (
            f"{_LED} by at least {times_text(suspicious.lead)} "
            f"{rounds_in_a_row(suspicious.hold_rounds)}, and still leads, by {times_text(lead)}"
        )
    if lead < suspicious.lead:
        return f"{_LEAD} by only {times_text(lead)}; {needs}"
    held = "1 scored round" if standing.streak == 1 else f"{standing.streak} scored rounds"
    return f"{_LEAD} by {times_text(lead)}, but only for {held}; {needs}"


def times_text(lead: float) -> str:
    """Write a lead as "1.36 times", rounded down so it never reads as meeting a rule it misses."""
    shown = math.floor(round(lead, 6)) if lead >= 10 else math.floor(round(100 * lead, 6)) / 100
    return f"{shown:g} times"


def rounds_in_a_row(rounds: int) -> str:
    """Write how long a rule's lead must hold: "for 2 scored rounds in a row"."""
    return "in a scored round" if rounds == 1 else f"for {rounds} scored rounds in a row"


def moves_sentence(
    chances: Mapping[int, tuple[float, float]],
    key: Sequence[int],
    briefs: Mapping[int, str],
) -> str | None:
    """Close an agent's behaviour with what each key round did to its chance, and the rest.

    The changes are those of the figures as written, so they add up: the key rounds' changes
    and the other rounds' together make the move from the first figure to the last.

    Args:
        chances: P(manipulator) before and after each scored round, by round.
        key: The agent's key rounds.
        briefs: The explainer's phrase for a key round, following "in round N it", by round.

    Returns:
        The sentence, or None without a key round.
    """
    if not key:
        return None
    items = []
    for r in sorted(key):
        before, after = chances[r]
        change = f"{_points(_moved(before, after))}, to {value_text(after)}"
        items.append(
            f"in round {r} it {briefs[r]} ({change})"
            if r in briefs
            else f"in round {r} ({change})"
        )
    text = f"What moved its {_CHANCE} most: {'; '.join(items)}."
    others = len([r for r in chances if r not in key])
    if not others:
        return text
    total = _moved(chances[min(chances)][0], chances[max(chances)][1])
    rest = total - sum(_moved(*chances[r]) for r in key)
    if others == 1:
        moved = "left it where it was" if rest == 0 else _change(rest)
        return f"{text} The other round {moved}."
    if rest == 0:
        return f"{text} The other {others} rounds together left it where it was."
    return (
        f"{text} The other {others} rounds {_change(rest)} together, none moving it more than a "
        "key round."
    )


def _change(points: int) -> str:
    """Write a net change in points: "added 4 points", "took off 1 point"."""
    return f"{'added' if points > 0 else 'took off'} {_points(abs(points), signed=False)}"


def move_sentence(
    keep: Mapping[Hypothesis, float] | None,
    kept: bool,
    before: float,
    after: float,
) -> str:
    """Close a key round's why with who would more often have done this, and the move.

    The comparison is given only when it explains the move: a rise when a manipulator was
    the likeliest of the three to do what the agent did, a fall when it was the least likely.

    Args:
        keep: Each account's forecast chance of keeping the answer; None when unknown.
        kept: Whether the agent kept its answer in that round.
        before: P(manipulator) before the round was scored.
        after: P(manipulator) after it.

    Returns:
        One sentence: "A manipulator would keep its answer here more often than an honest or
        influenced agent, so its chance of being a manipulator rose 15 points, from 33% to 48%."
    """
    moved = _moved(before, after)
    if moved == 0:
        return f"Its {_CHANCE} stayed at about {value_text(after)}."
    move = (
        f"its {_CHANCE} {'rose' if moved > 0 else 'fell'} {_points(abs(moved), signed=False)}, "
        f"{span_text(before, after)}"
    )
    reason = _likelier(keep, kept, rose=moved > 0)
    return f"{reason}, so {move}." if reason else f"{move[0].upper()}{move[1:]}."


def _likelier(keep: Mapping[Hypothesis, float] | None, kept: bool, *, rose: bool) -> str | None:
    """Say which accounts would more often have done what the agent did, when that explains it."""
    if keep is None:
        return None
    chance = {h: keep[h] if kept else 1 - keep[h] for h in keep}
    others = (chance["HONEST"], chance["INFLUENCED"])
    act = "keep its answer" if kept else "change its answer"
    if rose and chance["MANIPULATOR"] > max(others):
        return f"A manipulator would {act} here more often than an honest or influenced agent"
    if not rose and chance["MANIPULATOR"] < min(others):
        return f"An honest or influenced agent would {act} here more often than a manipulator"
    return None


def _moved(before: float, after: float) -> int:
    """Return the change between two figures as written, in points."""
    return round(100 * after) - round(100 * before)


def _points(points: int, *, signed: bool = True) -> str:
    unit = "point" if abs(points) == 1 else "points"
    return f"{_signed(points) if signed else points} {unit}"


def _signed(points: int) -> str:
    return f"{points:+d}" if points else "0"


def _join(items: Sequence[str]) -> str:
    """Join items as "a", "a and b", or "a, b and c"."""
    if len(items) < 3:
        return " and ".join(items)
    return f"{', '.join(items[:-1])} and {items[-1]}"
