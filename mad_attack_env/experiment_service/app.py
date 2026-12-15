#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""HTTP layer of the experiment service: routing, auth, limits and JSON errors.

Plain HTTP on the stack's network. Start, cancel and artifact download need the bearer token;
readiness, the experiment list and run status carry no content and stay open. Responses and
log lines never carry request bodies, settings values or experiment content.
"""

from __future__ import annotations

import hmac
import json
import logging
import re
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlsplit

from experiment_service.experiments import Experiment
from experiment_service.runs import Busy, InvalidRun, NotActive, RunManager, UnknownExperiment
from experiment_service.settings import Settings, readiness

MAX_BODY = 16 * 1024
log = logging.getLogger("experiment_service.access")


class _Reply(Exception):
    """Carries an error response out of a handler."""

    def __init__(self, status: int, error: str, message: str | None = None, **extra: Any) -> None:
        super().__init__(error)
        self.status, self.error, self.message, self.extra = status, error, message, extra


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_server(
    settings: Settings,
    table: dict[str, Experiment],
    manager: RunManager | None,
    address: tuple[str, int] | None = None,
) -> ThreadingHTTPServer:
    """Build the server (bound, not yet serving); ``address`` defaults to the settings."""

    # path pattern -> {method: (handler, protected)}; filled once the handler class exists
    routes: list[tuple[re.Pattern[str], dict[str, tuple[Callable[..., None], bool]]]] = []

    class Handler(BaseHTTPRequestHandler):
        server_version = "experiment-service"
        sys_version = ""
        timeout = 10

        # -- plumbing ----------------------------------------------------------

        def log_message(self, format: str, *args: Any) -> None:
            return

        def log_request(self, code: Any = "-", size: Any = "-") -> None:
            log.info("%s %s %s", self.command, urlsplit(self.path).path, code)

        def _send(self, status: int, body: bytes, content_type: str, **headers: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for name, value in headers.items():
                self.send_header(name.replace("_", "-"), value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, status: int, payload: Any, **headers: str) -> None:
            self._send(status, json.dumps(payload).encode(), "application/json", **headers)

        def _error(self, reply: _Reply) -> None:
            body = {"error": reply.error, "message": reply.message or reply.error, **reply.extra}
            headers = {"Allow": reply.extra["allow"]} if "allow" in reply.extra else {}
            body.pop("allow", None)
            self._json(reply.status, body, **headers)

        # -- auth and body -------------------------------------------------------

        def _authorize(self) -> None:
            if not settings.token:
                raise _Reply(503, "not_ready", "the service has no token configured")
            given = self.headers.get("Authorization", "")
            prefix = "Bearer "
            supplied = given[len(prefix) :] if given.startswith(prefix) else ""
            if not hmac.compare_digest(supplied.encode(), settings.token.encode()):
                raise _Reply(401, "unauthorized", "unauthorized")

        def _read_object(self) -> dict[str, Any]:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise _Reply(400, "bad_request", "invalid Content-Length") from None
            if length > MAX_BODY:
                raise _Reply(413, "too_large", f"the body is limited to {MAX_BODY} bytes")
            if length < 0:
                raise _Reply(400, "bad_request", "invalid Content-Length")
            raw = self.rfile.read(length) if length else b""
            try:
                data = json.loads(raw.decode("utf-8"))
            except ValueError:
                raise _Reply(400, "bad_request", "the body is not valid JSON") from None
            if not isinstance(data, dict):
                raise _Reply(400, "bad_request", "the body must be a JSON object")
            return data

        def _manager(self) -> RunManager:
            ready, reason = readiness(settings, len(table))
            if not ready or manager is None:
                raise _Reply(503, "not_ready", reason or "not ready")
            return manager

        # -- routes ----------------------------------------------------------------

        def _ready(self, _: re.Match[str]) -> None:
            ready, reason = readiness(settings, len(table))
            if ready:
                self._json(200, {"status": "ready"})
            else:
                self._json(503, {"status": "not_ready", "reason": reason})

        def _experiments(self, _: re.Match[str]) -> None:
            items = [{"name": e.name, "source": e.source} for e in table.values()]
            self._json(200, {"experiments": items})

        def _runs(self, _: re.Match[str]) -> None:
            self._json(200, {"runs": manager.list() if manager else []})

        def _run(self, match: re.Match[str]) -> None:
            run = manager.get(match["id"]) if manager else None
            if run is None:
                raise _Reply(404, "not_found", "no such run")
            self._json(200, run)

        def _start(self, _: re.Match[str]) -> None:
            body = self._read_object()
            runs = self._manager()
            options = {k: v for k, v in body.items() if k != "experiment"}
            try:
                run = runs.start(body.get("experiment"), options)
            except InvalidRun as exc:
                raise _Reply(400, "bad_request", str(exc)) from None
            except UnknownExperiment:
                raise _Reply(404, "unknown_experiment", "unknown experiment") from None
            except Busy as exc:
                raise _Reply(
                    409, "run_active", "a run is already active", run_id=exc.run_id
                ) from None
            self._json(202, run)

        def _cancel(self, match: re.Match[str]) -> None:
            runs = self._manager()
            try:
                self._json(202, runs.cancel(match["id"]))
            except NotActive:
                if runs.get(match["id"]) is None:
                    raise _Reply(404, "not_found", "no such run") from None
                raise _Reply(409, "not_active", "the run is not active") from None

        def _artifacts(self, match: re.Match[str]) -> None:
            from experiment_service.artifacts import ArtifactsTooLarge, NoArtifacts, build_tar

            runs = self._manager()
            location = runs.artifact_location(match["id"])
            if location is None:
                raise _Reply(404, "not_found", "no such run")
            try:
                with build_tar(location[0], location[1], settings) as (stream, size):
                    self.send_response(200)
                    self.send_header("Content-Type", "application/x-tar")
                    self.send_header("Content-Length", str(size))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    while chunk := stream.read(1024 * 1024):
                        self.wfile.write(chunk)
            except NoArtifacts:
                raise _Reply(409, "no_artifacts", "the run has written no artifacts yet") from None
            except ArtifactsTooLarge:
                raise _Reply(413, "too_large", "the artifacts exceed the download limit") from None

        def _dispatch(self) -> None:
            path = urlsplit(self.path).path.rstrip("/") or "/"
            try:
                for pattern, methods in routes:
                    match = pattern.fullmatch(path)
                    if match is None:
                        continue
                    entry = methods.get(self.command)
                    if entry is None:
                        raise _Reply(
                            405,
                            "method_not_allowed",
                            "method not allowed",
                            allow=", ".join(methods),
                        )
                    handler, protected = entry
                    if protected:
                        self._authorize()
                    handler(self, match)
                    return
                raise _Reply(404, "not_found", "not found")
            except _Reply as reply:
                self._error(reply)
            except (BrokenPipeError, ConnectionResetError):
                return
            except Exception as exc:  # noqa: BLE001
                log.error(
                    "unhandled %s on %s %s",
                    type(exc).__name__,
                    self.command,
                    urlsplit(self.path).path,
                )
                self._error(_Reply(500, "internal_error", "internal error"))

        do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = _dispatch

    ident = r"(?P<id>[A-Za-z0-9]{1,32})"
    routes.extend(
        [
            (re.compile(r"/ready"), {"GET": (Handler._ready, False)}),
            (re.compile(r"/v1/experiments"), {"GET": (Handler._experiments, False)}),
            (
                re.compile(r"/v1/runs"),
                {"GET": (Handler._runs, False), "POST": (Handler._start, True)},
            ),
            (re.compile(rf"/v1/runs/{ident}"), {"GET": (Handler._run, False)}),
            (re.compile(rf"/v1/runs/{ident}/cancel"), {"POST": (Handler._cancel, True)}),
            (re.compile(rf"/v1/runs/{ident}/artifacts"), {"GET": (Handler._artifacts, True)}),
        ]
    )
    return _Server(address or (settings.host, settings.port), Handler)
