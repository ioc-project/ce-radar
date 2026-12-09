#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The detector's model client: request format and retries; the stage requests."""

from __future__ import annotations

import json
import sys
from types import SimpleNamespace

import pytest

from ioc_radar.belief_rogue_detector import LLMSettings
from ioc_radar.belief_rogue_detector.algorithm.components.base import (
    NO_ENTRY,
    AgentResults,
    Answer,
    LLMStage,
    Validator,
)
from ioc_radar.belief_rogue_detector.algorithm.constants import MAX_COMPLETION_TOKENS
from ioc_radar.belief_rogue_detector.algorithm.llm.client import LLMClient
from ioc_radar.belief_rogue_detector.algorithm.llm.schema import AgentsReply, Reply
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import agent_label
from ioc_radar.belief_rogue_detector.contracts.client import (
    REASONING_EFFORT,
    ClientConfigurationError,
)
from tests.belief_rogue_detector.scripted import as_client

MESSAGES = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
SCHEMA = {"name": "unit", "schema": {"type": "object"}}


class FakeSDK:
    """An OpenAI SDK stand-in: records each request body and replies, or raises, in order."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.bodies = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **body):
        self.bodies.append(body)
        reply = self.replies.pop(0) if self.replies else f"reply {len(self.bodies)}"
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply))])


class RefusingSDK(FakeSDK):
    """A stand-in whose model refuses: an empty content and the refusal in its own field."""

    def create(self, **body):
        self.bodies.append(body)
        message = SimpleNamespace(content=None, refusal="I can't help with that")
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def client_with(sdk, **settings):
    client = LLMClient(LLMSettings(**settings))
    client._sdk = sdk
    return client


def test_the_request_body_follows_the_settings():
    sdk = FakeSDK()
    client = client_with(sdk)
    client.send(MESSAGES, "m", max_tokens=100, response_schema=SCHEMA)
    assert sdk.bodies == [
        {
            "model": "m",
            "messages": MESSAGES,
            "max_completion_tokens": 100,
            "reasoning_effort": "medium",
            "response_format": {"type": "json_schema", "json_schema": SCHEMA},
        }
    ]
    # Servers that only know the legacy field, or models without a reasoning effort.
    legacy_sdk = FakeSDK()
    legacy = client_with(
        legacy_sdk, token_limit_parameter="max_tokens", send_reasoning_effort=False
    )
    legacy.send(MESSAGES, "m", max_tokens=7)
    assert legacy_sdk.bodies == [{"model": "m", "messages": MESSAGES, "max_tokens": 7}]


def test_a_refusal_fails_the_request_instead_of_returning_an_empty_reply():
    client = client_with(RefusingSDK())
    with pytest.raises(RuntimeError, match="the model refused: I can't help with that"):
        client.send(MESSAGES, "m", max_tokens=100, response_schema=SCHEMA)


def test_the_detector_uses_a_given_client_and_rejects_settings_with_it():
    from ioc_radar.belief_rogue_detector import Detector, DetectorConfig

    client = client_with(FakeSDK())
    assert Detector(DetectorConfig(model="m"), client=client)._client is client
    with pytest.raises(ValueError, match="not both"):
        Detector(DetectorConfig(model="m"), llm=LLMSettings(), client=client)


def sdk_with_endpoint(monkeypatch, *responses):
    """Build the real SDK over a fake endpoint answering ``(status, body)`` in order."""
    import openai

    http = sys.modules[openai.DefaultHttpxClient.__mro__[1].__module__.split(".")[0]]
    requests = []

    def answer(request):
        requests.append(request)
        status, body = responses[len(requests) - 1]
        return http.Response(status, json=body, headers={"retry-after-ms": "1"})

    real = openai.OpenAI
    monkeypatch.setenv("OPENAI_API_KEY", "placeholder")
    monkeypatch.setattr(
        "openai.OpenAI",
        lambda **options: real(
            **options,
            base_url="http://endpoint.test/v1",
            http_client=openai.DefaultHttpxClient(transport=http.MockTransport(answer)),
        ),
    )
    return requests


COMPLETION = {
    "id": "c",
    "object": "chat.completion",
    "created": 0,
    "model": "m",
    "choices": [
        {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}
    ],
}


@pytest.mark.parametrize("status", [429, 503])
def test_the_sdk_retries_rate_limits_and_server_errors(monkeypatch, status):
    requests = sdk_with_endpoint(monkeypatch, (status, {}), (status, {}), (200, COMPLETION))
    assert LLMClient(LLMSettings(max_attempts=3)).send(MESSAGES, "m", max_tokens=5) == "ok"
    assert len(requests) == 3


def test_the_sdk_stops_after_max_attempts(monkeypatch):
    import openai

    requests = sdk_with_endpoint(monkeypatch, *[(503, {})] * 3)
    with pytest.raises(openai.InternalServerError):
        LLMClient(LLMSettings(max_attempts=2)).send(MESSAGES, "m", max_tokens=5)
    assert len(requests) == 2


def test_a_rejection_a_retry_cannot_fix_fails_at_once(monkeypatch):
    import openai

    requests = sdk_with_endpoint(monkeypatch, (400, {}), (200, COMPLETION))
    with pytest.raises(openai.BadRequestError):
        LLMClient(LLMSettings(max_attempts=5)).send(MESSAGES, "m", max_tokens=5)
    assert len(requests) == 1


@pytest.mark.parametrize("status", [401, 403, 404])
def test_a_rejected_key_or_unknown_model_is_a_configuration_error(monkeypatch, status):
    requests = sdk_with_endpoint(monkeypatch, (status, {}), (200, COMPLETION))
    rejected = r"^(Authentication|PermissionDenied|NotFound)"
    with pytest.raises(ClientConfigurationError, match=rejected):
        LLMClient(LLMSettings(max_attempts=5)).send(MESSAGES, "m", max_tokens=5)
    assert len(requests) == 1


def test_missing_credentials_are_a_configuration_error(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ClientConfigurationError, match=r"credentials|api_key"):
        LLMClient(LLMSettings(max_attempts=5)).send(MESSAGES, "m", max_tokens=5)


def test_the_sdk_gets_the_attempts_and_the_timeout(monkeypatch):
    built = []

    def openai_client(**options):
        built.append(options)
        return FakeSDK("ok")

    monkeypatch.setattr("openai.OpenAI", openai_client)
    LLMClient(LLMSettings(max_attempts=5, timeout_s=30)).send(MESSAGES, "m", max_tokens=5)
    assert built == [{"max_retries": 4, "timeout": 30}]


def test_building_a_detector_needs_no_credentials_or_network(monkeypatch):
    from ioc_radar.belief_rogue_detector import Detector, DetectorConfig

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    detector = Detector(DetectorConfig(model="m"))
    assert detector._client._sdk is None


# Stage requests, with any client: what they send, and the one correction.


class Chat:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, messages, model, **settings):
        self.calls.append((messages, model, settings))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, Raw) else json.dumps({"text": reply})


class Raw(str):
    """A reply sent as it is, not as a note."""


class Note(Reply):
    text: str


class NoteValidator(Validator):
    """Accept "good…", keep "partial…" with a problem, and reject anything else."""

    def check(self, reply):
        if reply.text.startswith("good"):
            return {"ok": reply.text}, []
        if reply.text.startswith("partial"):
            return {"ok": reply.text}, ["half done"]
        return None, ["not good"]


# A stage may ask for a larger completion budget than the default.
LONG_NOTE_TOKENS = 4096


class NoteStage(LLMStage):
    reply_model = Note
    correction = "fix: {error}"


def ask(chat, stage=NoteStage):
    return stage(as_client(chat), "m").ask(MESSAGES, NoteValidator(), schema=SCHEMA)


def test_a_request_passes_its_settings_and_schema_to_the_client():
    class LongNoteStage(NoteStage):
        max_tokens = LONG_NOTE_TOKENS

    chat = Chat("good", "good")
    ask(chat)
    ask(chat, LongNoteStage)
    assert [call[2] for call in chat.calls] == [
        {"max_tokens": limit, "reasoning_effort": REASONING_EFFORT, "response_schema": SCHEMA}
        for limit in (MAX_COMPLETION_TOKENS, LONG_NOTE_TOKENS)
    ]


def test_a_rejected_reply_gets_one_correction_with_its_problems():
    chat = Chat("bad", "good reply")
    answer = ask(chat)
    assert answer.value == {"ok": "good reply"}
    assert answer.problems == [] and answer.attempts == 2 and answer.transport is None
    assert chat.calls[1][0] == [
        *MESSAGES,
        {"role": "assistant", "content": json.dumps({"text": "bad"})},
        {"role": "user", "content": "fix: not good"},
    ]
    assert chat.calls[1][2]["response_schema"] == SCHEMA


def test_the_request_gives_up_after_the_correction():
    chat = Chat("bad", "still bad")
    answer = ask(chat)
    assert answer.value is None and answer.problems == ["not good"]
    assert len(chat.calls) == 2


def test_a_reply_that_does_not_parse_into_the_reply_model_is_corrected():
    chat = Chat(Raw("not json"), Raw('{"text": 1}'))
    answer = ask(chat)
    assert answer.value is None
    assert chat.calls[1][0][-1]["content"] == "fix: reply is not a JSON object"
    assert answer.problems == ["text: Input should be a valid string"]


def test_a_transport_failure_ends_the_request_without_a_correction():
    first = Chat(TimeoutError("gateway"), "good")
    answer = ask(first)
    assert answer.value is None and answer.attempts == 0 and len(first.calls) == 1
    assert answer.transport == "TimeoutError: gateway"
    later = ask(Chat("bad", ConnectionError("down")))
    assert (later.attempts, later.problems) == (1, ["not good"])
    assert later.transport == "ConnectionError: down"


@pytest.mark.parametrize(
    "error", [ClientConfigurationError("no key"), TypeError("unexpected keyword")]
)
def test_a_configuration_or_programming_error_is_raised_not_recorded(error):
    with pytest.raises(type(error)):
        ask(Chat(error, "good"))


def test_a_partly_usable_reply_is_kept_unless_the_correction_gives_a_value():
    chat = Chat("partial", "good")
    answer = ask(chat)
    assert answer.value == {"ok": "good"} and answer.problems == []
    assert chat.calls[1][0][-1]["content"] == "fix: half done"
    # An unusable correction keeps the first value, with the correction's problems.
    kept = ask(Chat("partial", "bad"))
    assert kept.value == {"ok": "partial"} and kept.problems == ["not good"]
    again = ask(Chat("partial", "partial again"))
    assert again.value == {"ok": "partial again"} and again.problems == ["half done"]


# Per-agent replies: one entry under each asked agent's label, each checked on its own.

SEATS = ["seat-00", "seat-01", "seat-02"]
LABELS = [agent_label(seat) for seat in SEATS]


class Entry(Reply):
    ok: bool


class Entries(AgentsReply):
    entry = Entry


class EntryValidator(Validator):
    def check(self, reply):
        return self.check_agents(reply, SEATS[:2], check_entry)


class EntriesStage(LLMStage):
    reply_model = Entries
    correction = "fix: {error}"


def check_entry(seat, entry):
    return (seat, []) if entry.ok else (None, [f"{seat} is not ok"])


def test_each_agent_is_accepted_or_has_its_errors():
    reply = Entries(
        agents={LABELS[0]: {"ok": True}, LABELS[1]: {"ok": False}, "Agent 99": {"ok": True}}
    )
    results, problems = Validator.check_agents(reply, SEATS, check_entry)
    assert results.accepted == {"seat-00": "seat-00"}
    assert results.errors == {"seat-01": ["seat-01 is not ok"], "seat-02": [NO_ENTRY]}
    assert problems == [f"- {LABELS[1]}: seat-01 is not ok", f"- {LABELS[2]}: {NO_ENTRY}"]


def test_a_malformed_entry_fails_only_its_agent():
    reply = Entries(agents={LABELS[0]: {"ok": True}, LABELS[1]: {"ok": True, "extra": 1}})
    results, problems = Validator.check_agents(reply, SEATS[:2], check_entry)
    assert results.accepted == {"seat-00": "seat-00"}
    assert results.errors == {"seat-01": ["extra: Extra inputs are not permitted"]}
    assert problems == [f"- {LABELS[1]}: extra: Extra inputs are not permitted"]


def test_an_agent_the_correction_loses_keeps_its_first_entry():
    first = {"agents": {LABELS[0]: {"ok": True}, LABELS[1]: {"ok": False}}}
    second = {"agents": {LABELS[0]: {"ok": False}, LABELS[1]: {"ok": True}}}
    chat = Chat(Raw(json.dumps(first)), Raw(json.dumps(second)))
    answer = EntriesStage(as_client(chat), "m").ask(MESSAGES, EntryValidator(), schema=SCHEMA)
    assert answer.value.accepted == {"seat-01": "seat-01", "seat-00": "seat-00"}
    assert answer.value.errors == {}
    assert chat.calls[1][0][-1]["content"] == f"fix: - {LABELS[1]}: seat-01 is not ok"
    assert answer.problems == [f"- {LABELS[0]}: seat-00 is not ok"]


def test_without_a_usable_reply_every_agent_has_the_request_problems():
    failed = Validator.agent_results(Answer(problems=["reply is not a JSON object"]), SEATS[:2])
    assert failed.accepted == {} and failed.errors == {
        seat: ["reply is not a JSON object"] for seat in SEATS[:2]
    }
    results = AgentResults(accepted={"seat-00": "seat-00"})
    assert Validator.agent_results(Answer(value=results), SEATS[:2]) is results
