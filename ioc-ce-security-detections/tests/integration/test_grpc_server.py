#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import asyncio
import socket
import time

import grpc
import httpx
import pytest
from fastapi.testclient import TestClient
from grpc_reflection.v1alpha import reflection_pb2, reflection_pb2_grpc

from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.generated import ce_pb2, ce_pb2_grpc
from ioc_ce_security_detections.grpc_server import GrpcServer, GrpcStartError
from ioc_ce_security_detections.main import create_app
from ioc_ce_security_detections.metrics import Metrics
from tests.fake_oxp import FakeOxp
from tests.unit.test_metrics import samples, val


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def make_settings(**overrides) -> Settings:
    return Settings(_env_file=None, oxp_api_base_url="http://oxp.test:8000", **overrides)


def request() -> ce_pb2.EvaluateRequest:
    return ce_pb2.EvaluateRequest(mas_id="m", trace_id="t" * 32, session_id="s")


async def test_both_operations_over_a_real_channel():
    metrics = Metrics()
    server = GrpcServer(make_settings(evaluate_decision="deny"), metrics, bind_port=0)
    await server.start()
    try:
        async with grpc.aio.insecure_channel(f"127.0.0.1:{server.port}") as channel:
            stub = ce_pb2_grpc.CognitionEngineStub(channel)
            info = await stub.GetInfo(ce_pb2.GetInfoRequest())
            assert info.ce_type == "DETECTIVE"
            response = await stub.Evaluate(request())
            assert response.outcome == ce_pb2.DECISION_DENY
            assert response.trace_id == "t" * 32
    finally:
        await server.stop(grace=1)
    assert val(samples(metrics), "evaluate_decisions_total", outcome="deny") == 1


async def test_reflection_lists_the_service():
    server = GrpcServer(make_settings(), Metrics(), bind_port=0)
    await server.start()
    try:
        async with grpc.aio.insecure_channel(f"127.0.0.1:{server.port}") as channel:
            stub = reflection_pb2_grpc.ServerReflectionStub(channel)
            call = stub.ServerReflectionInfo(
                iter([reflection_pb2.ServerReflectionRequest(list_services="")])
            )
            names = []
            async for reply in call:
                names += [s.name for s in reply.list_services_response.service]
                break
        assert "ioc.ce.v1.CognitionEngine" in names
    finally:
        await server.stop(grace=1)


async def test_stop_completes_within_the_grace_period():
    server = GrpcServer(make_settings(), Metrics(), bind_port=0)
    await server.start()
    started = time.monotonic()
    await server.stop(grace=1)
    assert time.monotonic() - started < 3


async def test_a_busy_port_fails_startup_naming_the_setting():
    port = free_port()
    # A dual-stack wildcard listener holds the port on both IPv4 and IPv6.
    with socket.socket(socket.AF_INET6) as blocker:
        blocker.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        blocker.bind(("::", port))
        blocker.listen()
        server = GrpcServer(make_settings(grpc_port=port), Metrics())
        with pytest.raises(GrpcStartError, match="IOCCE_GRPC_PORT"):
            await server.start()


def test_app_serves_grpc_and_a_call_never_causes_an_oxp_request():
    port = free_port()
    oxp = FakeOxp()
    app = create_app(
        make_settings(grpc_port=port),
        run_grpc=True,
        transport=httpx.MockTransport(oxp),
        sleep=lambda s: asyncio.sleep(0.01),
    )

    async def call() -> ce_pb2.EvaluateResponse:
        async with grpc.aio.insecure_channel(f"127.0.0.1:{port}") as channel:
            return await ce_pb2_grpc.CognitionEngineStub(channel).Evaluate(request())

    with TestClient(app) as client:
        response = asyncio.run(call())
        assert response.outcome == ce_pb2.DECISION_ALLOW
        assert client.get("/health").status_code == 200
        assert b'evaluate_decisions_total{outcome="allow"} 1.0' in client.get("/metrics").content
    assert oxp.requests == [] and oxp.stored == []


def test_run_grpc_defaults_to_off():
    port = free_port()
    app = create_app(make_settings(grpc_port=port), run_checker=False)
    with TestClient(app):
        with socket.socket() as s:
            assert s.connect_ex(("127.0.0.1", port)) != 0
