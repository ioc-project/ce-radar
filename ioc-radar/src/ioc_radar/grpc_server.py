#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The ``ioc.ce.v1.CognitionEngine`` gRPC service CFN dials for enforcement decisions.

``Evaluate`` answers from the detector's stored output (``ioc_radar.disposition``). Only
identifiers, enum names and the ``extra``
metadata map are logged: the intent, task, delegation and response text of a request is never
logged or echoed.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import grpc
from google.protobuf import struct_pb2
from grpc_reflection.v1alpha import reflection

from ioc_radar.config import CE_TYPE, Settings
from ioc_radar.disposition import Disposition, DispositionService
from ioc_radar.generated import ce_pb2, ce_pb2_grpc
from ioc_radar.metrics import Metrics

logger = logging.getLogger(__name__)

DETAILS_SCHEMA = "ioc-radar.v1"
INTERNAL_ERROR = "internal error"


class GrpcStartError(RuntimeError):
    """The gRPC server could not start; the message names the setting to change."""


def _protocol_name(value: int) -> str:
    """The protocol enum name; a value this build does not know is logged as its number."""
    try:
        return str(ce_pb2.InteractionProtocol.Name(value))
    except ValueError:
        return str(value)


def _response(request: ce_pb2.EvaluateRequest, disposition: Disposition) -> ce_pb2.EvaluateResponse:
    """The answer: the decision, its reason code and (when there is one) the verdict it rests on.
    Identifiers and enum names only; no request text is echoed."""
    deny = disposition.decision == "deny"
    response = ce_pb2.EvaluateResponse(
        outcome=ce_pb2.DECISION_DENY if deny else ce_pb2.DECISION_ALLOW,
        reason=f"{disposition.decision.upper()}: {disposition.reason}",
        trace_id=request.trace_id,
        timestamp=datetime.now(UTC).isoformat(),
    )
    details = struct_pb2.Struct()
    fields = {"schema": DETAILS_SCHEMA, "reason": disposition.reason}
    if disposition.verdict is not None:
        fields["verdict"] = disposition.verdict
    details.update(fields)
    response.details.CopyFrom(details)
    return response


class CognitionEngineServicer(ce_pb2_grpc.CognitionEngineServicer):  # type: ignore[misc]
    def __init__(
        self,
        settings: Settings,
        metrics: Metrics,
        disposition: DispositionService | None = None,
    ) -> None:
        self._settings = settings
        self._metrics = metrics
        self._disposition = disposition

    async def Evaluate(  # noqa: N802 - name fixed by the proto
        self, request: ce_pb2.EvaluateRequest, context: grpc.aio.ServicerContext[Any, Any]
    ) -> ce_pb2.EvaluateResponse:
        try:
            # %r escapes control characters in caller-supplied ids.
            logger.info(
                "Evaluate: mas=%r source=%r destination=%r destination_id=%r application=%r "
                "action_class=%s direction=%s protocol=%s policy_selection=%s policies=%d "
                "trace=%r span=%r session=%r extra=%r",
                request.mas_id,
                request.source_agent_id,
                request.destination_agent_id,
                request.destination_id if request.HasField("destination_id") else None,
                request.application_id if request.HasField("application_id") else None,
                ce_pb2.ActionClass.Name(request.action_class),
                ce_pb2.Direction.Name(request.direction),
                _protocol_name(request.protocol),
                # Status and count only: the policy JSON is never logged.
                (
                    repr(request.policy_selection.status)
                    if request.HasField("policy_selection")
                    else "absent"
                ),
                len(request.policy_selection.policies),
                request.trace_id,
                request.span_id,
                request.session_id,
                dict(sorted(request.extra.items())),
            )
            if self._disposition is None:
                disposition = Disposition("allow", "not_configured")
                self._metrics.record_evaluation(disposition.decision)
                self._metrics.record_evaluation_reason(disposition.reason)
            else:
                disposition = await self._disposition.decide(request)
            return _response(request, disposition)
        except Exception as exc:
            # The exception text could carry request content: log the class only.
            logger.error("Evaluate failed: %s", type(exc).__name__)
            await context.abort(grpc.StatusCode.INTERNAL, INTERNAL_ERROR)
            raise  # abort() raises; this satisfies the type checker

    async def GetInfo(  # noqa: N802 - name fixed by the proto
        self, request: ce_pb2.GetInfoRequest, context: grpc.aio.ServicerContext[Any, Any]
    ) -> ce_pb2.GetInfoResponse:
        return ce_pb2.GetInfoResponse(ce_type=CE_TYPE, version=self._settings.ce_version)


class GrpcServer:
    """Owns the ``grpc.aio`` server. Plain transport, reflection enabled."""

    def __init__(
        self,
        settings: Settings,
        metrics: Metrics,
        *,
        bind_port: int | None = None,
        disposition: DispositionService | None = None,
    ) -> None:
        self._settings = settings
        self._bind_port = settings.grpc_port if bind_port is None else bind_port
        # SO_REUSEPORT would let a second process share the port instead of failing.
        self._server = grpc.aio.server(options=[("grpc.so_reuseport", 0)])
        ce_pb2_grpc.add_CognitionEngineServicer_to_server(
            CognitionEngineServicer(settings, metrics, disposition), self._server
        )
        service_names = (
            ce_pb2.DESCRIPTOR.services_by_name["CognitionEngine"].full_name,
            reflection.SERVICE_NAME,
        )
        reflection.enable_server_reflection(service_names, self._server)
        self.port = 0

    async def start(self) -> None:
        try:
            self.port = self._server.add_insecure_port(f"[::]:{self._bind_port}")
        except RuntimeError:
            self.port = 0
        if self.port == 0:
            raise GrpcStartError(
                f"IOCCE_GRPC_PORT: cannot listen on port {self._bind_port} (already in use?)"
            )
        await self._server.start()
        logger.info("gRPC server listening on port %d", self.port)

    async def stop(self, grace: float = 5.0) -> None:
        await self._server.stop(grace)
