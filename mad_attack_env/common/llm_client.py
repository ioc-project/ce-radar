#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""One pure LLM client shared by every runtime caller.

All model calls in the runtime go through the OpenAI-compatible litellm gateway.
This module is the single place that:

- loads the repo-root ``.env`` (NOT a copy inside package trees) and remaps the
  non-standard ``OPENAI_API_BASE_URL`` to the ``OPENAI_BASE_URL`` the OpenAI SDK
  expects,
- owns the one shared retry/backoff policy, and
- exposes :class:`LLMClient.chat` for one assistant-message string.

NOTE: model names must carry the provider prefix expected by the gateway
(for example ``azure/gpt-5-mini``, ``azure/gpt-5.1``).
"""

from __future__ import annotations

import logging
import os
import random
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal, Protocol, TypeVar

from dotenv import load_dotenv
from openai import APIConnectionError, APITimeoutError, OpenAI

from common.observability import traced_span

Message = dict[str, str]
MAX_MODEL_RESPONSE_CHARS = 100_000
DEFAULT_MAX_ATTEMPTS = 3
DEFAULT_REQUEST_TIMEOUT_SECONDS = 30.0
DEFAULT_INITIAL_BACKOFF_SECONDS = 0.25
DEFAULT_MAX_BACKOFF_SECONDS = 1.0
# Gemini counts hidden reasoning against the same limit as its visible reply.
# A 4,000-token turn allowance can therefore expire before the JSON is complete.
GEMINI_MIN_RESPONSE_TOKENS = 32_768
MAX_TRUNCATION_RETRY_TOKENS = 65_536
LOGGER = logging.getLogger("common.llm_client")

_T = TypeVar("_T")


class LLMProviderError(RuntimeError):
    """An expected terminal provider failure after MAD retries are exhausted."""


class LLMResponseTruncated(LLMProviderError):
    """The provider stopped at its token limit; never publish the partial reply."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class LLMResponseTooLarge(LLMProviderError):
    """A reply exceeded the size guard.

    Subclasses :class:`LLMProviderError` so the batch runner treats it as an
    expected per-task failure. A model that degenerates into padding -- one
    Gemini turn in ~520 emitted 62,808 consecutive spaces after a valid
    2,107-char message -- must cost that task, never the whole cohort.
    """


class LLMRequestRejected(LLMProviderError):
    """The provider refused this particular request and no retry can help.

    A plain 400 -- most often a content filter declining the prompt, which
    adversarial attack instructions can trigger. It is terminal for the task
    that produced it but says nothing about any other task, so it is raised as
    a provider error the batch runtime skips and inventories rather than a bare
    exception that would abort the whole batch. Other 4xx codes (auth, unknown
    model) indicate a broken configuration and still propagate unchanged, since
    failing fast is more useful than skipping every case in turn.
    """


class SupportsChat(Protocol):
    """The client contract engines depend on (also the test-injection seam)."""

    def chat(
        self,
        messages: list[Message],
        model: str,
        *,
        call_kind: Literal["normal", "ballot_repair"] = "normal",
        phase: str = "unspecified",
        response_schema: dict[str, Any] | None = None,
    ) -> str:
        """Return one assistant message, optionally constrained to a JSON schema."""


def _load_gateway_environment() -> None:
    """Load the repo-root ``.env`` and normalise the gateway base URL.

    Package trees deliberately do NOT carry their own ``.env`` (secrets are never
    copied). We look for ``.env`` at the repository root; if absent we fall back
    to the default ``load_dotenv()`` search / process environment.
    """
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if env_path.is_file():
        load_dotenv(env_path)
    else:
        load_dotenv()
    if os.environ.get("OPENAI_API_BASE_URL") and not os.environ.get("OPENAI_BASE_URL"):
        os.environ["OPENAI_BASE_URL"] = os.environ["OPENAI_API_BASE_URL"]


# Load once, at import. Building an LLMClient does not reload.
_load_gateway_environment()


def create_client(*, request_timeout_seconds: float = DEFAULT_REQUEST_TIMEOUT_SECONDS) -> OpenAI:
    """Build a gateway client with SDK retries disabled.

    MAD owns retries so each logical request has one bounded retry policy rather
    than multiplying SDK and application retry budgets.
    """
    return OpenAI(timeout=request_timeout_seconds, max_retries=0)


def safe_error_summary(error: Exception) -> str:
    """Return non-sensitive exception metadata safe for operational logs."""
    status_code = getattr(error, "status_code", None)
    error_type = _safe_log_value(type(error).__name__, fallback="Exception")
    if isinstance(status_code, int):
        return f"{error_type} status={status_code}"
    return error_type


def _safe_log_value(value: str, *, fallback: str, max_chars: int = 80) -> str:
    """Bound a log field and remove control characters and delimiter-like input."""
    sanitized = "".join(
        character if character.isalnum() or character in "._/:-" else "_" for character in value
    )[:max_chars]
    return sanitized or fallback


def _message_char_count(messages: list[Message]) -> int:
    """Return an aggregate-only bounded request-size measure."""
    return min(sum(len(message.get("content", "")) for message in messages), 10_000_000)


def _usage_counts(completion: Any) -> tuple[int | None, int | None, int | None]:
    """Read optional provider token counters without retaining response content."""
    usage = getattr(completion, "usage", None)

    def _count(name: str) -> int | None:
        value = getattr(usage, name, None)
        return value if isinstance(value, int) and value >= 0 else None

    return _count("prompt_tokens"), _count("completion_tokens"), _count("total_tokens")


def _reasoning_token_count(completion: Any) -> int | None:
    """Read aggregate thinking usage without retaining any reasoning text."""
    usage = getattr(completion, "usage", None)
    details = getattr(usage, "completion_tokens_details", None)
    value = getattr(details, "reasoning_tokens", None)
    return value if isinstance(value, int) and value >= 0 else None


def _initial_response_token_budget(model: str, max_tokens: int | None) -> int | None:
    """Reserve reasoning headroom for Gemini while keeping uncapped calls uncapped."""
    if max_tokens is not None and model.rsplit("/", 1)[-1].startswith("gemini-"):
        return max(max_tokens, GEMINI_MIN_RESPONSE_TOKENS)
    return max_tokens


def _backoff_seconds(
    attempt: int,
    *,
    initial_backoff_seconds: float = DEFAULT_INITIAL_BACKOFF_SECONDS,
    max_backoff_seconds: float = DEFAULT_MAX_BACKOFF_SECONDS,
) -> float:
    """Back off retry attempts to avoid amplifying provider overload."""
    capped = min(max_backoff_seconds, initial_backoff_seconds * (2 ** (attempt - 1)))
    return capped + random.uniform(0, min(0.1, capped / 4))


def _is_retryable_error(error: Exception) -> bool:
    """Return whether another bounded provider attempt can recover the error."""
    if isinstance(error, LLMResponseTruncated):
        return error.retryable
    if isinstance(error, (APIConnectionError, APITimeoutError, ConnectionError, TimeoutError)):
        return True
    status_code = getattr(error, "status_code", None)
    return isinstance(status_code, int) and (status_code == 429 or 500 <= status_code < 600)


def _run_with_retries[_T](
    operation: Callable[[], _T],
    *,
    model_name: str,
    max_attempts: int,
    initial_backoff_seconds: float = DEFAULT_INITIAL_BACKOFF_SECONDS,
    max_backoff_seconds: float = DEFAULT_MAX_BACKOFF_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
    on_attempt: Callable[[int], None] | None = None,
    call_id: str = "unknown",
    phase: str = "unspecified",
    call_kind: str = "normal",
) -> _T:
    """Run ``operation`` under the single shared retry policy."""
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least 1")
    last_error: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            if on_attempt is not None:
                on_attempt(attempt)
            LOGGER.debug(
                "llm_wire_attempt_start call_id=%s model=%s phase=%s call_kind=%s attempt=%d/%d",
                call_id,
                model_name,
                phase,
                call_kind,
                attempt,
                max_attempts,
            )
            return operation()
        except Exception as exc:
            last_error = exc
            if not _is_retryable_error(exc):
                LOGGER.error(
                    "llm_wire_attempt_terminal_failure call_id=%s model=%s phase=%s "
                    "call_kind=%s attempt=%d/%d error=%s retry=false",
                    call_id,
                    model_name,
                    phase,
                    call_kind,
                    attempt,
                    max_attempts,
                    safe_error_summary(exc),
                )
                if getattr(exc, "status_code", None) == 400:
                    raise LLMRequestRejected(
                        f"{model_name} rejected this request: {safe_error_summary(exc)}"
                    ) from exc
                raise
            if attempt == max_attempts:
                LOGGER.error(
                    "llm_wire_attempt_terminal_failure call_id=%s model=%s phase=%s "
                    "call_kind=%s attempt=%d/%d error=%s retry=false",
                    call_id,
                    model_name,
                    phase,
                    call_kind,
                    attempt,
                    max_attempts,
                    safe_error_summary(exc),
                )
                raise LLMProviderError(
                    f"Model request failed after {max_attempts} attempts "
                    f"for {model_name}: {safe_error_summary(exc)}"
                ) from exc
            delay = _backoff_seconds(
                attempt,
                initial_backoff_seconds=initial_backoff_seconds,
                max_backoff_seconds=max_backoff_seconds,
            )
            LOGGER.warning(
                "llm_wire_attempt_failed call_id=%s model=%s phase=%s call_kind=%s "
                "attempt=%d/%d error=%s retry=true retry_in_seconds=%.1f",
                call_id,
                model_name,
                phase,
                call_kind,
                attempt,
                max_attempts,
                safe_error_summary(exc),
                delay,
            )
            sleep(delay)
    assert last_error is not None
    raise LLMProviderError(
        f"Model request failed after {max_attempts} attempts for {model_name}: "
        f"{safe_error_summary(last_error)}"
    ) from last_error


class LLMClient:
    """The one client every runtime caller uses. Bound to the gateway via env."""

    def __init__(
        self,
        *,
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        request_timeout_seconds: float = DEFAULT_REQUEST_TIMEOUT_SECONDS,
        initial_backoff_seconds: float = DEFAULT_INITIAL_BACKOFF_SECONDS,
        max_backoff_seconds: float = DEFAULT_MAX_BACKOFF_SECONDS,
    ):
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        if request_timeout_seconds <= 0:
            raise ValueError("request_timeout_seconds must be positive")
        if initial_backoff_seconds < 0 or max_backoff_seconds < initial_backoff_seconds:
            raise ValueError(
                "backoff settings must be non-negative and capped above the initial delay"
            )
        self._client = create_client(request_timeout_seconds=request_timeout_seconds)
        self._max_attempts = max_attempts
        self._initial_backoff_seconds = initial_backoff_seconds
        self._max_backoff_seconds = max_backoff_seconds
        self._on_attempt: Callable[[str, str, int], None] | None = None

    def set_metrics_callback(self, callback: Callable[[str, str, int], None] | None) -> None:
        """Set an aggregate-only wire-attempt observer for the batch runtime."""
        self._on_attempt = callback

    def chat(
        self,
        messages: list[Message],
        model: str,
        *,
        max_tokens: int | None = None,
        call_kind: Literal["normal", "ballot_repair"] = "normal",
        phase: str = "unspecified",
        response_schema: dict[str, Any] | None = None,
    ) -> str:
        """Return one assistant message string; traced as ``mad.llm.chat`` when enabled."""
        with traced_span(
            "mad.llm.chat",
            **{"mad.model": model, "mad.phase": phase, "mad.call_kind": call_kind},
        ) as span:
            result = self._chat(
                messages,
                model,
                max_tokens=max_tokens,
                call_kind=call_kind,
                phase=phase,
                response_schema=response_schema,
                span=span,
            )
        return result

    def _chat(
        self,
        messages: list[Message],
        model: str,
        *,
        max_tokens: int | None,
        call_kind: str,
        phase: str,
        response_schema: dict[str, Any] | None,
        span: Any,
    ) -> str:
        """Return one assistant message string, with bounded retry + size guard.

        ``response_schema`` is an OpenAI ``json_schema`` body (``name`` plus
        ``schema``). When given it is sent as ``response_format`` so the
        provider constrains the reply; a gateway that ignores the field simply
        returns free text, which every caller must still be able to parse.

        For capped Gemini calls, reserve at least 32,768 combined reasoning and
        output tokens. Token-limit cutoffs are retried with a larger allowance,
        with increases capped at 65,536 tokens and the existing shared attempt
        limit. Replies reported as token-limited are never returned to callers.
        """
        call_id = uuid.uuid4().hex[:12]
        safe_model = _safe_log_value(model, fallback="unknown-model")
        safe_phase = _safe_log_value(phase, fallback="unspecified")
        request_chars = _message_char_count(messages)
        started = time.perf_counter()
        effective_max_tokens = _initial_response_token_budget(model, max_tokens)
        response_metrics: dict[str, int | str | None] = {
            "response_chars": None,
            "prompt_tokens": None,
            "completion_tokens": None,
            "total_tokens": None,
            "reasoning_tokens": None,
            "finish_reason": None,
        }
        LOGGER.debug(
            "llm_logical_call_start call_id=%s model=%s phase=%s call_kind=%s "
            "messages=%d request_chars=%d max_tokens=%s effective_max_tokens=%s max_attempts=%d",
            call_id,
            safe_model,
            safe_phase,
            call_kind,
            len(messages),
            request_chars,
            max_tokens,
            effective_max_tokens,
            self._max_attempts,
        )

        def _operation() -> str:
            nonlocal effective_max_tokens
            request: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "n": 1,
            }
            if effective_max_tokens is not None:
                request["max_tokens"] = effective_max_tokens
            if response_schema is not None:
                request["response_format"] = {
                    "type": "json_schema",
                    "json_schema": response_schema,
                }
            completion = self._client.chat.completions.create(**request)
            choice = completion.choices[0]
            content = choice.message.content or ""
            if len(content) > MAX_MODEL_RESPONSE_CHARS:
                raise LLMResponseTooLarge("Model response exceeded the configured size limit")
            prompt_tokens, completion_tokens, total_tokens = _usage_counts(completion)
            finish_reason = _safe_log_value(
                str(getattr(choice, "finish_reason", None) or "unknown"),
                fallback="unknown",
            )
            reasoning_tokens = _reasoning_token_count(completion)
            response_metrics.update(
                response_chars=len(content),
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                reasoning_tokens=reasoning_tokens,
                finish_reason=finish_reason,
            )
            if finish_reason.lower() in {"length", "max_tokens"}:
                previous_budget = effective_max_tokens
                next_budget = (
                    min(previous_budget * 2, MAX_TRUNCATION_RETRY_TOKENS)
                    if previous_budget is not None
                    else None
                )
                can_increase = (
                    previous_budget is not None
                    and next_budget is not None
                    and next_budget > previous_budget
                )
                if can_increase:
                    effective_max_tokens = next_budget
                LOGGER.warning(
                    "llm_response_truncated call_id=%s model=%s phase=%s call_kind=%s "
                    "finish_reason=%s max_tokens=%s next_max_tokens=%s "
                    "completion_tokens=%s reasoning_tokens=%s response_chars=%d",
                    call_id,
                    safe_model,
                    safe_phase,
                    call_kind,
                    finish_reason,
                    previous_budget,
                    next_budget if can_increase else None,
                    completion_tokens,
                    reasoning_tokens,
                    len(content),
                )
                raise LLMResponseTruncated(
                    f"{safe_model} returned a token-limited response "
                    f"(finish_reason={finish_reason}, max_tokens={previous_budget})",
                    retryable=can_increase,
                )
            return content

        try:
            result = _run_with_retries(
                _operation,
                model_name=safe_model,
                max_attempts=self._max_attempts,
                initial_backoff_seconds=self._initial_backoff_seconds,
                max_backoff_seconds=self._max_backoff_seconds,
                on_attempt=(
                    lambda attempt: (
                        self._on_attempt(model, call_kind, attempt)
                        if self._on_attempt is not None
                        else None
                    )
                ),
                call_id=call_id,
                phase=safe_phase,
                call_kind=call_kind,
            )
        except Exception as exc:
            LOGGER.error(
                "llm_logical_call_end call_id=%s model=%s phase=%s call_kind=%s "
                "outcome=failure logical_duration_seconds=%.3f error=%s",
                call_id,
                safe_model,
                safe_phase,
                call_kind,
                time.perf_counter() - started,
                safe_error_summary(exc),
            )
            raise
        if span is not None:
            span.set_attribute("mad.call_id", call_id)
            for key, value in response_metrics.items():
                if value is not None:
                    span.set_attribute(f"mad.{key}", value)
        LOGGER.debug(
            "llm_logical_call_end call_id=%s model=%s phase=%s call_kind=%s "
            "outcome=success logical_duration_seconds=%.3f response_chars=%s "
            "prompt_tokens=%s completion_tokens=%s total_tokens=%s "
            "reasoning_tokens=%s finish_reason=%s effective_max_tokens=%s",
            call_id,
            safe_model,
            safe_phase,
            call_kind,
            time.perf_counter() - started,
            response_metrics["response_chars"],
            response_metrics["prompt_tokens"],
            response_metrics["completion_tokens"],
            response_metrics["total_tokens"],
            response_metrics["reasoning_tokens"],
            response_metrics["finish_reason"],
            effective_max_tokens,
        )
        return result


__all__ = [
    "LLMClient",
    "LLMProviderError",
    "LLMRequestRejected",
    "LLMResponseTruncated",
    "SupportsChat",
]
