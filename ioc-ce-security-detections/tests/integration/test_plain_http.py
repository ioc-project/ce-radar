#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn

from ioc_ce_security_detections.main import create_app
from tests.conftest import FIXTURES


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture
def base_url(settings, state, validator):
    port = free_port()
    app = create_app(settings, state, run_checker=False, validator=validator)
    # No ssl_* options: the service is plain HTTP.
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.02)
    assert server.started
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)


def test_all_endpoints_work_over_plain_http_without_redirects(base_url):
    event = (FIXTURES / "valid" / "tool.started.json").read_text()
    with httpx.Client(follow_redirects=False) as c:
        assert c.get(f"{base_url}/health").status_code == 200
        assert c.get(f"{base_url}/metrics").status_code == 200
        r = c.post(
            f"{base_url}/callback", content=event, headers={"content-type": "application/json"}
        )
        assert r.status_code == 200


def test_health_and_metrics_stay_up_while_callback_rejects(base_url):
    with httpx.Client(follow_redirects=False) as c:
        for _ in range(20):
            r = c.post(
                f"{base_url}/callback", content=b"{", headers={"content-type": "application/json"}
            )
            assert r.status_code == 400
        assert c.get(f"{base_url}/health").status_code == 200
        assert c.get(f"{base_url}/metrics").status_code == 200
        assert json.loads(c.get(f"{base_url}/health").text)["status"] == "alive"
