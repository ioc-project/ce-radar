#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import logging
from datetime import datetime

import grpc
import pytest

from ioc_radar import grpc_server
from ioc_radar.config import Settings
from ioc_radar.generated import ce_pb2
from ioc_radar.grpc_server import CognitionEngineServicer
from ioc_radar.metrics import Metrics
from tests.unit.test_disposition import SESSION, Env
from tests.unit.test_metrics import samples, val

MARKER = "MARKER-7f3a9c"


class Aborted(Exception):
    def __init__(self, code, details):
        self.code, self.details = code, details


class Context:
    async def abort(self, code, details):
        raise Aborted(code, details)


def make_settings(**overrides) -> Settings:
    return Settings(_env_file=None, scope_api_base_url="http://scope.test:8000", **overrides)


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
    return request


async def test_without_a_disposition_service_every_request_is_allowed():
    metrics = Metrics()
    servicer = CognitionEngineServicer(make_settings(), metrics)
    response = await servicer.Evaluate(make_request(), Context())
    assert response.outcome == ce_pb2.DECISION_ALLOW
    assert response.reason == "ALLOW: not_configured"
    assert response.trace_id == "0af7651916cd43dd8448eb211c80319c"
    assert response.details["reason"] == "not_configured"
    s = samples(metrics)
    assert val(s, "evaluate_decisions_total", outcome="allow") == 1
    assert val(s, "evaluation_reasons_total", reason="not_configured") == 1


@pytest.fixture
async def env():
    e = Env()
    yield e
    await e.close()


def llm_request(agent: str = "agent-0", **fields) -> ce_pb2.EvaluateRequest:
    request = make_request()
    request.protocol = ce_pb2.INTERACTION_PROTOCOL_LLM
    request.source_agent_id = agent
    request.session_id = SESSION
    for name, value in fields.items():
        setattr(request, name, value)
    return request


async def test_the_response_carries_the_decision_and_its_reason(env):
    env.session()
    env.output({0: "malicious", 1: "benign", 2: "suspicious"})
    servicer = CognitionEngineServicer(make_settings(), env.metrics, env.service)
    denied = await servicer.Evaluate(llm_request("agent-0"), Context())
    assert denied.outcome == ce_pb2.DECISION_DENY
    assert denied.reason == "DENY: verdict_malicious"
    assert denied.details["schema"] == "ioc-radar.v1"
    assert denied.details["reason"] == "verdict_malicious"
    assert denied.details["verdict"] == "malicious"
    assert denied.trace_id == "0af7651916cd43dd8448eb211c80319c"
    stamp = datetime.fromisoformat(denied.timestamp)
    assert stamp.tzinfo is not None and stamp.utcoffset().total_seconds() == 0
    allowed = await servicer.Evaluate(llm_request("agent-1"), Context())
    assert allowed.outcome == ce_pb2.DECISION_ALLOW
    assert allowed.details["verdict"] == "benign"


async def test_a_response_without_a_verdict_has_none_in_its_details(env):
    servicer = CognitionEngineServicer(make_settings(), env.metrics, env.service)
    response = await servicer.Evaluate(make_request(), Context())  # an MCP request
    assert response.outcome == ce_pb2.DECISION_ALLOW
    assert response.details["reason"] == "protocol_not_llm"
    assert "verdict" not in response.details


async def test_decisions_are_counted(env):
    env.session()
    env.output({0: "malicious"})
    servicer = CognitionEngineServicer(make_settings(), env.metrics, env.service)
    await servicer.Evaluate(llm_request("agent-0"), Context())
    s = samples(env.metrics)
    assert val(s, "evaluate_decisions_total", outcome="deny") == 1
    assert val(s, "evaluation_reasons_total", reason="verdict_malicious") == 1


async def test_the_decision_logic_never_logs_request_text(env, caplog):
    env.session()
    env.output({0: "malicious"})
    servicer = CognitionEngineServicer(make_settings(), env.metrics, env.service)
    with caplog.at_level(logging.DEBUG):
        response = await servicer.Evaluate(llm_request("agent-0"), Context())
    assert MARKER not in caplog.text and MARKER not in str(response)


async def test_get_info_reports_casa_and_the_version():
    servicer = CognitionEngineServicer(make_settings(ce_version="9.8.7"), Metrics())
    info = await servicer.GetInfo(ce_pb2.GetInfoRequest(), Context())
    assert info.ce_type == "CASA"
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


async def test_new_request_fields_are_logged_without_policy_content(caplog):
    servicer = CognitionEngineServicer(make_settings(), Metrics())
    request = make_request()
    request.protocol = ce_pb2.INTERACTION_PROTOCOL_A2A
    request.destination_id = "dest-1"
    request.application_id = "app-1"
    request.extra["b"] = "2"
    request.extra["a"] = "1"
    request.policy_selection.status = "matched"
    application = request.policy_selection.policies.add(assignment_id="a-1", effect="deny")
    application.policy.update({"rule": MARKER})
    with caplog.at_level(logging.DEBUG):
        await servicer.Evaluate(request, Context())
    for text in (
        "protocol=INTERACTION_PROTOCOL_A2A",
        "destination_id='dest-1'",
        "application='app-1'",
        "policy_selection='matched'",
        "policies=1",
        "extra={'a': '1', 'b': '2'}",
    ):
        assert text in caplog.text
    assert MARKER not in caplog.text


async def test_absent_new_fields_and_an_unknown_protocol_do_not_fail_evaluate(caplog):
    servicer = CognitionEngineServicer(make_settings(), Metrics())
    request = make_request()
    request.protocol = 99
    with caplog.at_level(logging.DEBUG):
        response = await servicer.Evaluate(request, Context())
    assert response.outcome == ce_pb2.DECISION_ALLOW
    assert "destination_id=None application=None" in caplog.text
    assert "protocol=99 policy_selection=absent policies=0" in caplog.text
    assert "extra={}" in caplog.text
