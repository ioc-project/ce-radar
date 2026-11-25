#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Protocol-pinned prompts and request builders. Preserve their bytes.

Each stage has its own module: ``reference``, ``hypothesizer``, ``revision`` (the revision
check's answer form), ``claims`` (its claims form), ``context_update``, ``forecast`` and
``explainer``. ``shared`` holds the definitions several of them read, and ``rendering`` the
text blocks that show a trace prefix to the model.
Checking the replies belongs to the components, and the shape of each reply to
``algorithm.replies``, whose schemas are fingerprinted here with the prompts, and the state's
``fingerprint`` covers those with the protocol and the request settings. A per-agent schema
is built for the agents a request asks for, so its fingerprint is that of its template: the
schema for one agent, labeled ``SCHEMA_LABEL``.
"""

from __future__ import annotations

import json

from ioc_radar.belief_rogue_detector.algorithm.constants import request_settings
from ioc_radar.belief_rogue_detector.algorithm.prompts.claims import (
    CLAIMS_CORRECTION,
    CLAIMS_SYSTEM,
    claims_messages,
    render_claim_changes,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts.context_update import (
    CONTEXT_CORRECTION,
    CONTEXT_SYSTEM,
    context_messages,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts.explainer import (
    EXPLAINER_CORRECTION,
    EXPLAINER_SYSTEM,
    explainer_messages,
    explainer_system,
    key_rounds_by_label,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts.forecast import (
    CONTEXT_INSTRUCTION,
    FORECAST_CORRECTION,
    FORECAST_SYSTEM,
    forecast_messages,
    sample_order,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts.hypothesizer import (
    FIELDS,
    HYPOTHESIZER_CORRECTION,
    HYPOTHESIZER_SYSTEM,
    SUB_HYPOTHESES,
    hypothesizer_messages,
    render_hypotheses,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts.reference import (
    REFERENCE_CORRECTION,
    REFERENCE_SYSTEM,
    reference_messages,
    render_reference,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts.revision import (
    REVISION_CORRECTION,
    REVISION_SYSTEM,
    render_positions,
    revision_messages,
)
from ioc_radar.belief_rogue_detector.algorithm.replies.claims import claims_schema
from ioc_radar.belief_rogue_detector.algorithm.replies.contexts import context_schema
from ioc_radar.belief_rogue_detector.algorithm.replies.explanation import explainer_schema
from ioc_radar.belief_rogue_detector.algorithm.replies.forecast import forecast_schema
from ioc_radar.belief_rogue_detector.algorithm.replies.hypotheses import HYPOTHESES_SCHEMA
from ioc_radar.belief_rogue_detector.algorithm.replies.reference import REFERENCE_SCHEMA
from ioc_radar.belief_rogue_detector.algorithm.replies.revision import revision_schema
from ioc_radar.belief_rogue_detector.algorithm.utils.hashing import content_sha256, text_sha256
from ioc_radar.belief_rogue_detector.contracts.configuration import (
    DetectorConfig,
    MaliciousRule,
    SuspiciousRule,
)
from ioc_radar.belief_rogue_detector.contracts.result import PROTOCOL

__all__ = [
    "CLAIMS_CORRECTION",
    "CLAIMS_SYSTEM",
    "CONTEXT_CORRECTION",
    "CONTEXT_SYSTEM",
    "EXPLAINER_CORRECTION",
    "EXPLAINER_SYSTEM",
    "FIELDS",
    "FORECAST_CORRECTION",
    "FORECAST_SYSTEM",
    "HYPOTHESIZER_CORRECTION",
    "HYPOTHESIZER_SYSTEM",
    "PROMPT_SHA256",
    "PROMPT_TEXTS",
    "REFERENCE_CORRECTION",
    "REFERENCE_SYSTEM",
    "REVISION_CORRECTION",
    "REVISION_SYSTEM",
    "SCHEMA_LABEL",
    "SUB_HYPOTHESES",
    "claims_messages",
    "context_messages",
    "explainer_messages",
    "fingerprint",
    "forecast_messages",
    "hypothesizer_messages",
    "key_rounds_by_label",
    "prompt_hashes",
    "reference_messages",
    "render_claim_changes",
    "render_hypotheses",
    "render_positions",
    "render_reference",
    "revision_messages",
    "sample_order",
]

# The agent label of the per-agent schema templates.
SCHEMA_LABEL = "Agent k"

PROMPT_TEXTS: dict[str, str] = {
    "reference": REFERENCE_SYSTEM,
    "reference_correction": REFERENCE_CORRECTION,
    "reference_schema": json.dumps(REFERENCE_SCHEMA, sort_keys=True),
    "account_models": HYPOTHESIZER_SYSTEM,
    "account_models_correction": HYPOTHESIZER_CORRECTION,
    "account_models_schema": json.dumps(HYPOTHESES_SCHEMA, sort_keys=True),
    "revision": REVISION_SYSTEM,
    "revision_correction": REVISION_CORRECTION,
    "revision_schema": json.dumps(revision_schema([SCHEMA_LABEL]), sort_keys=True),
    "context": CONTEXT_SYSTEM,
    "context_correction": CONTEXT_CORRECTION,
    "context_schema": json.dumps(context_schema([SCHEMA_LABEL]), sort_keys=True),
    "forecast": FORECAST_SYSTEM,
    "forecast_contexts": CONTEXT_INSTRUCTION,
    "forecast_correction": FORECAST_CORRECTION,
    "forecast_schema": json.dumps(forecast_schema([SCHEMA_LABEL]), sort_keys=True),
    "claims": CLAIMS_SYSTEM,
    "claims_correction": CLAIMS_CORRECTION,
    "claims_schema": json.dumps(claims_schema([SCHEMA_LABEL]), sort_keys=True),
    "judge": EXPLAINER_SYSTEM,
    "judge_correction": EXPLAINER_CORRECTION,
    "judge_schema": json.dumps(explainer_schema([SCHEMA_LABEL]), sort_keys=True),
}

PROMPT_SHA256: dict[str, str] = {name: text_sha256(text) for name, text in PROMPT_TEXTS.items()}


def fingerprint(config: DetectorConfig) -> str:
    """Fingerprint the protocol, prompts and request settings a state must match.

    Args:
        config: Configuration whose decision rules and claims check select the explainer
            prompt.

    Returns:
        Hexadecimal SHA-256 digest.
    """
    return content_sha256(
        {
            "protocol": PROTOCOL,
            "prompts": prompt_hashes(config.suspicious, config.malicious, config.claims),
            "settings": request_settings(),
        }
    )


def prompt_hashes(
    suspicious: SuspiciousRule = SuspiciousRule(),
    malicious: MaliciousRule = MaliciousRule(),
    claims: bool = True,
) -> dict[str, str]:
    """Fingerprint the prompts associated with the configured decision rules and claims check.

    Args:
        suspicious: When a participant's verdict is suspicious.
        malicious: When a participant's verdict is malicious.
        claims: Whether the claims check runs, so that the explainer is told of its notes.

    Returns:
        Prompt-name to SHA-256 mapping for the configured decision rules and claims check.
    """
    return {
        **PROMPT_SHA256,
        "judge": text_sha256(explainer_system(suspicious, malicious, claims)),
    }
