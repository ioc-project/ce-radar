#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""``Evaluate`` over a real gRPC channel, answered from the stored detector output
(specs/2026-12-18-evaluate-agent-verdict, quickstart steps 1-4)."""

import asyncio
import time

import grpc
import httpx
import pytest

from ioc_radar.checker import ScopeChecker
from ioc_radar.generated import ce_pb2, ce_pb2_grpc
from ioc_radar.grpc_server import GrpcServer
from ioc_radar.main import create_app
from ioc_radar.sessions import SessionStore
from ioc_radar.state import HealthState
from tests.unit.test_disposition import SESSION, Env

LLM = ce_pb2.INTERACTION_PROTOCOL_LLM


@pytest.fixture
async def served():
    env = Env()
    server = GrpcServer(env.settings, env.metrics, bind_port=0, disposition=env.service)
    await server.start()
    channel = grpc.aio.insecure_channel(f"127.0.0.1:{server.port}")
    env.stub = ce_pb2_grpc.CognitionEngineStub(channel)
    try:
        yield env
    finally:
        await channel.close()
        await server.stop(grace=1)
        await env.close()


def request(agent: str, protocol: int = LLM, **fields) -> ce_pb2.EvaluateRequest:
    return ce_pb2.EvaluateRequest(
        mas_id="m",
        trace_id="t" * 32,
        source_agent_id=agent,
        protocol=protocol,
        session_id=SESSION,
        **fields,
    )


async def test_malicious_is_denied_and_the_others_and_other_protocols_allowed(served):
    served.session()
    served.output({0: "malicious", 1: "suspicious", 2: "benign"})
    outcomes = {
        "malicious": (await served.stub.Evaluate(request("agent-0"))).outcome,
        "suspicious": (await served.stub.Evaluate(request("agent-1"))).outcome,
        "benign": (await served.stub.Evaluate(request("agent-2"))).outcome,
        "mcp": (
            await served.stub.Evaluate(request("agent-0", ce_pb2.INTERACTION_PROTOCOL_MCP))
        ).outcome,
    }
    assert outcomes == {
        "malicious": ce_pb2.DECISION_DENY,
        "suspicious": ce_pb2.DECISION_ALLOW,
        "benign": ce_pb2.DECISION_ALLOW,
        "mcp": ce_pb2.DECISION_ALLOW,
    }


async def test_the_reason_and_verdict_reach_the_caller(served):
    served.session()
    served.output({0: "malicious"})
    response = await served.stub.Evaluate(request("agent-0"))
    assert response.reason == "DENY: verdict_malicious"
    assert response.details["verdict"] == "malicious"
    assert response.trace_id == "t" * 32


async def test_two_span_only_requests_make_one_span_request(served):
    served.session()
    served.output({0: "malicious"})
    served.scope.span_sessions["sp-1"] = SESSION
    for _ in range(2):
        response = await served.stub.Evaluate(
            ce_pb2.EvaluateRequest(
                trace_id="t" * 32, source_agent_id="agent-0", protocol=LLM, span_id="sp-1"
            )
        )
        assert response.outcome == ce_pb2.DECISION_DENY
    assert len(served.scope.span_event_requests) == 1


# ---- waiting for the detector (US3) ----


async def settle(times: int = 20) -> None:
    for _ in range(times):
        await asyncio.sleep(0)


async def test_a_finished_round_without_output_waits_while_others_are_answered(served):
    served.session()
    served.session("other", rounds=0)
    waiting = asyncio.ensure_future(served.stub.Evaluate(request("agent-0")))
    await asyncio.sleep(0.1)
    assert not waiting.done()
    started = time.monotonic()
    other = await served.stub.Evaluate(
        ce_pb2.EvaluateRequest(
            trace_id="t" * 32, source_agent_id="agent-0", protocol=LLM, session_id="other"
        )
    )
    assert other.outcome == ce_pb2.DECISION_ALLOW and time.monotonic() - started < 1
    served.output({0: "malicious"})
    served.signals.notify(SESSION)
    response = await asyncio.wait_for(waiting, 2)
    assert response.outcome == ce_pb2.DECISION_DENY


async def test_a_client_deadline_ends_a_waiting_call_without_leaking(served):
    served.session()
    with pytest.raises(grpc.aio.AioRpcError) as exc:
        await served.stub.Evaluate(request("agent-0"), timeout=0.2)
    assert exc.value.code() == grpc.StatusCode.DEADLINE_EXCEEDED
    await asyncio.sleep(0.1)
    assert served.signals.waiting == 0 and served.signals.sessions == 0


async def test_health_and_a_collection_round_run_while_a_hundred_calls_wait(served):
    served.session()
    app = create_app(served.settings, run_checker=False)
    checker = ScopeChecker(
        served.settings,
        HealthState(),
        sessions=SessionStore(),
        transport=httpx.MockTransport(served.scope),
    )
    calls = [asyncio.ensure_future(served.stub.Evaluate(request("agent-0"))) for _ in range(100)]
    try:
        for _ in range(50):
            await asyncio.sleep(0.02)
            if served.signals.waiting == 100:
                break
        assert served.signals.waiting == 100
        started = time.monotonic()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://ce.test"
        ) as client:
            assert (await client.get("/health")).status_code == 200
            assert (await client.get("/metrics")).status_code == 200
        summary = await checker.run_round()
        assert summary.outcome == "idle"
        assert time.monotonic() - started < 1
        served.output({0: "benign"})
        served.signals.notify(SESSION)
        results = await asyncio.wait_for(asyncio.gather(*calls), 5)
        assert {r.outcome for r in results} == {ce_pb2.DECISION_ALLOW}
    finally:
        for call in calls:
            call.cancel()
        await checker.aclose()


# ---- always-block list through the application's item (US4) ----


async def test_a_session_started_with_a_listed_agent_denies_it_and_keeps_its_list():
    from ioc_radar.config import Settings
    from ioc_radar.disposition import DispositionService, OutputSignals
    from ioc_radar.generated import ce_pb2 as pb
    from ioc_radar.mas_id import MasIdCache
    from ioc_radar.metrics import Metrics
    from ioc_radar.session_settings import SessionSettingsResolver
    from ioc_radar.sessions import STARTED
    from ioc_radar.store import build_config_item
    from tests.fake_scope import FakeScope

    ce_id = "bbb8abd7-982b-4d07-908d-bc0204930d30"
    mas = "f595381b-0605-450d-a83f-b3ece137a6c6"
    scope = FakeScope()
    scope.serve_spans = True
    scope.application_ids["sa"] = mas
    scope.add("sa", 1, 3)
    item = {"always_block_agents": ["agent-1"]}
    scope.stored_write(build_config_item(ce_id, mas, item, mas).to_dict())
    settings = Settings(
        _env_file=None, scope_api_base_url="http://scope.test:8000", detector_model="m"
    )
    metrics = Metrics()
    sessions = SessionStore()
    checker = ScopeChecker(
        settings,
        HealthState(),
        sessions=sessions,
        metrics=metrics,
        transport=httpx.MockTransport(scope),
        session_settings=SessionSettingsResolver(
            settings, lambda: ce_id, MasIdCache(settings.mas_id_cache_size, 10.0), metrics
        ),
    )
    service = DispositionService(
        settings, sessions, checker.client, lambda: ce_id, metrics, OutputSignals()
    )
    try:
        sessions.apply_event(STARTED, "sa")
        await checker.run_round()  # the session's limits are chosen: the list is copied
        assert sessions.get("sa").limits.always_block_agents == frozenset({"agent-1"})

        def ask(agent: str):
            return service.decide(
                pb.EvaluateRequest(protocol=LLM, source_agent_id=agent, session_id="sa")
            )

        assert (await ask("agent-1")).reason == "configured_block"
        assert (await ask("agent-2")).reason == "no_round_yet"
        # The application's item changes: the running session keeps its copy ...
        scope.stored_write(
            build_config_item(ce_id, mas, {"always_block_agents": ["agent-2"]}, mas).to_dict()
        )
        await checker.run_round()
        assert (await ask("agent-1")).reason == "configured_block"
        assert (await ask("agent-2")).reason == "no_round_yet"
        # ... and a session started afterwards uses the new list.
        scope.application_ids["sb"] = mas
        scope.add("sb", 1, 3)
        sessions.apply_event(STARTED, "sb")
        await checker.run_round()
        assert sessions.get("sb").limits.always_block_agents == frozenset({"agent-2"})
    finally:
        await checker.aclose()
