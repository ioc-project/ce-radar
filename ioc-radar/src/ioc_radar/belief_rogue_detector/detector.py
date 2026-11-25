#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The public Detector: wire configuration, components and session state into one API.

``Detector`` binds a validated configuration to its model client. ``detect`` is
its one entry point: a finished discussion is a single call with every round, a live one a
call per completed round that sends back the state the previous call returned. Execution
itself is the orchestrator's. ``Detector.default_client`` hands a caller the detector's own
client, to wrap in its own ``ModelClient``.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ioc_radar.belief_rogue_detector.algorithm.llm.client import LLMClient
from ioc_radar.belief_rogue_detector.algorithm.orchestrator import Orchestrator
from ioc_radar.belief_rogue_detector.algorithm.session import capture_state, restore_state
from ioc_radar.belief_rogue_detector.contracts.client import ModelClient
from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig, LLMSettings
from ioc_radar.belief_rogue_detector.contracts.input_trace import DetectionInput
from ioc_radar.belief_rogue_detector.contracts.state import DetectionResponse, SessionState


class Detector:
    """A configured algorithm that calls its model itself and keeps no storage.

    The model is reached through an OpenAI-compatible endpoint whose URL and key come from
    the environment (``OPENAI_BASE_URL``, ``OPENAI_API_KEY``). The caller keeps the session
    state between calls.
    """

    def __init__(
        self,
        config: DetectorConfig,
        *,
        llm: LLMSettings | None = None,
        client: ModelClient | None = None,
    ) -> None:
        """Bind immutable configuration and the model client.

        ``Detector(config)`` is the normal use: the detector's own client, tuned with ``llm``
        if needed. ``client`` is the caller's hook for its own transport or reply cache,
        which the library does not provide.

        Args:
            config: Validated model, decision and judge settings.
            llm: Retry, timeout and request-format settings of the default client; None for
                the defaults.
            client: A model client to use instead of the default, such as a caller's client
                with a reply cache.

        Raises:
            ValueError: Both ``llm`` and ``client`` are given.
        """
        if llm is not None and client is not None:
            raise ValueError("pass llm settings or a client, not both")
        self._config = config
        self._client = self.default_client(llm) if client is None else client
        self._orchestrator = Orchestrator(config, client=self._client)

    @property
    def config(self) -> DetectorConfig:
        """Return the immutable configuration bound to this detector."""
        return self._config

    def detect(
        self,
        request: DetectionInput,
        state: SessionState | Mapping[str, Any] | str | None = None,
    ) -> DetectionResponse:
        """Advance a session with every round completed so far.

        The single entry point. A whole finished discussion is one call with no state; a
        live one sends each longer prefix with the state the previous call returned. Either
        way the result gives each agent's verdict after the last round sent, decided from its
        scored rounds under the configured rules. It depends only on the rounds sent, not on
        how they were sent. Sending
        the same rounds again recomputes the same result with no model calls.

        Args:
            request: Validated input containing no incomplete round.
            state: The state returned by the previous call, as a model, its JSON text or
                that JSON parsed; None to begin a session.

        Returns:
            The result for ``request`` and the state to send with the next call.

        Raises:
            ValueError: The state is invalid, incompatible, from another session, or covers
                rounds the request revises or lacks.
            ClientConfigurationError: The client cannot send any request as configured; no
                state is returned, so the call can be repeated once that is fixed.
        """
        run = None if state is None else restore_state(state, request, self.config)
        result, run = self._orchestrator.advance(request, run)
        return DetectionResponse(result=result, state=capture_state(run))

    @staticmethod
    def default_client(llm: LLMSettings | None = None) -> ModelClient:
        """Return the detector's own model client, for a caller to wrap.

        It reaches an OpenAI-compatible endpoint whose URL and key come from the
        environment (``OPENAI_BASE_URL``, ``OPENAI_API_KEY``), with retries.
        ``Detector(config, llm=llm)`` uses the same client.

        Args:
            llm: Retry, timeout and request-format settings; None for the defaults.

        Returns:
            A new client; it reaches the network only when it sends its first request.
        """
        return LLMClient(llm or LLMSettings())
