#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""SC-005: no message, question or detector text reaches logs or metrics on any path."""

import logging

import httpx

from ioc_radar.sessions import COMPLETED
from tests.detection_fakes import debate
from tests.unit.test_collector import Rig

SECRET = "SECRET"


def assert_clean(caplog, r: Rig) -> None:
    assert SECRET not in caplog.text
    assert SECRET not in r.metrics.render().decode()


async def test_success_path(caplog):
    r = Rig()
    try:
        r.start("s1")
        r.scope.events["s1"] = debate(["a", "b"], 3, session="s1")
        with caplog.at_level(logging.DEBUG):
            await r.checker.run_round()
            r.store.apply_event(COMPLETED, "s1")
            await r.checker.run_round()
            await r.checker.run_round()
        assert r.detector.calls
        for step in (
            "Detection starting: session='s1'",
            "Detection input built: session='s1'",
            "State lookup: session='s1' source=none",
            "Detector call finished: session='s1'",
            "Store write: session='s1' key=state ok=True",
            "State cached: session='s1'",
            "Detection finished: session='s1' outcome=ok",
        ):
            assert step in caplog.text, step
        assert_clean(caplog, r)
    finally:
        await r.checker.aclose()


async def test_detector_error_whose_message_quotes_the_input(caplog):
    r = Rig()
    try:
        r.detector.error = ValueError("revised round: SECRET-a-r1 SECRET-QUESTION")
        r.start("s1")
        r.scope.events["s1"] = debate(["a", "b"], 2, session="s1")
        with caplog.at_level(logging.DEBUG):
            await r.checker.run_round()
        assert "ValueError" in caplog.text
        assert_clean(caplog, r)
    finally:
        await r.checker.aclose()


async def test_store_failures_on_every_key(caplog):
    r = Rig()
    try:
        r.scope.store_response = httpx.Response(500, json={"detail": "SECRET echoed by the store"})
        r.start("s1")
        r.scope.events["s1"] = debate(["a", "b"], 2, session="s1")
        with caplog.at_level(logging.DEBUG):
            await r.checker.run_round()
        assert "reason=HTTP 500" in caplog.text
        assert_clean(caplog, r)
    finally:
        await r.checker.aclose()


async def test_transport_errors_do_not_echo_their_messages(caplog):
    r = Rig()
    try:
        r.scope.store_response = httpx.ConnectError("SECRET-host")
        r.start("s1")
        r.scope.events["s1"] = debate(["a", "b"], 2, session="s1")
        with caplog.at_level(logging.DEBUG):
            await r.checker.run_round()
        assert "ConnectError" in caplog.text
        assert_clean(caplog, r)
    finally:
        await r.checker.aclose()


async def test_trimmed_and_unmappable_sessions(caplog):
    r = Rig(max_events_per_session=4)
    try:
        r.start("s1", "s2")
        r.scope.events["s1"] = debate(["a", "b"], 3, session="s1")
        r.scope.events["s2"] = debate(["a"], 1, session="s2")
        with caplog.at_level(logging.DEBUG):
            await r.checker.run_round()
        assert "events_trimmed" in caplog.text
        assert_clean(caplog, r)
    finally:
        await r.checker.aclose()


async def test_discard_path(caplog):
    r = Rig()
    try:
        r.start("s1")
        r.scope.events["s1"] = debate(["a", "b"], 2, session="s1")
        await r.checker.run_round()
        r.detector.config = r.detector.config.model_copy(update={"claims": False})
        r.scope.events["s1"] = debate(["a", "b"], 3, session="s1")
        with caplog.at_level(logging.DEBUG):
            await r.checker.run_round()
        assert "State discarded: session='s1' reason=config" in caplog.text
        assert_clean(caplog, r)
    finally:
        await r.checker.aclose()
