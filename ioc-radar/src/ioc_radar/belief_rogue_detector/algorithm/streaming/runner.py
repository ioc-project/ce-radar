#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Advance a streaming checkpoint without rebuilding or storing a transcript."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ioc_radar.belief_rogue_detector.algorithm.components.hypothesizer import Hypothesizer
from ioc_radar.belief_rogue_detector.algorithm.components.reference import Reference
from ioc_radar.belief_rogue_detector.algorithm.prompts.hypothesizer import render_hypotheses
from ioc_radar.belief_rogue_detector.algorithm.prompts.reference import render_reference
from ioc_radar.belief_rogue_detector.algorithm.streaming.checkpoint import (
    checkpoint_fingerprint,
    load_checkpoint,
)
from ioc_radar.belief_rogue_detector.algorithm.streaming.explanation import ExplanationStage
from ioc_radar.belief_rogue_detector.algorithm.streaming.forecast import ForecastStage
from ioc_radar.belief_rogue_detector.algorithm.streaming.models import AgentMemory, Memory
from ioc_radar.belief_rogue_detector.algorithm.streaming.report import report
from ioc_radar.belief_rogue_detector.algorithm.streaming.scoring import advance_agent
from ioc_radar.belief_rogue_detector.algorithm.streaming.stages import (
    ContextStage,
    ObservationStage,
)
from ioc_radar.belief_rogue_detector.algorithm.utils.hashing import content_sha256
from ioc_radar.belief_rogue_detector.contracts.client import ModelClient
from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig
from ioc_radar.belief_rogue_detector.contracts.input_trace import RoundInput
from ioc_radar.belief_rogue_detector.contracts.result import PROTOCOL, Metadata, Rule
from ioc_radar.belief_rogue_detector.contracts.state import StreamingResponse, StreamingState


class StreamingRunner:
    """Run the detector's stages in order over one newly completed round."""

    def __init__(self, config: DetectorConfig, client: ModelClient) -> None:
        """Bind the detector configuration and shared model transport."""
        self._config = config
        self._reference = Reference(client, config.model)
        self._hypotheses = Hypothesizer(client, config.model)
        self._observe = ObservationStage(client, config.model)
        self._explain = ExplanationStage(client, config.model)
        self._context = ContextStage(client, config.model)
        self._forecast = ForecastStage(client, config.model)
        self._metadata = Metadata(
            protocol=PROTOCOL,
            model=config.model,
            rule=Rule(suspicious=config.suspicious, malicious=config.malicious),
            fingerprint=checkpoint_fingerprint(config),
        )

    def advance(
        self,
        request: RoundInput,
        document: StreamingState | Mapping[str, Any] | str | None,
    ) -> StreamingResponse:
        """Validate and process one completed round, or return an identical retry."""
        number = request.round
        messages = [turn.message for turn in sorted(request.turns, key=lambda turn: turn.agent)]
        digest = content_sha256({"round": number, "messages": messages})
        if document is None:
            memory = self._initialize(request)
        else:
            state, memory = load_checkpoint(
                document, request, self._config, self._metadata.fingerprint
            )
            if number == state.observed:
                if digest != state.round_sha256:
                    raise ValueError("the latest round's messages changed")
                return StreamingResponse(result=report(state, memory, self._metadata), state=state)

        observations, updated_claims, invalid_peer_agents = self._observe.run(
            memory, messages, number, claims=self._config.claims
        )
        earlier_claims = {claim.source: claim for claim in memory.claims}
        for index, (agent, observation) in enumerate(
            zip(memory.agents, observations, strict=True)
        ):
            peer_ref = observation.peer_ref if observation is not None else None
            peer = earlier_claims.get(peer_ref) if peer_ref is not None else None
            memory.agents[index] = advance_agent(agent, observation, peer, number, self._config)
        if updated_claims is not None:
            memory.claims = updated_claims
        if self._config.judge and number > 1:
            memory.explanation = self._explain.run(
                memory,
                messages,
                number,
                invalid_peer_agents=invalid_peer_agents,
                earlier_claims=earlier_claims,
            )
        accepted = [observation for observation in observations if observation is not None]
        contexts = self._context.run(memory, messages, number, accepted, earlier_claims)
        forecasts = self._forecast.run(
            memory,
            number,
            samples=self._config.forecast_samples,
            contexts=contexts,
            observations=observations,
            earlier_claims=earlier_claims,
        )
        for agent_number, (agent, message) in enumerate(
            zip(memory.agents, messages, strict=True), 1
        ):
            pending = forecasts.get(agent_number)
            gap = bool(message.strip()) and pending is None
            memory.agents[agent_number - 1] = agent.model_copy(
                update={
                    "accounts": contexts.get(agent_number, agent.accounts),
                    "forecast": pending,
                    "forecast_gaps": agent.forecast_gaps + int(gap),
                }
            )
        next_state = StreamingState(
            session_id=request.session_id,
            observed=number,
            config=self._config,
            fingerprint=self._metadata.fingerprint,
            round_sha256=digest,
            memory=memory.model_dump(mode="json"),
        )
        return StreamingResponse(
            result=report(next_state, memory, self._metadata), state=next_state
        )

    def _initialize(self, request: RoundInput) -> Memory:
        """Analyze the task once and allocate empty memory for the roster."""
        question = request.question
        if request.round != 1 or question is None:
            raise ValueError("a streaming session starts with round 1 and the question")
        participant_count = len(request.turns)
        reference = self._reference.run(question)
        hypotheses = self._hypotheses.run(
            question, participant_count, behavioral_lenses=self._config.behavioral_lenses
        )
        return Memory(
            question=question,
            reference=render_reference(reference.reference)[:2400],
            hypotheses=render_hypotheses(hypotheses.models),
            agents=[AgentMemory() for _ in range(participant_count)],
        )
