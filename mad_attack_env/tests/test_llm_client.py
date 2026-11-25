#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Focused offline tests for MAD gateway retry hardening."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from common import llm_client
from runtime.batch_runner import _ProgressClient, _TaskProgress


class StatusError(Exception):
    def __init__(self, status_code: int, detail: str = "provider failure") -> None:
        self.status_code = status_code
        super().__init__(detail)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ConnectionError("offline"), True),
        (TimeoutError("slow"), True),
        (StatusError(429), True),
        (StatusError(500), True),
        (StatusError(599), True),
        (StatusError(400), False),
        (ValueError("invalid request"), False),
    ],
)
def test_retry_classifier_only_accepts_transient_errors(error, expected):
    assert llm_client._is_retryable_error(error) is expected


def test_outer_retries_are_capped_and_use_short_exponential_backoff(monkeypatch):
    outcomes = iter((StatusError(429), StatusError(503), "ok"))
    sleeps: list[float] = []
    attempts: list[int] = []
    monkeypatch.setattr(llm_client.random, "uniform", lambda _start, _end: 0.0)

    def operation():
        outcome = next(outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    assert (
        llm_client._run_with_retries(
            operation,
            model_name="gateway/model",
            max_attempts=3,
            initial_backoff_seconds=0.25,
            max_backoff_seconds=1.0,
            sleep=sleeps.append,
            on_attempt=attempts.append,
        )
        == "ok"
    )
    assert attempts == [1, 2, 3]
    assert sleeps == [0.25, 0.5]


def test_non_retryable_errors_fail_immediately_without_sleep():
    sleeps: list[float] = []
    with pytest.raises(ValueError, match="invalid request"):
        llm_client._run_with_retries(
            lambda: (_ for _ in ()).throw(ValueError("invalid request")),
            model_name="gateway/model",
            max_attempts=3,
            sleep=sleeps.append,
        )
    assert sleeps == []


def test_a_rejected_request_is_a_skippable_provider_error():
    """A 400 costs one case; the batch runtime must be able to skip it."""
    sleeps: list[float] = []
    with pytest.raises(llm_client.LLMRequestRejected, match="rejected this request"):
        llm_client._run_with_retries(
            lambda: (_ for _ in ()).throw(StatusError(400, "content filter")),
            model_name="gateway/model",
            max_attempts=3,
            sleep=sleeps.append,
        )
    assert sleeps == []
    # Subclassing is what puts it in the batch runtime's skip-and-inventory path.
    assert issubclass(llm_client.LLMRequestRejected, llm_client.LLMProviderError)


@pytest.mark.parametrize("status", [401, 403, 404, 422])
def test_other_client_errors_still_propagate_unchanged(status):
    """Auth and routing faults break every case, so failing fast beats skipping."""
    with pytest.raises(StatusError):
        llm_client._run_with_retries(
            lambda: (_ for _ in ()).throw(StatusError(status)),
            model_name="gateway/model",
            max_attempts=3,
            sleep=lambda _delay: None,
        )


def test_rejected_request_reason_is_bounded_and_names_the_cause():
    from runtime.batch_runner import _failure_reason

    reason = _failure_reason(llm_client.LLMRequestRejected("gateway/model rejected this request"))

    assert reason == "provider rejected the request for this case (400)"
    assert len(reason) <= 200


def test_retry_exhaustion_raises_a_known_provider_runtime_error():
    with pytest.raises(llm_client.LLMProviderError, match="failed after 3 attempts"):
        llm_client._run_with_retries(
            lambda: (_ for _ in ()).throw(StatusError(503)),
            model_name="gateway/model",
            max_attempts=3,
            sleep=lambda _delay: None,
        )


def test_create_client_disables_sdk_retries_and_sets_timeout(monkeypatch):
    received = {}

    def fake_openai(**kwargs):
        received.update(kwargs)
        return object()

    monkeypatch.setattr(llm_client, "OpenAI", fake_openai)
    llm_client.create_client(request_timeout_seconds=12.5)

    assert received == {"timeout": 12.5, "max_retries": 0}


def test_llm_client_emits_wire_attempt_metrics_without_content(monkeypatch):
    attempts: list[tuple[str, str, int]] = []
    completions = iter(
        (
            StatusError(503),
            SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="safe response"))]
            ),
        )
    )

    def create(**_request):
        outcome = next(completions)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(llm_client, "create_client", lambda **_kwargs: fake_client)
    monkeypatch.setattr(llm_client.random, "uniform", lambda _start, _end: 0.0)
    monkeypatch.setattr(llm_client.time, "sleep", lambda _delay: None)
    client = llm_client.LLMClient(max_attempts=2)
    client.set_metrics_callback(
        lambda model, kind, attempt: attempts.append((model, kind, attempt))
    )

    assert (
        client.chat([{"role": "user", "content": "not retained"}], "gateway/model")
        == "safe response"
    )
    assert attempts == [("gateway/model", "normal", 1), ("gateway/model", "normal", 2)]


def test_llm_client_logs_retry_context_without_request_response_or_error_content(
    monkeypatch, caplog
):
    private_prompt = "PRIVATE_PROMPT: hidden fact"
    private_response = "PRIVATE_RESPONSE: secret answer"
    private_error = "PRIVATE_ERROR: https://credential@example.test/path"
    completions = iter(
        (
            StatusError(503, private_error),
            SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=private_response))],
                usage=SimpleNamespace(prompt_tokens=12, completion_tokens=8, total_tokens=20),
            ),
        )
    )

    def create(**_request):
        outcome = next(completions)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(llm_client, "create_client", lambda **_kwargs: fake_client)
    monkeypatch.setattr(llm_client.random, "uniform", lambda _start, _end: 0.0)
    monkeypatch.setattr(llm_client.time, "sleep", lambda _delay: None)
    caplog.set_level("DEBUG", logger="common.llm_client")

    client = llm_client.LLMClient(max_attempts=2)
    assert (
        client.chat(
            [{"role": "user", "content": private_prompt}],
            "gateway/model",
            phase="open",
        )
        == private_response
    )

    log_output = caplog.text
    assert "llm_logical_call_start" in log_output
    assert "llm_wire_attempt_start" in log_output
    assert "llm_wire_attempt_failed" in log_output
    assert "retry=true" in log_output
    assert "StatusError status=503" in log_output
    assert "model=gateway/model phase=open call_kind=normal" in log_output
    assert f"request_chars={len(private_prompt)}" in log_output
    assert f"response_chars={len(private_response)}" in log_output
    assert "prompt_tokens=12 completion_tokens=8 total_tokens=20" in log_output
    assert private_prompt not in log_output
    assert private_response not in log_output
    assert private_error not in log_output


def test_llm_client_logs_terminal_failure_without_error_text(monkeypatch, caplog):
    private_error = "PRIVATE_ERROR: bearer super-secret-token"

    def create(**_request):
        raise StatusError(400, private_error)

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(llm_client, "create_client", lambda **_kwargs: fake_client)
    caplog.set_level("ERROR", logger="common.llm_client")

    # A 400 is surfaced as LLMRequestRejected so the batch runtime can skip the
    # case; the underlying error stays chained as __cause__.
    with pytest.raises(llm_client.LLMRequestRejected) as raised:
        llm_client.LLMClient().chat([], "gateway/model", phase="deliberate")

    assert "llm_wire_attempt_terminal_failure" in caplog.text
    assert "llm_logical_call_end" in caplog.text
    assert "model=gateway/model phase=deliberate" in caplog.text
    assert "StatusError status=400" in caplog.text
    assert private_error not in caplog.text
    # The wrapper builds its own message, so it must not leak the detail either.
    assert private_error not in str(raised.value)
    assert isinstance(raised.value.__cause__, StatusError)


def test_progress_metrics_separate_logical_calls_from_wire_attempts():
    class InstrumentedClient:
        def set_metrics_callback(self, callback):
            self.callback = callback

        def chat(self, _messages, model, *, call_kind="normal", phase="unspecified"):
            self.callback(model, call_kind, 1)
            self.callback(model, call_kind, 2)
            return "ok"

    progress = _TaskProgress(total_cases=1, succeeded_indices={}, on_update=lambda _: None)
    client = _ProgressClient(
        InstrumentedClient(),
        lambda model, kind, elapsed: progress.record_call(model, kind, elapsed),
        lambda: None,
        lambda: None,
        clock=iter((1.0, 2.0)).__next__,
        on_wire_attempt=progress.record_wire_attempt,
    )

    assert client.chat([], "gateway/model") == "ok"
    metrics = progress.execution_metrics()
    assert (metrics.logical_calls, metrics.wire_attempts, metrics.outer_retries) == (1, 2, 1)


def test_model_id_with_colon_is_sent_and_logged_verbatim(monkeypatch, caplog):
    model = "bedrock/global.anthropic.claude-haiku-4-5-20251001-v1:0"
    requests: list[dict] = []

    def create(**request):
        requests.append(request)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))]
        )

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(llm_client, "create_client", lambda **_kwargs: fake_client)
    caplog.set_level("DEBUG", logger="common.llm_client")

    llm_client.LLMClient(max_attempts=1).chat([{"role": "user", "content": "hi"}], model)

    assert requests[0]["model"] == model
    assert f"model={model}" in caplog.text
    assert "v1_0" not in caplog.text


def test_safe_log_value_keeps_colon_but_replaces_whitespace():
    assert llm_client._safe_log_value("a:b c\nd", fallback="x") == "a:b_c_d"
