#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The detector's own model client: an OpenAI-compatible endpoint with retries.

Credentials and the endpoint come from the environment, as the OpenAI SDK reads them
(``OPENAI_API_KEY``, ``OPENAI_BASE_URL``); they are never stored in settings, state, results
or logs. The SDK client is created on the first request, so building a detector needs no
credentials. Callers reach it through ``Detector.default_client``.
"""

from __future__ import annotations

import threading
from typing import Any

from ioc_radar.belief_rogue_detector.algorithm.constants import REASON_CHARS
from ioc_radar.belief_rogue_detector.contracts.client import (
    REASONING_EFFORT,
    ClientConfigurationError,
)
from ioc_radar.belief_rogue_detector.contracts.configuration import LLMSettings

MAX_RESPONSE_CHARS = 100_000


class LLMClient:
    """Send the detector's requests to its model; safe to share between threads."""

    def __init__(self, settings: LLMSettings) -> None:
        """Bind the client settings.

        Args:
            settings: Retry, timeout and request-format settings.
        """
        self._settings = settings
        self._sdk: Any = None
        self._lock = threading.Lock()

    def send(
        self,
        messages: list[dict[str, str]],
        model: str,
        *,
        max_tokens: int,
        response_schema: dict[str, Any] | None = None,
    ) -> str:
        """Answer one request from the model.

        Args:
            messages: Ordered system, user, and optional correction messages.
            model: Model identifier sent unchanged.
            max_tokens: Completion-token budget for this request.
            response_schema: Optional named JSON schema constraining the reply.

        Returns:
            The reply text.

        Raises:
            ClientConfigurationError: No credentials are set, or the endpoint rejected the key
                or does not know the model.
            openai.OpenAIError: The endpoint rejected the request otherwise, or the SDK's
                retries ran out.
            RuntimeError: The model refused the request.
            ValueError: The reply is longer than ``MAX_RESPONSE_CHARS``.
        """
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            self._settings.token_limit_parameter: max_tokens,
        }
        if self._settings.send_reasoning_effort:
            body["reasoning_effort"] = REASONING_EFFORT
        if response_schema is not None:
            body["response_format"] = {"type": "json_schema", "json_schema": response_schema}
        return self._complete(body)

    def _complete(self, body: dict[str, Any]) -> str:
        """Make one model request: the only step that reaches the network.

        Args:
            body: Chat-completions request body.

        Returns:
            The reply text.

        Raises:
            ClientConfigurationError: No credentials are set, or the endpoint rejected the key
                or does not know the model (401, 403, 404).
            RuntimeError: The model refused the request.
            ValueError: The reply is longer than ``MAX_RESPONSE_CHARS``.
        """
        import openai

        with self._lock:
            if self._sdk is None:
                # The SDK retries timeouts, lost connections, 408, 409, 429 and 5xx with
                # backoff, honouring Retry-After; every other rejection fails at once.
                try:
                    self._sdk = openai.OpenAI(
                        max_retries=self._settings.max_attempts - 1,
                        timeout=self._settings.timeout_s,
                    )
                except openai.OpenAIError as exc:
                    raise ClientConfigurationError(str(exc)[:REASON_CHARS]) from exc
        try:
            completion = self._sdk.chat.completions.create(**body)
        except (
            openai.AuthenticationError,
            openai.PermissionDeniedError,
            openai.NotFoundError,
        ) as exc:
            raise ClientConfigurationError(f"{type(exc).__name__}: {exc}"[:REASON_CHARS]) from exc
        message = completion.choices[0].message
        # A structured-output reply refuses in its own field and leaves the content empty.
        if refusal := getattr(message, "refusal", None):
            raise RuntimeError(f"the model refused: {refusal}"[:REASON_CHARS])
        content = message.content or ""
        if len(content) > MAX_RESPONSE_CHARS:
            raise ValueError("model reply exceeds the size limit")
        return content
