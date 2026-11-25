#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The model-client contract: what the detector needs from a client.

``ModelClient`` is the interface every client satisfies, by having a matching ``send``. The
detector's own implementation is internal; ``Detector.default_client`` returns it. A caller
that wants a reply cache or another transport passes its own ``ModelClient`` to
``Detector``, for example one that wraps ``Detector.default_client()``.

Any other exception ``send`` raises fails that one request, which the detector records and
never repeats in the session; ``ClientConfigurationError`` instead fails the call.
"""

from __future__ import annotations

from typing import Any, Protocol

# Part of the protocol: the default client asks for this reasoning effort in every request,
# unless ``LLMSettings.send_reasoning_effort`` is off. It is added below ``send``, so a
# caller's reply cache must include it in its key.
REASONING_EFFORT = "medium"


class ClientConfigurationError(Exception):
    """The client cannot send any request as configured.

    No credentials are set, the endpoint rejected the key, or it does not know the model.
    Every later request would fail the same way, so ``Detector.detect`` raises it instead of
    recording failed requests in the session state.
    """


class ModelClient(Protocol):
    """What the detector needs from a model client."""

    def send(
        self,
        messages: list[dict[str, str]],
        model: str,
        *,
        max_tokens: int,
        response_schema: dict[str, Any] | None = None,
    ) -> str:
        """Answer one request with the reply text.

        Args:
            messages: Ordered system, user, and optional correction messages.
            model: Model identifier sent unchanged.
            max_tokens: Completion-token budget for this request.
            response_schema: Optional named JSON schema constraining the reply.

        Returns:
            The reply text.

        Raises:
            ClientConfigurationError: No request can succeed as the client is configured.
        """
        ...
