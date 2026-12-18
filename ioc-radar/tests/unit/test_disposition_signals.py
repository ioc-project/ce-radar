#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""``OutputSignals``: waiting for a session's detector output
(specs/2026-12-18-evaluate-agent-verdict)."""

import asyncio

from ioc_radar.disposition import OutputSignals


async def settle(times: int = 5) -> None:
    for _ in range(times):
        await asyncio.sleep(0)


async def test_a_waiter_blocks_until_its_session_is_notified():
    signals = OutputSignals()
    task = asyncio.create_task(signals.wait("s1"))
    await settle()
    assert not task.done()
    signals.notify("s1")
    await asyncio.wait_for(task, 1)


async def test_other_sessions_are_not_woken():
    signals = OutputSignals()
    task = asyncio.create_task(signals.wait("s1"))
    await settle()
    signals.notify("s2")
    await settle()
    assert not task.done()
    signals.notify("s1")
    await asyncio.wait_for(task, 1)


async def test_many_waiters_on_one_session_all_wake():
    signals = OutputSignals()
    tasks = [asyncio.create_task(signals.wait("s1")) for _ in range(100)]
    await settle()
    assert signals.waiting == 100 and signals.sessions == 1
    signals.notify("s1")
    await asyncio.wait_for(asyncio.gather(*tasks), 1)
    assert signals.waiting == 0 and signals.sessions == 0


async def test_a_waiter_arriving_after_a_notify_waits_for_the_next_one():
    signals = OutputSignals()
    signals.notify("s1")
    task = asyncio.create_task(signals.wait("s1"))
    await settle()
    assert not task.done()
    signals.notify("s1")
    await asyncio.wait_for(task, 1)


async def test_a_cancelled_waiter_is_removed_and_the_entry_dropped_with_the_last():
    signals = OutputSignals()
    first = asyncio.create_task(signals.wait("s1"))
    second = asyncio.create_task(signals.wait("s1"))
    await settle()
    first.cancel()
    await settle()
    assert signals.waiting == 1 and signals.sessions == 1
    second.cancel()
    await settle()
    assert signals.waiting == 0 and signals.sessions == 0


async def test_notify_without_a_waiter_is_a_no_op():
    signals = OutputSignals()
    signals.notify("nobody")
    assert signals.sessions == 0


async def test_one_poll_loop_per_session_wakes_every_waiter_when_it_succeeds():
    ticks: list[float] = []
    calls = 0

    async def sleep(seconds: float) -> None:
        ticks.append(seconds)
        await asyncio.sleep(0)

    async def poll() -> bool:
        nonlocal calls
        calls += 1
        return calls >= 3

    signals = OutputSignals(sleep=sleep)
    tasks = [asyncio.create_task(signals.wait("s1", poll=poll, interval=7)) for _ in range(100)]
    await asyncio.wait_for(asyncio.gather(*tasks), 1)
    assert calls == 3  # one poll per interval for the session, not one per waiter
    assert set(ticks) == {7}
    assert signals.sessions == 0


async def test_the_poll_loop_stops_with_the_last_waiter():
    polls = 0

    async def poll() -> bool:
        nonlocal polls
        polls += 1
        return False

    async def sleep(seconds: float) -> None:
        await asyncio.sleep(0)

    signals = OutputSignals(sleep=sleep)
    task = asyncio.create_task(signals.wait("s1", poll=poll, interval=1))
    await settle(20)
    task.cancel()
    await settle()
    seen = polls
    await settle(20)
    assert polls == seen
