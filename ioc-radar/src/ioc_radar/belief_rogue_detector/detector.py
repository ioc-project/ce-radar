#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The public streaming detector and its default model client."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ioc_radar.belief_rogue_detector.algorithm.llm.client import LLMClient
from ioc_radar.belief_rogue_detector.algorithm.streaming.runner import StreamingRunner
from ioc_radar.belief_rogue_detector.contracts.client import ModelClient
from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig, LLMSettings
from ioc_radar.belief_rogue_detector.contracts.input_trace import RoundInput
from ioc_radar.belief_rogue_detector.contracts.state import StreamingResponse, StreamingState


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
        self._streaming = StreamingRunner(config, self._client)

    @property
    def config(self) -> DetectorConfig:
        """Return the immutable configuration bound to this detector."""
        return self._config

    def detect(
        self,
        request: RoundInput,
        state: StreamingState | Mapping[str, Any] | str | None = None,
    ) -> StreamingResponse:
        """Advance streaming detection with one round and the previous compact checkpoint.

        Pass None for round 1. With a checkpoint, send round ``state.observed + 1``
        to advance. Resending round ``state.observed`` with the same messages returns
        that round's result without model calls. Other round numbers raise ValueError.

        Args:
            request: The current round's messages and the task in round 1.
            state: The previous checkpoint as a model, JSON string or mapping. Pass None
                to begin a session.

        Returns:
            The result after this round and the checkpoint for the next one.

        Raises:
            TypeError: The request is not a RoundInput.
            ValueError: The round or checkpoint is inconsistent with the session.
            ClientConfigurationError: The model client cannot send requests as configured.
        """
        if not isinstance(request, RoundInput):
            raise TypeError("request must be a RoundInput")
        return self._streaming.advance(request, state)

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
