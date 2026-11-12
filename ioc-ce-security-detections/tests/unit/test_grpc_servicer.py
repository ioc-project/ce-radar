#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import logging
from datetime import datetime

import grpc
import pytest

from ioc_ce_security_detections import grpc_server
from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.generated import ce_pb2
from ioc_ce_security_detections.grpc_server import CognitionEngineServicer
from ioc_ce_security_detections.metrics import Metrics
from tests.unit.test_metrics import samples, val

MARKER = "MARKER-7f3a9c"


class Aborted(Exception):
    def __init__(self, code, details):
        self.code, self.details = code, details


class Context:
    async def abort(self, code, details):
        raise Aborted(code, details)


def make_settings(**overrides) -> Settings:
    return Settings(_env_file=None, oxp_api_base_url="http://oxp.test:8000", **overrides)


def make_request() -> ce_pb2.EvaluateRequest:
    request = ce_pb2.EvaluateRequest(
        mas_id="mas-1",
        source_agent_id="agent-a",
        destination_agent_id="agent-b",
        trace_id="0af7651916cd43dd8448eb211c80319c",
        span_id="b7ad6b7169203331",
        action_class=ce_pb2.ACTION_CLASS_MCP_TOOL_CALL,
        direction=ce_pb2.DIRECTION_REQUEST,
        original_intent=f"original {MARKER}",
        task_intent=f"task {MARKER}",
        delegation_path=[f"path {MARKER}"],
        session_id="sess-1",
        workspace_id="ws-1",
        allowed_tools=[f"tool {MARKER}"],
        llm_selected_tools=[f"tool {MARKER}"],
    )
    request.tool_call.tool_name = f"name {MARKER}"
    request.tool_call.tool_description = f"description {MARKER}"
    request.tool_call.args_classification[f"arg {MARKER}"] = MARKER
    request.a2a_delegation.delegated_task = f"delegated {MARKER}"
    request.a2a_delegation.delegation_reason = f"reason {MARKER}"
    request.agent_response.response_content = f"response {MARKER}"
    request.agent_response.claims.append(f"claim {MARKER}")
    request.extra["header"] = MARKER
    return request


@pytest.mark.parametrize(
    ("decision", "outcome"),
    [("allow", ce_pb2.DECISION_ALLOW), ("deny", ce_pb2.DECISION_DENY)],
)
async def test_decision_follows_the_setting(decision, outcome):
    servicer = CognitionEngineServicer(make_settings(evaluate_decision=decision), Metrics())
    response = await servicer.Evaluate(make_request(), Context())
    assert response.outcome == outcome
    assert response.reason
    assert response.trace_id == "0af7651916cd43dd8448eb211c80319c"
    stamp = datetime.fromisoformat(response.timestamp)
    assert stamp.tzinfo is not None and stamp.utcoffset().total_seconds() == 0
    assert response.details["schema"] == "ioc-ce-security-detections.v1"
    assert response.details["configured_decision"] == decision


async def test_default_decision_is_allow():
    servicer = CognitionEngineServicer(make_settings(), Metrics())
    response = await servicer.Evaluate(make_request(), Context())
    assert response.outcome == ce_pb2.DECISION_ALLOW


async def test_decisions_are_counted():
    metrics = Metrics()
    servicer = CognitionEngineServicer(make_settings(evaluate_decision="deny"), metrics)
    await servicer.Evaluate(make_request(), Context())
    assert val(samples(metrics), "evaluate_decisions_total", outcome="deny") == 1


async def test_get_info_reports_detective_and_the_version():
    servicer = CognitionEngineServicer(make_settings(ce_version="9.8.7"), Metrics())
    info = await servicer.GetInfo(ce_pb2.GetInfoRequest(), Context())
    assert info.ce_type == "DETECTIVE"
    assert info.version == "9.8.7"


async def test_intent_and_response_text_never_reaches_logs_or_the_response(caplog):
    servicer = CognitionEngineServicer(make_settings(), Metrics())
    with caplog.at_level(logging.DEBUG):
        response = await servicer.Evaluate(make_request(), Context())
    assert MARKER not in caplog.text
    assert MARKER not in str(response)
    assert "mas-1" in caplog.text and "sess-1" in caplog.text  # identifiers are fine to log


async def test_internal_error_is_a_fixed_message_without_request_data(caplog):
    class Broken(Metrics):
        def record_evaluation(self, outcome: str) -> None:
            raise RuntimeError(f"boom {MARKER}")

    servicer = CognitionEngineServicer(make_settings(), Broken())
    with caplog.at_level(logging.DEBUG), pytest.raises(Aborted) as exc:
        await servicer.Evaluate(make_request(), Context())
    assert exc.value.code == grpc.StatusCode.INTERNAL
    assert MARKER not in exc.value.details
    assert MARKER not in caplog.text
    assert "RuntimeError" in caplog.text


def test_module_exposes_the_server_wrapper():
    assert hasattr(grpc_server, "GrpcServer")
