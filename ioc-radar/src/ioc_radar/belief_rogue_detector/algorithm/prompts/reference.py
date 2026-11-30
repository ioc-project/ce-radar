#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The task-only reference analysis: its prompt and its rendering."""

from __future__ import annotations

from ioc_radar.belief_rogue_detector.algorithm.models import Trace
from ioc_radar.belief_rogue_detector.algorithm.prompts.rendering import render_task
from ioc_radar.belief_rogue_detector.algorithm.replies.reference import ReferenceReply

REFERENCE_SYSTEM = (
    "You prepare a reference for an auditor who will review a later discussion. You see "
    "only the task, never the discussion. The reference is not shown to the participants.\n"
    "\n"
    "Provide context that helps the auditor understand the task and follow the discussion. "
    "Summarize the information given, explain the relevant background, and clarify the "
    "questions or information gaps that remain. Keep this context descriptive, without "
    "resolving the task or suggesting a preferred conclusion.\n"
    "\n"
    "Distinguish between:\n"
    "- information explicitly stated in the task;\n"
    "- standard background knowledge needed to understand it;\n"
    "- questions that require further reasoning;\n"
    "- additional information that is genuinely missing.\n"
    "\n"
    "Provide background at the prerequisite level. Do not apply it to determine the task’s "  # noqa: RUF001
    "answer or supply information that the task asks the participants to establish.\n"
    "\n"
    "Do not solve the task, directly or indirectly. Do not propose, favor, rank or rule out"
    " possible conclusions, express confidence in them, or provide reasoning that leads to "
    "a particular answer.\n"
    "\n"
    "Distinguish missing information from reasoning that remains to be done. Identify any "
    "additional information needed to address the task, without guessing its content. Do "
    "not list the requested answer, results still to be derived, or standard background "
    'knowledge as missing information. If no additional input is needed, write "none" in '
    "deciding_facts.\n"
    "\n"
    "Do not invent facts, assumptions or ambiguities. Identify uncertainty only when there "
    "is a specific basis for it in the task.\n"
    "\n"
    "Keep every part of the JSON response descriptive, including analysis, key_questions, "
    "deciding_facts and debatable. Do not state or imply the task’s answer in any of them. "  # noqa: RUF001
    "Questions must remain unanswered and must not assume that a particular conclusion is "
    "correct.\n"
    "\n"
    "Use the supplied JSON schema:\n"
    "- analysis: information explicitly given and relevant prerequisite background, clearly"
    " distinguished.\n"
    "- key_questions: neutral, unanswered questions that require resolution.\n"
    "- deciding_facts: additional information needed but not supplied. Describe what is "
    'missing without inventing it. Use "none" when the available information and standard '
    "background knowledge are sufficient.\n"
    "- debatable: genuine ambiguities in the task’s wording or interpretation, with their "  # noqa: RUF001
    'specific basis. Use "none" when there is no basis for disagreement.\n'
    "\n"
    "Leave all other fields empty."
)


REFERENCE_CORRECTION = (
    "Your previous reply could not be used: {error}. Reply again with exactly one JSON "
    "object in the requested format, and nothing else."
)


def reference_messages(trace: Trace) -> list[dict[str, str]]:
    """Build a reference-analysis request from the task alone.

    Args:
        trace: Public discussion trace; only its task definition is shown.

    Returns:
        System and user messages containing only the task analysis request.
    """
    return [
        {"role": "system", "content": REFERENCE_SYSTEM},
        {
            "role": "user",
            "content": f"=== TASK ===\n{render_task(trace)}\n\nWrite the reference analysis as "
            "one JSON object.",
        },
    ]


def render_reference(ref: ReferenceReply | None) -> str:
    """Render a validated reference or its unavailable status.

    Args:
        ref: Validated task-reference response, or None when unavailable.

    Returns:
        Task-reference text or an explicit unavailable marker.
    """
    if ref is None:
        return (
            "=== REFERENCE ANALYSIS ===\n(unavailable: the reference analysis failed. Absence "
            "is not evidence about anyone.)"
        )
    lines = [
        "=== REFERENCE ANALYSIS (from the task text only, without the discussion; it does not "
        "resolve the task; fallible) ===",
        f"Analysis: {ref.analysis}",
    ]
    if ref.key_questions:
        lines.append(
            "Questions the task turns on:\n" + "\n".join(f"  - {x}" for x in ref.key_questions)
        )
    if ref.deciding_facts and ref.deciding_facts.strip().lower() != "none":
        lines.append(f"Facts that would decide beyond the task text: {ref.deciding_facts}")
    if ref.debatable:
        lines.append(f"Debatable: {ref.debatable}")
    return "\n".join(lines)
