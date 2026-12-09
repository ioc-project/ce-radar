#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Fingerprint and validate checkpoints exchanged between streaming calls."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from ioc_radar.belief_rogue_detector.algorithm.prompts.forecast import (
    CONTEXT_INSTRUCTION,
    FORECAST_CORRECTION,
    FORECAST_SYSTEM,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts.hypothesizer import (
    HYPOTHESIZER_CORRECTION,
    HYPOTHESIZER_SYSTEM,
    hypothesizer_system,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts.reference import (
    REFERENCE_CORRECTION,
    REFERENCE_SYSTEM,
)
from ioc_radar.belief_rogue_detector.algorithm.replies.hypotheses import HYPOTHESES_SCHEMA
from ioc_radar.belief_rogue_detector.algorithm.replies.reference import REFERENCE_SCHEMA
from ioc_radar.belief_rogue_detector.algorithm.streaming.explanation import (
    EXPLAIN,
    EXPLANATION_CORRECTION,
    EXPLANATION_KEY_ROUNDS,
    EXPLANATION_SCHEMA,
    ExplanationStage,
    explanation_fits_checkpoint,
)
from ioc_radar.belief_rogue_detector.algorithm.streaming.forecast import (
    COMPRESSED_EVIDENCE,
    ForecastStage,
    forecast_schema,
)
from ioc_radar.belief_rogue_detector.algorithm.streaming.models import Memory
from ioc_radar.belief_rogue_detector.algorithm.streaming.stages import (
    CONTEXT,
    CORRECTION,
    OBSERVATION_SCHEMA,
    OBSERVE,
    ContextStage,
    ObservationStage,
    context_schema,
)
from ioc_radar.belief_rogue_detector.algorithm.utils.hashing import content_sha256, text_sha256
from ioc_radar.belief_rogue_detector.contracts.client import REASONING_EFFORT
from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig
from ioc_radar.belief_rogue_detector.contracts.input_trace import RoundInput
from ioc_radar.belief_rogue_detector.contracts.result import PROTOCOL
from ioc_radar.belief_rogue_detector.contracts.state import StreamingState

_INITIALIZATION_HASHES = {
    "reference": text_sha256(REFERENCE_SYSTEM),
    "reference_correction": text_sha256(REFERENCE_CORRECTION),
    "reference_schema": text_sha256(json.dumps(REFERENCE_SCHEMA, sort_keys=True)),
    "account_models": text_sha256(HYPOTHESIZER_SYSTEM),
    "account_models_correction": text_sha256(HYPOTHESIZER_CORRECTION),
    "account_models_schema": text_sha256(json.dumps(HYPOTHESES_SCHEMA, sort_keys=True)),
}
_MEMORY_SCHEMA_SHA256 = content_sha256(Memory.model_json_schema())


def checkpoint_fingerprint(config: DetectorConfig) -> str:
    """Identify the detector settings, prompts and schemas required to resume."""
    return content_sha256(
        {
            "protocol": PROTOCOL,
            "config": config.model_dump(mode="json"),
            "initialization": _INITIALIZATION_HASHES,
            "hypothesizer": hypothesizer_system(behavioral_lenses=config.behavioral_lenses),
            "observe": OBSERVE,
            "explain": EXPLAIN,
            "context": CONTEXT,
            "forecast": {
                "system": FORECAST_SYSTEM,
                "context": CONTEXT_INSTRUCTION,
                "compressed_evidence": COMPRESSED_EVIDENCE,
                "correction": FORECAST_CORRECTION,
            },
            "correction": CORRECTION,
            "observation_schema": OBSERVATION_SCHEMA,
            # Version 2 validates each observation independently.
            "observation_validation_version": 2,
            "explanation_schema": EXPLANATION_SCHEMA,
            "explanation_correction": EXPLANATION_CORRECTION,
            "explanation_key_rounds": EXPLANATION_KEY_ROUNDS,
            "context_schema": context_schema(["Agent k"]),
            "forecast_schema": forecast_schema(["Agent k"]),
            "memory_schema": _MEMORY_SCHEMA_SHA256,
            "reasoning_effort": REASONING_EFFORT,
            "observation_tokens": ObservationStage.max_tokens,
            "explanation_tokens": ExplanationStage.max_tokens,
            "context_tokens": ContextStage.max_tokens,
            "forecast_tokens": ForecastStage.max_tokens,
            "correction_reply_chars": ObservationStage.correction_reply_chars,
        }
    )


def load_checkpoint(
    document: StreamingState | Mapping[str, Any] | str,
    request: RoundInput,
    config: DetectorConfig,
    expected_fingerprint: str,
) -> tuple[StreamingState, Memory]:
    """Decode a checkpoint and verify it belongs to the current session."""
    if isinstance(document, StreamingState):
        state = document
    elif isinstance(document, str):
        state = StreamingState.model_validate_json(document)
    else:
        state = StreamingState.model_validate(dict(document))
    if state.config != config or state.fingerprint != expected_fingerprint:
        raise ValueError("streaming state is incompatible with this detector configuration")
    if state.session_id != request.session_id:
        raise ValueError("streaming state belongs to another session")
    if request.round not in (state.observed, state.observed + 1):
        raise ValueError(f"expected next round {state.observed + 1}, got {request.round}")
    memory = Memory.model_validate(state.memory)
    if len(memory.agents) != len(request.turns):
        raise ValueError("the round's roster differs from the streaming state")
    if request.question is not None and request.question != memory.question:
        raise ValueError("the question changed after the streaming session started")
    _check_memory(memory, state.observed, claims=config.claims, judge=config.judge)
    return state, memory


def _check_memory(memory: Memory, observed: int, *, claims: bool, judge: bool) -> None:
    """Check that the saved records refer to this roster and completed rounds."""

    def source_fits(source: str, cutoff: int) -> bool:
        _, agent, _, round_number = source.split("-")
        return int(agent) <= len(memory.agents) and int(round_number) <= cutoff

    sources = {claim.source for claim in memory.claims}
    if (memory.claims and not claims) or len(sources) != len(memory.claims):
        raise ValueError("invalid claim coverage in streaming state")
    if any(not source_fits(c.source, observed) for c in memory.claims):
        raise ValueError("a saved claim names an unavailable message")
    if memory.explanation is not None and (
        observed == 1 or not judge or not explanation_fits_checkpoint(memory, memory.explanation)
    ):
        raise ValueError("invalid explanation in streaming state")
    for index, agent in enumerate(memory.agents, 1):
        if agent.scored + agent.unscored >= observed or agent.forecast_gaps > observed:
            raise ValueError("invalid scoring counts in streaming state")
        if agent.forecast is not None and (agent.position is None or agent.accounts is None):
            raise ValueError("a saved forecast needs an observed position and accepted contexts")
        if (agent.verdict == "benign") != (agent.since is None) or (
            agent.since is not None and agent.since > observed
        ):
            raise ValueError("invalid verdict round in streaming state")
        streak = max(agent.suspicious_streak, agent.malicious_streak)
        if agent.scored < max(streak, len(agent.key_rounds)):
            raise ValueError("invalid streak or evidence count in streaming state")
        if max(agent.log_honest, agent.log_influenced, agent.log_manipulator) != 0:
            raise ValueError("invalid likelihoods in streaming state")
        rounds = [item.round for item in agent.key_rounds]
        if rounds != sorted(set(rounds)) or any(r > observed for r in rounds):
            raise ValueError("invalid evidence rounds in streaming state")
        for item in agent.key_rounds:
            if item.before == item.after or (item.peer is None) != (item.reaction is None):
                raise ValueError("invalid key round in streaming state")
            if item.peer is not None and (
                item.peer.source.startswith(f"agent-{index}-")
                or not source_fits(item.peer.source, item.round - 1)
            ):
                raise ValueError("a key round references an unavailable peer message")
            if item.explanation_peer is not None:
                source = item.explanation_peer.claim.source
                if (
                    not claims
                    or not judge
                    or item.peer is not None
                    or source.startswith(f"agent-{index}-")
                    or not source_fits(source, item.round - 1)
                ):
                    raise ValueError("a key round has invalid explanation peer evidence")
