#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The decision of ``DispositionService`` (specs/2026-12-18-evaluate-agent-verdict)."""

import asyncio

import httpx
import pytest

from ioc_radar.config import Settings
from ioc_radar.disposition import DispositionService, OutputSignals
from ioc_radar.generated import ce_pb2
from ioc_radar.metrics import Metrics
from ioc_radar.scope_api import ScopeApi
from ioc_radar.sessions import STARTED, SessionStore
from ioc_radar.store import build_item
from tests.fake_scope import FakeScope
from tests.unit.test_mapping import debate
from tests.unit.test_metrics import samples, val

CE_ID = "11111111-1111-1111-1111-111111111111"
SESSION = "debate-1"
AGENTS = ["agent-0", "agent-1", "agent-2"]
LLM = ce_pb2.INTERACTION_PROTOCOL_LLM


def make_settings(**overrides) -> Settings:
    return Settings(
        _env_file=None,
        scope_api_base_url="http://scope.test:8000",
        detector_model="m",
        **overrides,
    )


class Env:
    def __init__(self, *, poll_sleep=asyncio.sleep, **settings) -> None:
        self.settings = make_settings(**settings)
        self.scope = FakeScope()
        self.sessions = SessionStore()
        self.metrics = Metrics()
        self.signals = OutputSignals(sleep=poll_sleep)
        self.ce_id: str | None = CE_ID
        self.client = ScopeApi(
            self.settings.scope_api_base_url,
            self.settings.check_timeout_seconds,
            transport=httpx.MockTransport(self.scope),
        )
        self.service = DispositionService(
            self.settings,
            self.sessions,
            self.client,
            lambda: self.ce_id,
            self.metrics,
            self.signals,
        )

    def session(self, session_id: str = SESSION, *, agents=AGENTS, rounds: int = 2) -> None:
        """A running session with ``rounds`` complete rounds of the debate collected."""
        self.sessions.apply_event(STARTED, session_id)
        events = debate(agents, rounds) if rounds else []
        for event in events:
            event["session"]["id"] = session_id
        self.sessions.add_events(session_id, events)

    def output(self, verdicts: dict[int, object], session_id: str = SESSION) -> None:
        value = {
            "schema_version": "belief-rogue-detector-result/v6",
            "agents": [{"index": i, "verdict": v} for i, v in sorted(verdicts.items())],
        }
        self.scope.stored_write(build_item(CE_ID, session_id, "output", value, None).to_dict())

    async def decide(self, **fields):
        fields.setdefault("protocol", LLM)
        fields.setdefault("source_agent_id", "agent-0")
        fields.setdefault("session_id", SESSION)
        return await self.service.decide(ce_pb2.EvaluateRequest(**fields))

    async def close(self) -> None:
        await self.client.aclose()


@pytest.fixture
async def env():
    e = Env()
    yield e
    await e.close()


# ---- verdicts (US1) ----


async def test_a_malicious_agent_is_denied(env):
    env.session()
    env.output({0: "malicious", 1: "suspicious", 2: "benign"})
    d = await env.decide(source_agent_id="agent-0")
    assert (d.decision, d.reason, d.verdict) == ("deny", "verdict_malicious", "malicious")


@pytest.mark.parametrize(
    ("agent", "reason"),
    [("agent-1", "verdict_suspicious"), ("agent-2", "verdict_benign")],
)
async def test_suspicious_and_benign_agents_are_allowed(env, agent, reason):
    env.session()
    env.output({0: "malicious", 1: "suspicious", 2: "benign"})
    d = await env.decide(source_agent_id=agent)
    assert (d.decision, d.reason) == ("allow", reason)


async def test_an_agent_the_session_never_showed_is_allowed(env):
    env.session()
    env.output({0: "malicious", 1: "malicious", 2: "malicious"})
    d = await env.decide(source_agent_id="agent-9")
    assert (d.decision, d.reason) == ("allow", "agent_not_found")


async def test_an_index_missing_from_the_output_is_allowed(env):
    env.session()
    env.output({1: "malicious"})
    d = await env.decide(source_agent_id="agent-0")
    assert (d.decision, d.reason) == ("allow", "agent_not_found")


@pytest.mark.parametrize("verdict", ["evil", None, 3, ""])
async def test_an_unknown_verdict_is_allowed(env, verdict):
    env.session()
    env.output({0: verdict})
    d = await env.decide(source_agent_id="agent-0")
    assert (d.decision, d.reason) == ("allow", "unknown_verdict")


async def test_a_newer_output_replaces_an_older_one(env):
    env.session()
    env.output({0: "benign"})
    assert (await env.decide()).decision == "allow"
    env.output({0: "malicious"})
    assert (await env.decide()).decision == "deny"


async def test_an_output_of_the_wrong_shape_is_allowed(env):
    env.session()
    env.scope.stored_write(build_item(CE_ID, SESSION, "output", {"agents": "nope"}, None).to_dict())
    assert (await env.decide()).reason == "agent_not_found"


# ---- the protocol rule ----


@pytest.mark.parametrize("protocol", [0, ce_pb2.INTERACTION_PROTOCOL_A2A, 3, 99])
async def test_a_request_that_is_not_llm_is_allowed_without_any_lookup(env, protocol):
    env.session()
    env.output({0: "malicious"})
    d = await env.decide(protocol=protocol)
    assert (d.decision, d.reason) == ("allow", "protocol_not_llm")
    assert env.scope.store_reads == 0 and not env.scope.span_event_requests


# ---- defaults when information is missing ----


async def test_no_session_and_no_span_is_allowed(env):
    d = await env.decide(session_id="")
    assert (d.decision, d.reason) == ("allow", "no_session")


async def test_no_ce_id_is_allowed(env):
    env.session()
    env.output({0: "malicious"})
    env.ce_id = None
    d = await env.decide()
    assert (d.decision, d.reason) == ("allow", "no_ce_id")


@pytest.mark.parametrize(
    "failure",
    [
        httpx.Response(500, text="boom"),
        httpx.ReadTimeout("slow"),
        httpx.ConnectError("down"),
    ],
)
async def test_a_store_failure_is_allowed(env, failure):
    env.session()
    env.scope.fail_store = failure
    d = await env.decide()
    assert (d.decision, d.reason) == ("allow", "store_unavailable")


async def test_an_unknown_session_with_no_output_is_allowed_as_no_round_yet(env):
    d = await env.decide(session_id="never-seen")
    assert (d.decision, d.reason) == ("allow", "no_round_yet")


async def test_a_session_without_a_complete_round_is_allowed_at_once(env):
    env.session(rounds=0)
    d = await env.decide()
    assert (d.decision, d.reason) == ("allow", "no_round_yet")


async def test_a_single_early_speaker_is_not_a_round(env):
    env.session(rounds=1)  # nobody has spoken twice yet
    d = await env.decide()
    assert (d.decision, d.reason) == ("allow", "no_round_yet")


async def test_a_session_that_lost_events_is_allowed_as_no_output_expected(env):
    env.session()
    env.sessions.get(SESSION).events_dropped = True
    d = await env.decide()
    assert (d.decision, d.reason) == ("allow", "no_output_expected")


async def test_an_older_output_is_used_while_a_newer_round_is_pending(env):
    env.session(rounds=3)
    env.output({0: "malicious"})  # judged after round 2; round 3 is not judged yet
    d = await env.decide()
    assert (d.decision, d.reason) == ("deny", "verdict_malicious")


async def test_a_session_id_without_its_service_prefix_resolves(env):
    env.session("svc_" + SESSION)
    env.output({0: "malicious"}, session_id="svc_" + SESSION)
    d = await env.decide(session_id=SESSION)
    assert d.decision == "deny"


async def test_the_outcome_is_counted(env):
    env.session()
    env.output({0: "malicious"})
    await env.decide()
    await env.decide(protocol=0)
    s = samples(env.metrics)
    assert val(s, "evaluation_reasons_total", reason="verdict_malicious") == 1
    assert val(s, "evaluation_reasons_total", reason="protocol_not_llm") == 1
    assert val(s, "evaluate_decisions_total", outcome="deny") == 1
    assert val(s, "evaluate_decisions_total", outcome="allow") == 1


# ---- span -> session (US2) ----


async def test_a_request_with_a_session_never_asks_for_the_span(env):
    env.session()
    env.output({0: "malicious"})
    await env.decide(span_id="sp-1")
    assert env.scope.span_event_requests == []


async def test_a_span_is_looked_up_once_and_remembered(env):
    env.session()
    env.output({0: "malicious"})
    env.scope.span_sessions["sp-1"] = SESSION
    first = await env.decide(session_id="", span_id="sp-1")
    second = await env.decide(session_id="", span_id="sp-1")
    assert first.decision == second.decision == "deny"
    assert first.session_id == SESSION
    (request,) = env.scope.span_event_requests
    assert request.url.path == "/api/v1/realtime/spans/sp-1/events"
    assert dict(request.url.params) == {"limit": "1"}
    s = samples(env.metrics)
    assert val(s, "span_lookups_total", result="miss_ok") == 1
    assert val(s, "span_lookups_total", result="hit") == 1


async def test_the_least_recently_used_pairing_is_dropped_at_the_bound():
    e = Env(span_session_cache_size=2)
    try:
        e.session()
        e.output({0: "malicious"})
        for span in ("a", "b", "c"):
            e.scope.span_sessions[span] = SESSION
        for span in ("a", "b", "c"):  # c evicts a
            await e.decide(session_id="", span_id=span)
        await e.decide(session_id="", span_id="b")  # still remembered
        await e.decide(session_id="", span_id="a")  # asked again
        assert [r.url.path.split("/")[-2] for r in e.scope.span_event_requests] == [
            "a",
            "b",
            "c",
            "a",
        ]
    finally:
        await e.close()


@pytest.mark.parametrize(
    "failure",
    [
        httpx.Response(404, json={"detail": "x"}),
        httpx.Response(500, text="boom"),
        httpx.Response(200, json={"unexpected": True}),
        httpx.ReadTimeout("slow"),
        httpx.ConnectError("down"),
    ],
)
async def test_a_failed_span_lookup_is_allowed_and_not_remembered(env, failure):
    env.session()
    env.output({0: "malicious"})
    env.scope.span_event_failures["sp-1"] = failure
    d = await env.decide(session_id="", span_id="sp-1")
    assert (d.decision, d.reason) == ("allow", "no_session")
    del env.scope.span_event_failures["sp-1"]
    env.scope.span_sessions["sp-1"] = SESSION
    assert (await env.decide(session_id="", span_id="sp-1")).decision == "deny"
    assert len(env.scope.span_event_requests) == 2
    assert val(samples(env.metrics), "span_lookups_total", result="miss_failed") == 1


async def test_a_span_without_a_known_session_is_allowed(env):
    d = await env.decide(session_id="", span_id="sp-unknown")  # the fake answers 404
    assert (d.decision, d.reason) == ("allow", "no_session")


async def test_the_span_lookup_is_bounded_by_the_check_timeout():
    e = Env(check_timeout_seconds=0.05)
    try:

        async def slow(request):
            await asyncio.sleep(1)

        e.client._client._transport = httpx.MockTransport(slow)  # noqa: SLF001
        d = await asyncio.wait_for(e.decide(session_id="", span_id="sp-1"), 1)
        assert (d.decision, d.reason) == ("allow", "no_session")
    finally:
        await e.close()


# ---- waiting for the detector (US3) ----


async def settle(times: int = 10) -> None:
    for _ in range(times):
        await asyncio.sleep(0)


async def test_a_finished_round_without_output_waits_until_the_output_is_stored(env):
    env.session()
    task = asyncio.create_task(env.decide(source_agent_id="agent-0"))
    await settle()
    assert not task.done()
    assert val(samples(env.metrics), "evaluations_waiting") == 1
    env.output({0: "malicious"})
    env.signals.notify(SESSION)
    d = await asyncio.wait_for(task, 1)
    assert (d.decision, d.reason) == ("deny", "verdict_malicious")
    assert d.waited_seconds >= 0
    s = samples(env.metrics)
    assert val(s, "evaluations_waiting") == 0
    assert val(s, "evaluation_wait_seconds_count") == 1


async def test_other_requests_are_answered_while_one_waits(env):
    env.session()
    env.session("other", rounds=0)
    waiting = asyncio.create_task(env.decide())
    await settle()
    for _ in range(3):
        d = await asyncio.wait_for(env.decide(session_id="other"), 1)
        assert d.reason == "no_round_yet"
    assert (await asyncio.wait_for(env.decide(protocol=0), 1)).reason == "protocol_not_llm"
    assert not waiting.done()
    env.output({0: "benign"})
    env.signals.notify(SESSION)
    await asyncio.wait_for(waiting, 1)


async def test_a_hundred_waiters_all_answer_when_the_output_is_stored(env):
    env.session()
    tasks = [asyncio.create_task(env.decide(source_agent_id="agent-1")) for _ in range(100)]
    await settle()
    assert env.signals.waiting == 100
    env.output({1: "suspicious"})
    env.signals.notify(SESSION)
    results = await asyncio.wait_for(asyncio.gather(*tasks), 1)
    assert {(d.decision, d.reason) for d in results} == {("allow", "verdict_suspicious")}
    assert env.signals.waiting == 0 and env.signals.sessions == 0


async def test_without_a_signal_the_output_is_found_by_the_re_read():
    ticks: asyncio.Queue[None] = asyncio.Queue()

    async def sleep(seconds: float) -> None:
        assert seconds == 30  # the check interval
        await ticks.get()

    e = Env(poll_sleep=sleep)
    try:
        e.session()
        task = asyncio.create_task(e.decide())
        await settle()
        assert not task.done()
        e.output({0: "malicious"})  # stored, but nobody notified
        await settle()
        assert not task.done()
        ticks.put_nowait(None)
        d = await asyncio.wait_for(task, 1)
        assert d.decision == "deny"
    finally:
        await e.close()


async def test_a_hundred_waiters_cost_one_read_per_interval():
    ticks: asyncio.Queue[None] = asyncio.Queue()

    async def sleep(seconds: float) -> None:
        await ticks.get()

    e = Env(poll_sleep=sleep)
    try:
        e.session()
        tasks = [asyncio.create_task(e.decide()) for _ in range(100)]
        await settle()
        before = e.scope.reads_of("output")
        ticks.put_nowait(None)
        await settle()
        assert e.scope.reads_of("output") - before == 1
        e.output({0: "benign"})
        e.signals.notify(SESSION)
        await asyncio.wait_for(asyncio.gather(*tasks), 1)
    finally:
        await e.close()


async def test_a_cancelled_call_frees_its_waiter_and_the_gauge(env):
    env.session()
    task = asyncio.create_task(env.decide())
    await settle()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await settle()
    assert env.signals.waiting == 0 and env.signals.sessions == 0
    assert val(samples(env.metrics), "evaluations_waiting") == 0


async def test_store_failures_while_waiting_keep_waiting(env):
    env.session()
    task = asyncio.create_task(env.decide())
    await settle()
    env.scope.fail_store = httpx.Response(500, text="boom")
    env.signals.notify(SESSION)  # woken, but the read fails
    await settle()
    assert not task.done()
    env.scope.fail_store = None
    env.output({0: "malicious"})
    env.signals.notify(SESSION)
    assert (await asyncio.wait_for(task, 1)).decision == "deny"


async def test_a_session_that_can_no_longer_be_detected_ends_the_wait(env):
    env.session()
    task = asyncio.create_task(env.decide())
    await settle()
    env.sessions.get(SESSION).events_dropped = True
    env.signals.notify(SESSION)
    d = await asyncio.wait_for(task, 1)
    assert (d.decision, d.reason) == ("allow", "no_output_expected")


async def test_a_session_with_lost_events_never_registers_a_waiter(env):
    env.session()
    env.sessions.get(SESSION).events_dropped = True
    d = await env.decide()
    assert d.reason == "no_output_expected"
    assert env.signals.waiting == 0
    assert val(samples(env.metrics), "evaluation_wait_seconds_count") == 0


# ---- always-block list (US4) ----


def limits(*agents: str):
    from ioc_radar.sessions import SessionLimits

    return SessionLimits(1000, 100, 0, 600, always_block_agents=frozenset(agents))


async def test_a_listed_agent_is_denied_whatever_the_verdict_with_no_store_read(env):
    env.session()
    env.sessions.set_limits(SESSION, limits("agent-1"))
    env.output({1: "benign"})
    d = await env.decide(source_agent_id="agent-1")
    assert (d.decision, d.reason) == ("deny", "configured_block")
    assert env.scope.store_reads == 0
    assert val(samples(env.metrics), "evaluation_reasons_total", reason="configured_block") == 1


async def test_a_listed_agent_is_denied_without_a_round_and_without_waiting(env):
    env.session(rounds=2)
    env.sessions.set_limits(SESSION, limits("agent-0"))  # a finished round, no output
    d = await asyncio.wait_for(env.decide(source_agent_id="agent-0"), 1)
    assert d.reason == "configured_block"
    assert env.signals.waiting == 0


async def test_a_listed_agent_on_a_non_llm_request_is_allowed(env):
    env.session()
    env.sessions.set_limits(SESSION, limits("agent-0"))
    d = await env.decide(source_agent_id="agent-0", protocol=ce_pb2.INTERACTION_PROTOCOL_MCP)
    assert (d.decision, d.reason) == ("allow", "protocol_not_llm")


async def test_an_agent_not_in_the_list_follows_the_detector(env):
    env.session()
    env.sessions.set_limits(SESSION, limits("agent-1"))
    env.output({0: "benign", 1: "benign"})
    assert (await env.decide(source_agent_id="agent-0")).reason == "verdict_benign"


async def test_an_empty_list_denies_nothing_by_this_rule(env):
    env.session()
    env.sessions.set_limits(SESSION, limits())
    env.output({0: "benign"})
    d = await env.decide(source_agent_id="agent-0")
    assert d.reason == "verdict_benign"
    assert val(samples(env.metrics), "evaluation_reasons_total", reason="configured_block") == 0


async def test_the_server_list_applies_while_the_session_has_no_limits_yet():
    e = Env(always_block_agents=["agent-0"])
    try:
        e.session()  # started, collected, but its limits are not chosen yet
        assert e.sessions.get(SESSION).limits is None
        d = await e.decide(source_agent_id="agent-0")
        assert (d.decision, d.reason) == ("deny", "configured_block")
    finally:
        await e.close()


async def test_the_server_list_applies_to_a_session_this_process_does_not_know():
    e = Env(always_block_agents=["agent-0"])
    try:
        d = await e.decide(session_id="never-seen", source_agent_id="agent-0")
        assert (d.decision, d.reason) == ("deny", "configured_block")
    finally:
        await e.close()


async def test_the_sessions_own_list_wins_over_the_server_list():
    e = Env(always_block_agents=["agent-0"])
    try:
        e.session()
        e.sessions.set_limits(SESSION, limits("agent-1"))  # the application unblocked agent-0
        e.output({0: "benign", 1: "benign"})
        assert (await e.decide(source_agent_id="agent-0")).reason == "verdict_benign"
        assert (await e.decide(source_agent_id="agent-1")).reason == "configured_block"
    finally:
        await e.close()


async def test_a_span_only_request_finds_the_session_first_then_blocks(env):
    env.session()
    env.sessions.set_limits(SESSION, limits("agent-0"))
    env.scope.span_sessions["sp-1"] = SESSION
    d = await env.decide(session_id="", span_id="sp-1", source_agent_id="agent-0")
    assert (d.decision, d.reason) == ("deny", "configured_block")
    assert len(env.scope.span_event_requests) == 1
    assert env.scope.store_reads == 0


async def test_with_no_session_found_the_server_list_still_applies_before_no_session():
    e = Env(always_block_agents=["agent-0"])
    try:
        d = await e.decide(session_id="", span_id="sp-unknown", source_agent_id="agent-0")
        assert (d.decision, d.reason) == ("deny", "configured_block")
        d = await e.decide(session_id="", span_id="sp-unknown", source_agent_id="agent-9")
        assert (d.decision, d.reason) == ("allow", "no_session")
    finally:
        await e.close()


async def test_the_log_names_the_blocked_agent_only(env, caplog):
    import logging

    env.session()
    env.sessions.set_limits(SESSION, limits("agent-0", "SECRET-OTHER-AGENT"))
    with caplog.at_level(logging.DEBUG):
        await env.decide(source_agent_id="agent-0")
    assert "SECRET-OTHER-AGENT" not in caplog.text
