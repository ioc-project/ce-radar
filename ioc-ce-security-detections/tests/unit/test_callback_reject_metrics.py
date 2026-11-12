#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import logging

from prometheus_client.parser import text_string_to_metric_families

JSON = {"content-type": "application/json"}
SENTINEL = "SECRET-SENTINEL-123"


def series(client):
    out = {}
    for family in text_string_to_metric_families(client.get("/metrics").text):
        for s in family.samples:
            if s.name.startswith("callback_"):
                out[(s.name, tuple(sorted(s.labels.items())))] = s.value
    return out


def test_rejections_counted_and_not_counted_as_received(client):
    client.post("/callback", content=b"", headers=JSON)
    client.post("/callback", content=b"{", headers=JSON)
    client.post("/callback", json={"type": "tool.started"}, headers=JSON)
    s = series(client)
    assert s[("callback_rejected_total", (("reason", "invalid_json"),))] == 2
    assert s[("callback_rejected_total", (("reason", "schema_violation"),))] == 1
    assert not [k for k in s if k[0] == "callback_events_total"]


def test_rejection_logs_reason_and_paths_but_no_values(client, caplog):
    body = {"type": SENTINEL, "session": {"id": SENTINEL}}
    with caplog.at_level(logging.DEBUG):
        client.post("/callback", json=body, headers=JSON)
    assert "schema_violation" in caplog.text
    assert SENTINEL not in caplog.text
