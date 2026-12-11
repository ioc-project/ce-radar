#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""MAS registration with the management API, against a local stub server."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from common.mas_registration import MasRegistrationError, register_mas, register_mas_with_id


class _Api:
    """A management API stub: records calls, answers from ``post_status`` and ``systems``."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, bytes]] = []
        self.post_status = 201
        self.put_status = 200
        self.workspaces = [{"id": "ws-1"}, {"id": "ws-2"}]
        self.systems = [{"id": "mas-9", "name": "Demo MAS"}]
        self.detail = "boom"
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: object) -> None:  # silence
                pass

            def _reply(self, status: int, body: object) -> None:
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _read(self) -> bytes:
                return self.rfile.read(int(self.headers.get("Content-Length") or 0))

            def do_GET(self) -> None:  # noqa: N802
                server.calls.append(("GET", self.path, b""))
                if self.path == "/api/workspaces":
                    self._reply(200, {"workspaces": server.workspaces})
                else:
                    self._reply(200, {"systems": server.systems})

            def do_POST(self) -> None:  # noqa: N802
                server.calls.append(("POST", self.path, self._read()))
                if server.post_status < 300:
                    self._reply(server.post_status, {"id": "mas-new"})
                else:
                    self._reply(server.post_status, {"detail": server.detail})

            def do_PUT(self) -> None:  # noqa: N802
                server.calls.append(("PUT", self.path, self._read()))
                if server.put_status < 300:
                    self._reply(server.put_status, {"id": "mas-9"})
                else:
                    self._reply(server.put_status, {"detail": server.detail})

        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()

    def methods(self) -> list[str]:
        return [f"{m} {p}" for m, p, _ in self.calls]


@pytest.fixture
def api():
    stub = _Api()
    yield stub
    stub.close()


@pytest.fixture
def mas_file(tmp_path: Path) -> Path:
    path = tmp_path / "mas.json"
    path.write_text(json.dumps({"name": "Demo MAS", "secret_marker": "do-not-log"}))
    return path


def test_creates_in_the_first_workspace(api, mas_file):
    result = register_mas(api.url, mas_file)
    assert "created" in result and "mas-new" in result and "ws-1" in result
    assert api.methods() == [
        "GET /api/workspaces",
        "POST /api/workspaces/ws-1/multi-agentic-systems",
    ]
    assert json.loads(api.calls[1][2])["name"] == "Demo MAS"


def test_explicit_workspace_skips_the_lookup(api, mas_file):
    register_mas(api.url, mas_file, workspace_id="ws-7")
    assert api.methods() == ["POST /api/workspaces/ws-7/multi-agentic-systems"]


def test_existing_mas_without_update_is_an_error(api, mas_file):
    api.post_status = 409
    with pytest.raises(MasRegistrationError, match="already exists"):
        register_mas(api.url, mas_file)
    assert not any(m == "PUT" for m, _, _ in api.calls)


def test_existing_mas_with_update_puts_the_found_id(api, mas_file):
    api.post_status = 409
    result = register_mas(api.url, mas_file, update_existing=True)
    assert "updated" in result and "mas-9" in result
    assert api.methods()[-1] == "PUT /api/workspaces/ws-1/multi-agentic-systems/mas-9"


def test_update_when_the_name_is_not_listed_is_an_error(api, mas_file):
    api.post_status = 409
    api.systems = [{"id": "mas-1", "name": "Other"}]
    with pytest.raises(MasRegistrationError, match="no MAS named"):
        register_mas(api.url, mas_file, update_existing=True)


def test_rejected_declaration_reports_status_and_detail_not_the_body(api, mas_file):
    api.post_status = 422
    api.detail = "dup"
    with pytest.raises(MasRegistrationError) as err:
        register_mas(api.url, mas_file)
    assert "HTTP 422" in str(err.value) and "dup" in str(err.value)
    assert "do-not-log" not in str(err.value)


def test_failed_update_reports_the_status(api, mas_file):
    api.post_status = 409
    api.put_status = 500
    with pytest.raises(MasRegistrationError, match="HTTP 500"):
        register_mas(api.url, mas_file, update_existing=True)


def test_no_workspace_is_an_error(api, mas_file):
    api.workspaces = []
    with pytest.raises(MasRegistrationError, match="no workspace"):
        register_mas(api.url, mas_file)


def test_unreachable_api_names_the_url(mas_file):
    with pytest.raises(MasRegistrationError, match="http://127.0.0.1:9"):
        register_mas("http://127.0.0.1:9", mas_file, timeout=1)


def test_missing_and_invalid_files(api, tmp_path):
    with pytest.raises(MasRegistrationError, match="not found"):
        register_mas(api.url, tmp_path / "missing.json")
    bad = tmp_path / "bad.json"
    bad.write_text("not json")
    with pytest.raises(MasRegistrationError, match="not valid JSON"):
        register_mas(api.url, bad)
    nameless = tmp_path / "nameless.json"
    nameless.write_text("{}")
    with pytest.raises(MasRegistrationError, match="no name"):
        register_mas(api.url, nameless)
    assert api.calls == []


def test_a_trailing_slash_in_the_url_is_accepted(api, mas_file):
    register_mas(api.url + "/", mas_file, workspace_id="ws-1")
    assert api.methods() == ["POST /api/workspaces/ws-1/multi-agentic-systems"]


def test_with_id_returns_the_created_mas_id(api, mas_file):
    result = register_mas_with_id(api.url, mas_file)
    assert result.mas_id == "mas-new"
    assert "mas-new" in result.summary


def test_with_id_returns_the_updated_mas_id(api, mas_file):
    api.post_status = 409
    assert register_mas_with_id(api.url, mas_file, update_existing=True).mas_id == "mas-9"
