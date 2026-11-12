#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import socket

import pytest

from tests.conftest import fixture_files

JSON = {"content-type": "application/json"}


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the callback must not open network connections")

    monkeypatch.setattr(socket.socket, "connect", refuse)


@pytest.mark.parametrize("path", fixture_files("valid"), ids=lambda p: p.stem)
def test_valid_event_is_acknowledged(client, path):
    r = client.post("/callback", content=path.read_bytes(), headers=JSON)
    assert r.status_code == 200
    assert r.json() == {"status": "accepted"}
