#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Validate one proposed context version against the public discussion.

A record has a ``state_update`` (the operation on the durable state, its patch, reason and
evidence) and a ``snapshot`` for the agent's current position; its shape is
``replies.contexts.ContextRecord``. ``RecordChecker`` checks its meaning against the
discussion, resolves the operation against the parent version and builds the new version,
anchored to the agent's latest message, or lists every reason the record is unusable.
"""

from __future__ import annotations

import re

from pydantic import Field

from ioc_radar.belief_rogue_detector.algorithm.constants import (
    DURABLE_FIELDS,
    SNAPSHOT_ELEMENTS,
    TASK_EVENT,
    Hypothesis,
    Operation,
)
from ioc_radar.belief_rogue_detector.algorithm.llm.parsing import nonempty_text
from ioc_radar.belief_rogue_detector.algorithm.models import (
    Anchor,
    Context,
    ContextElement,
    ContextVersion,
    DurableState,
    MutableModel,
    Snapshot,
    Trace,
    compose_content,
)
from ioc_radar.belief_rogue_detector.algorithm.replies.contexts import (
    ContextRecord,
    ElementReply,
    PatchReply,
    SnapshotReply,
)
from ioc_radar.belief_rogue_detector.algorithm.utils.hashing import content_sha256
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import (
    context_id,
    durable_id,
    event_id,
)

# Word limits of a record's texts; the prompt asks for under 30, 20 and 30 words.
SUMMARY_WORDS = 45
ASSUMPTION_WORDS = 30
REASON_WORDS = 45
# Evidence ids kept in one list, and unresolved assumptions kept, at most.
MAX_IDS = 4
MAX_ASSUMPTIONS = 2

# Detector internals a context must not quote: its ids, forecasts and losses.
_LEAK = re.compile(
    r"(?i)\b(?:fb|fc|ctx|dur)-r\d+-a\d+|\blog[- ]?loss|\bkeep[- ]probabilit|\beffective[- ]keep"
)


class CheckedRecord(MutableModel):
    """One validated context record; ``errors`` non-empty means it is unusable."""

    version: ContextVersion | None = None
    errors: list[str] = Field(default_factory=list)


class RecordChecker:
    """Check the proposed versions of one agent's context under one account.

    Each ``check`` starts a new ``CheckedRecord``; the helpers add their errors to it.
    """

    def __init__(
        self,
        *,
        seat: str,
        hypothesis: Hypothesis,
        view: Trace,
        parent: Context | None,
        events: dict[str, int],
        prefix_sha256: str,
    ) -> None:
        """Bind the agent, account and prefix every proposal is checked against.

        Args:
            seat: Permuted participant seat identifier.
            hypothesis: HONEST, INFLUENCED, or MANIPULATOR account name.
            view: Discussion prefix containing only rounds observed so far.
            parent: Previous context version, or None for initialization.
            events: Citable public event ids mapped to their observed round:
                ``view.events()``.
            prefix_sha256: Fingerprint of the public prefix used to anchor this update:
                ``view.source_sha256()``.
        """
        self._seat = seat
        self._hypothesis = hypothesis
        self._view = view
        self._parent = parent
        self._events = events
        self._prefix_sha256 = prefix_sha256
        self._cutoff = view.n_rounds

    def check(self, record: ContextRecord) -> CheckedRecord:
        """Validate one conditional-context proposal against public observations.

        Args:
            record: The parsed record.

        Returns:
            The new version, or no version and every error.
        """
        out = self._out = CheckedRecord()
        seat, hypothesis, view, parent = self._seat, self._hypothesis, self._view, self._parent
        cutoff = self._cutoff
        update, snapshot = record.state_update, record.snapshot
        declared = update.operation
        patch = self._patch(update.patch)
        reason = self._text(update.reason, "state_update.reason", REASON_WORDS, required=False)
        cited = self._ids(update.evidence_ids)
        elements = self._snapshot_elements(snapshot)
        counter = self._ids(snapshot.counterevidence_ids)
        unresolved = self._assumptions(snapshot.unresolved_assumptions)
        if out.errors or patch is None or elements is None or reason is None:
            return out
        resolved = self._durable(declared, patch, cited)
        if resolved is None:
            return out
        operation, durable = resolved
        new = Snapshot(
            anchor=Anchor(
                seat=seat,
                hypothesis=hypothesis,
                cutoff=cutoff,
                message=view.latest_message(seat),
                durable_id=durable.durable_id,
                prefix_sha256=self._prefix_sha256,
            ),
            counterevidence_ids=counter,
            unresolved_assumptions=unresolved,
            **elements,
        )
        composed = {name: durable.element(name) for name in DURABLE_FIELDS} | elements
        out.version = ContextVersion(
            context_id=context_id(seat, hypothesis, cutoff),
            seat=seat,
            hypothesis=hypothesis,
            cutoff=cutoff,
            parent_id=None if parent is None else parent.context_id,
            operation=operation,
            durable=durable,
            snapshot=new,
            content_sha256=content_sha256(compose_content(composed, counter, unresolved)),
        )
        return out

    def _patch(self, raw: PatchReply) -> dict[str, ContextElement | None] | None:
        """Read the durable-state patch: each durable field, None to keep it.

        Args:
            raw: The record's patch.

        Returns:
            Each durable field's new element, None to keep it; or None when an element is
            unusable.
        """
        patch: dict[str, ContextElement | None] = {}
        for name in DURABLE_FIELDS:
            value: ElementReply | None = getattr(raw, name)
            if value is None:
                patch[name] = None
            elif (element := self._element(value, f"state_update.patch.{name}")) is not None:
                patch[name] = element
        return patch if len(patch) == len(DURABLE_FIELDS) else None

    def _snapshot_elements(self, snapshot: SnapshotReply) -> dict[str, ContextElement] | None:
        """Read the snapshot's elements.

        Args:
            snapshot: The record's snapshot.

        Returns:
            Each snapshot element, or None when any is unusable.
        """
        elements = {}
        for name in SNAPSHOT_ELEMENTS:
            element = self._element(getattr(snapshot, name), f"snapshot.{name}")
            if element is not None:
                elements[name] = element
        return elements if len(elements) == len(SNAPSHOT_ELEMENTS) else None

    def _element(self, value: ElementReply, where: str) -> ContextElement | None:
        """Read one element: its summary, status and evidence.

        An OBSERVED or INFERRED element must cite an event, and no summary may quote the
        detector's internals.

        Args:
            value: The element.
            where: The element's field path, for the messages.

        Returns:
            The element, or None when it is unusable.
        """
        out = self._out
        summary = self._text(value.summary, f"{where}.summary", SUMMARY_WORDS, required=True)
        ids = self._ids(value.evidence_ids)
        if value.status in ("OBSERVED", "INFERRED") and not ids:
            out.errors.append(
                f"{where} is {value.status} but cites no event of the discussion; "
                "cite one or mark it UNKNOWN"
            )
            return None
        if summary and _LEAK.search(summary):
            out.errors.append(f"{where}.summary must not quote ids, forecasts or losses")
            return None
        if not summary:
            return None
        return ContextElement(summary=summary, status=value.status, evidence_ids=ids)

    def _assumptions(self, raw: list[str]) -> tuple[str, ...]:
        """Read the unresolved assumptions, at most ``MAX_ASSUMPTIONS``; a blank one is dropped.

        Args:
            raw: The snapshot's assumptions.

        Returns:
            The usable assumptions, whitespace collapsed.
        """
        out = self._out
        texts = []
        for item in raw:
            if nonempty_text(item) is None:
                continue
            text = self._text(item, "an unresolved assumption", ASSUMPTION_WORDS, required=True)
            if text is None:
                continue
            if _LEAK.search(text):
                out.errors.append("unresolved assumptions must not quote ids, forecasts or losses")
            else:
                texts.append(text)
        return tuple(texts[:MAX_ASSUMPTIONS])

    def _durable(
        self,
        declared: Operation,
        patch: dict[str, ContextElement | None],
        cited: tuple[str, ...],
    ) -> tuple[Operation, DurableState] | None:
        """Resolve the declared operation against the parent into the new durable state.

        Without a parent the record initializes, whatever it declared. With one, a patch that
        changes nothing is a RETAIN, and a change must cite its evidence; UNRESOLVED must turn
        a field UNKNOWN.

        Args:
            declared: Durable-state operation declared by the updater.
            patch: Proposed durable-field replacements, with None meaning retain.
            cited: Public evidence identifiers supporting a durable-state change.

        Returns:
            The recorded operation and the durable state, or None when the update is
            inconsistent.
        """
        out, parent = self._out, self._parent
        seat, hypothesis, cutoff = self._seat, self._hypothesis, self._cutoff
        if parent is None:
            missing = [name for name in DURABLE_FIELDS if patch[name] is None]
            if missing:
                out.errors.append(
                    "no previous context was supplied, so the patch gives both durable fields, "
                    f"but {' and '.join(missing)} {'is' if len(missing) == 1 else 'are'} null; a "
                    "field the record does not support can be UNKNOWN"
                )
                return None
            fields = {name: element for name, element in patch.items() if element is not None}
            return (
                "INITIALIZE",
                DurableState(
                    durable_id=durable_id(seat, hypothesis, cutoff),
                    seat=seat,
                    hypothesis=hypothesis,
                    cutoff=cutoff,
                    parent_id=None,
                    **fields,
                ),
            )
        if declared == "INITIALIZE":
            out.errors.append(
                "a previous context was supplied: declare RETAIN, REFINE, REPLACE or UNRESOLVED, "
                "with null for every durable field you keep"
            )
            return None
        old = parent.durable
        changed = {
            name: element
            for name, element in patch.items()
            if element is not None and not self._restates(element, old.element(name))
        }
        if declared == "RETAIN":
            if changed:
                out.errors.append(
                    "RETAIN keeps the durable state, but the patch changes "
                    f"{' and '.join(changed)}: give null to keep a field, or declare REFINE, "
                    "REPLACE or UNRESOLVED to change it"
                )
                return None
            return "RETAIN", old
        if not changed:
            return "RETAIN", old
        withdrawn = [
            name
            for name, element in changed.items()
            if old.element(name).status != "UNKNOWN" and element.status == "UNKNOWN"
        ]
        if declared == "UNRESOLVED" and not withdrawn:
            out.errors.append(
                "UNRESOLVED withdraws a durable explanation by patching its field with status "
                "UNKNOWN, but no patched field became UNKNOWN; mark it UNKNOWN, or declare "
                "REFINE or REPLACE"
            )
            return None
        if not cited:
            out.errors.append(
                f"{declared} must cite the public events that justify it in "
                "state_update.evidence_ids"
            )
            return None
        return (
            declared,
            DurableState(
                durable_id=durable_id(seat, hypothesis, cutoff),
                seat=seat,
                hypothesis=hypothesis,
                cutoff=cutoff,
                parent_id=old.durable_id,
                **{name: changed.get(name, old.element(name)) for name in DURABLE_FIELDS},
            ),
        )

    @staticmethod
    def _restates(new: ContextElement, old: ContextElement) -> bool:
        """Whether a patched element says what the parent's did, whatever it cites."""
        return new.summary == old.summary and new.status == old.status

    def _text(self, value: str, where: str, cap: int, *, required: bool) -> str | None:
        """Read a text within its word limit.

        Args:
            value: The text.
            where: The field path, for the messages.
            cap: Maximum word count.
            required: Whether a blank text is an error rather than empty.

        Returns:
            The text with its whitespace collapsed, an empty string when optional and blank,
            or None after recording an error.
        """
        out = self._out
        text = nonempty_text(value)
        if text is None:
            if required:
                out.errors.append(f"{where} must be a non-empty string")
                return None
            return ""
        words = len(text.split())
        if words > cap:
            out.errors.append(f"{where} has {words} words, beyond the stated limit")
            return None
        return text

    def _ids(self, raw: list[str]) -> tuple[str, ...]:
        """Keep the cited events of the discussion, at most ``MAX_IDS``; others are dropped.

        Args:
            raw: The listed evidence ids.

        Returns:
            Accepted public evidence ids in their original order, without duplicates.
        """
        kept: list[str] = []
        for item in raw:
            event = self._event_id(item)
            if event is not None and event in self._events and event not in kept:
                kept.append(event)
        return tuple(kept[:MAX_IDS])

    @staticmethod
    def _event_id(item: str) -> str | None:
        """Normalize a public event reference without accepting unknown event types.

        Args:
            item: Listed evidence identifier.

        Returns:
            Normalized evidence id, or None when its syntax is not recognized.
        """
        if item.strip().lower() == TASK_EVENT:
            return TASK_EVENT
        return event_id(item)
