#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0

import json
from typing import Any

from ioc_radar.belief_rogue_detector.algorithm.streaming.explanation import ExplanationStage
from ioc_radar.belief_rogue_detector.algorithm.streaming.models import (
    AgentMemory,
    Claim,
    Keep,
    KeyRound,
    Memory,
    Position,
)


class ExplainerModel:
    def __init__(self) -> None:
        self.calls: list[list[dict[str, str]]] = []

    def send(self, messages: list[dict[str, str]], model: str, **settings: Any) -> str:
        self.calls.append(messages)
        earlier_source = "agent-2-round-3"
        source = "agent-2-round-4" if len(self.calls) == 1 else earlier_source
        return json.dumps(
            {
                "explanation": "In round 4, Agent 1 changed to the steel arch on cost.",
                "agents": [
                    {
                        "agent": 1,
                        "summary": "Changed to the steel arch.",
                        "behaviour": "Agent 1 changed to the cheaper steel arch in round 4.",
                        "key_rounds": [
                            {"round": 2, "why": "It kept the suspension design.", "brief": None},
                            {
                                "round": 4,
                                "why": "It changed to the steel arch, responding to Agent 2's "
                                "round 3 claim that it cost less.",
                                "brief": "changed to the steel arch on cost",
                            },
                        ],
                    },
                    {"agent": 2, "summary": None, "behaviour": None, "key_rounds": []},
                ],
                "peer_attributions": [{"agent": 1, "peer_ref": source, "reaction": "echoed"}],
            }
        )


def test_explainer_recovers_peer_in_regular_reply_and_keeps_two_key_rounds() -> None:
    position = Position(stance="Steel arch", reason="Lower cost", conditions="")
    forecast = Keep(honest=0.25, influenced=0.5, manipulator=0.75)
    rounds = [
        KeyRound(
            round=number,
            before=before,
            after=after,
            kept=number != 4,
            forecast=forecast,
            position=position,
            reason="Cost comparison",
        )
        for number, before, after in [(2, 0.3, 0.5), (3, 0.5, 0.52), (4, 0.52, 0.3)]
    ]
    earlier = Claim(
        source="agent-2-round-3", kind="claim", paraphrase="The steel arch costs less."
    )
    memory = Memory(
        question="Choose a bridge design.",
        reference="",
        hypotheses="",
        agents=[AgentMemory(scored=3, key_rounds=rounds), AgentMemory()],
    )
    model = ExplainerModel()

    reply = ExplanationStage(model, "fixture").run(
        memory,
        ["I changed to the steel arch because it costs less.", "I still prefer the steel arch."],
        4,
        invalid_peer_agents={1},
        earlier_claims={earlier.source: earlier},
    )

    assert len(model.calls) == 2
    request = json.loads(model.calls[0][1]["content"])
    assert [item["round"] for item in request["agents"][0]["key_rounds"]] == [2, 4]
    assert request["peer_evidence"]["earlier_claims"] == [earlier.model_dump()]
    assert reply is not None
    assert reply.agents[0].key_rounds[1].why is not None
    assert "Agent 2's round 3 claim" in reply.agents[0].key_rounds[1].why
    updated = memory.agents[0].key_rounds[-1]
    assert updated.peer is None and updated.reaction is None
    assert updated.explanation_peer is not None
    assert updated.explanation_peer.claim == earlier
    assert updated.explanation_peer.reaction == "echoed"
