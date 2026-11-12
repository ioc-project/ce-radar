#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import json
import logging

from prometheus_client.parser import text_string_to_metric_families

from tests.conftest import FIXTURES

JSON = {"content-type": "application/json"}


def event(name="tool.started"):
    return json.loads((FIXTURES / "valid" / f"{name}.json").read_text())


def count(client, event_type):
    for family in text_string_to_metric_families(client.get("/metrics").text):
        for s in family.samples:
            if s.name == "callback_events_total" and s.labels == {"type": event_type}:
                return s.value
    return 0


def test_accepted_event_is_counted_by_type(client):
    client.post("/callback", json=event(), headers=JSON)
    client.post("/callback", json=event(), headers=JSON)
    client.post("/callback", json=event("llm.completed"), headers=JSON)
    assert count(client, "tool.started") == 2
    assert count(client, "llm.completed") == 1


def test_one_info_line_with_type_session_and_source(client, caplog):
    with caplog.at_level(logging.INFO, logger="ioc_ce_security_detections.callback"):
        client.post("/callback", json=event(), headers=JSON)
    (record,) = caplog.records
    text = record.getMessage()
    assert record.levelno == logging.INFO
    assert "tool.started" in text and "s-1" in text and "demo-agent" in text


def test_log_never_contains_input_or_output(client, caplog):
    e = event()
    e["data"]["input"] = {"secret": "INPUT-SENTINEL"}
    e["data"]["output"] = "OUTPUT-SENTINEL"
    with caplog.at_level(logging.DEBUG):
        client.post("/callback", json=e, headers=JSON)
    assert "INPUT-SENTINEL" not in caplog.text and "OUTPUT-SENTINEL" not in caplog.text


def test_control_characters_in_ids_are_escaped(client, caplog):
    e = event()
    e["session"]["id"] = "s-1\nINJECTED line"
    with caplog.at_level(logging.INFO, logger="ioc_ce_security_detections.callback"):
        client.post("/callback", json=e, headers=JSON)
    assert "\n" not in caplog.records[0].getMessage()
