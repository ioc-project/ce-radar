#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import logging
from uuid import UUID

import pytest
from fastapi import FastAPI

from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.main import create_app
from ioc_ce_security_detections.registration import CeIdentity
from ioc_ce_security_detections.sessions import COMPLETED
from ioc_ce_security_detections.store import build_item
from tests.detection_fakes import debate
from tests.fake_cfn import CE_ID, CFN_ID
from tests.unit.test_collector import TEST_CE_ID, Rig

NO_ID_WARNING = "no CFN-issued CE id"
LATE_ID = "11111111-1111-4111-8111-111111111111"
DEFAULT_ID = "bbb8abd7-982b-4d07-908d-bc0204930d30"


def make_settings(**overrides) -> Settings:
    return Settings(_env_file=None, oxp_api_base_url="http://oxp.test:8000", **overrides)


def test_build_item_writes_the_given_id():
    body = build_item(TEST_CE_ID, "s1", "output", {}, None)
    assert str(body.ce_id) == TEST_CE_ID
    assert body.to_dict()["metadata"] == {"session_id": "s1"}  # no trace id on the events


def test_build_item_rejects_a_non_uuid_id():
    with pytest.raises(ValueError):
        build_item("late-id", "s1", "output", {}, None)


async def finish(r: Rig, *sessions: str) -> None:
    for sid in sessions:
        r.start(sid)
        r.oxp.events[sid] = debate(["a", "b"], 2, session=sid)
    await r.checker.run_round()
    for sid in sessions:
        r.store.apply_event(COMPLETED, sid)
    await r.checker.run_round()
    await r.checker.run_round()


async def test_without_an_id_events_are_collected_but_nothing_is_stored(caplog):
    r = Rig(ce_id=lambda: None)
    try:
        with caplog.at_level(logging.DEBUG):
            await finish(r, "s1", "s2")
        assert r.oxp.stored == []
        assert r.ids("s1") and r.ids("s2")
        warnings = [x for x in caplog.records if NO_ID_WARNING in x.getMessage()]
        assert len(warnings) == 1  # once, not once per session
        assert (
            r.metrics.render().count(
                b'cognition_store_writes_total{key="output",outcome="success"} 0.0'
            )
            == 1
        )
    finally:
        await r.checker.aclose()


async def test_the_id_is_read_at_each_write():
    current: list[str | None] = [None]
    r = Rig(ce_id=lambda: current[0])
    try:
        await finish(r, "s1")
        assert r.oxp.stored == []
        current[0] = LATE_ID
        await finish(r, "s2")
        assert r.oxp.stored and {b["ce_id"] for b in r.oxp.stored} == {LATE_ID}
        # s1 ended without an id and is not written retroactively
        assert {b["metadata"]["session_id"] for b in r.oxp.stored} == {"s2"}
    finally:
        await r.checker.aclose()


def provider(app: FastAPI):
    return app.state.ce_id_provider


def test_provider_returns_the_cfn_issued_id():
    app = create_app(
        make_settings(cfn_url="http://cfn.test"),
        run_checker=False,
        ce_identity=CeIdentity(ce_id=CE_ID, cfn_id=CFN_ID),
    )
    assert provider(app)() == CE_ID


def test_replacing_the_identity_changes_the_next_id():
    app = create_app(make_settings(cfn_url="http://cfn.test"), run_checker=False)
    assert provider(app)() is None
    app.state.ce_identity = CeIdentity(ce_id=CE_ID, cfn_id=CFN_ID)
    assert provider(app)() == CE_ID


def test_without_a_cfn_url_the_default_id_is_used():
    app = create_app(make_settings(), run_checker=False)
    assert provider(app)() == DEFAULT_ID
    app = create_app(make_settings(default_ce_id=UUID(int=7)), run_checker=False)
    assert provider(app)() == str(UUID(int=7))


def test_with_a_cfn_url_and_no_identity_there_is_no_fallback():
    app = create_app(make_settings(cfn_url="http://cfn.test"), run_checker=False)
    assert provider(app)() is None


def test_settings_has_no_ce_id_and_ignores_a_leftover_variable(monkeypatch):
    monkeypatch.setenv("IOCCE_CE_ID", "ffffffff-ffff-ffff-ffff-ffffffffffff")
    s = make_settings()
    assert not hasattr(s, "ce_id")
    assert str(s.default_ce_id) == DEFAULT_ID


@pytest.mark.parametrize("name", ["ce_id"])
def test_settings_field_is_gone(name):
    assert name not in Settings.model_fields


async def test_a_non_uuid_id_skips_the_write_and_counts_a_failure(caplog):
    r = Rig(ce_id=lambda: "not-a-uuid")
    try:
        with caplog.at_level(logging.WARNING):
            await finish(r, "s1")
        assert r.oxp.stored == []
        assert "CE id is not a UUID" in caplog.text
        text = r.metrics.render()
        assert b'cognition_store_writes_total{key="output",outcome="failure"} 0.0' not in text
    finally:
        await r.checker.aclose()
