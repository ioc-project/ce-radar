#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""In-container client of the experiment service (used by ``stack.sh`` and as the health probe).

Commands: ``ready`` (the container healthcheck: the slim image has no curl), ``list``, ``run``,
``status``, ``cancel`` and ``artifacts``. The address comes from ``EXPERIMENT_SERVICE_URL``
(default ``http://127.0.0.1:$EXPERIMENT_SERVICE_PORT``), the token from
``EXPERIMENT_SERVICE_TOKEN``; the token is never printed.

Exit codes of ``run --follow``: 0 succeeded, 1 the run failed, was cancelled or interrupted,
2 the request was refused or the service could not be reached.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
from typing import Any, BinaryIO

_sleep = time.sleep
_ENDED = {"succeeded", "failed", "cancelled", "interrupted"}


class ServiceError(Exception):
    """The service refused the request or could not be reached."""


def base_url() -> str:
    explicit = os.environ.get("EXPERIMENT_SERVICE_URL")
    if explicit:
        return explicit.rstrip("/")
    return f"http://127.0.0.1:{os.environ.get('EXPERIMENT_SERVICE_PORT', '8000')}"


def _open(method: str, path: str, body: Any = None, *, auth: bool = False) -> Any:
    """Return the open response; raise :class:`ServiceError` with a message free of secrets."""
    headers = {}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if auth:
        token = os.environ.get("EXPERIMENT_SERVICE_TOKEN", "")
        if not token:
            raise ServiceError("EXPERIMENT_SERVICE_TOKEN is not set")
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(base_url() + path, data=data, method=method, headers=headers)
    try:
        return urllib.request.urlopen(request, timeout=30)
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode())
            message = f"{detail.get('error', exc.code)}: {detail.get('message', '')}".strip(": ")
        except ValueError:
            message = f"HTTP {exc.code}"
        raise ServiceError(message) from None
    except (urllib.error.URLError, OSError):
        raise ServiceError("the experiment service is not reachable") from None


def _json(method: str, path: str, body: Any = None, *, auth: bool = False) -> Any:
    with _open(method, path, body, auth=auth) as response:
        return json.loads(response.read().decode())


def _fail(error: ServiceError) -> int:
    print(f"error: {error}", file=sys.stderr)
    return 2


def cmd_ready(_: argparse.Namespace) -> int:
    try:
        with urllib.request.urlopen(f"{base_url()}/ready", timeout=3) as response:
            return 0 if response.status == 200 else 1
    except (urllib.error.URLError, OSError, ValueError):
        return 1


def cmd_list(_: argparse.Namespace) -> int:
    try:
        for item in _json("GET", "/v1/experiments")["experiments"]:
            print(item["name"])
    except ServiceError as exc:
        return _fail(exc)
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    try:
        print(json.dumps(_json("GET", f"/v1/runs/{args.run_id}")))
    except ServiceError as exc:
        return _fail(exc)
    return 0


def cmd_cancel(args: argparse.Namespace) -> int:
    try:
        print(json.dumps(_json("POST", f"/v1/runs/{args.run_id}/cancel", {}, auth=True)))
    except ServiceError as exc:
        return _fail(exc)
    return 0


def _follow(run_id: str, poll: float) -> int:
    last = ""
    cancelled = False
    patience = time.monotonic() + 120
    while True:
        try:
            run = _json("GET", f"/v1/runs/{run_id}")
        except ServiceError as exc:
            return _fail(exc)
        if run["state"] != last:
            last = run["state"]
            print(f"run {run_id}: {last}", flush=True)
        if run["state"] in _ENDED:
            if run.get("reason"):
                print(f"run {run_id}: {run['reason']}", flush=True)
            return 0 if run["state"] == "succeeded" else 1
        try:
            _sleep(poll)
        except KeyboardInterrupt:
            if cancelled:
                return 1
            cancelled = True
            print(f"run {run_id}: cancelling", flush=True)
            try:
                _json("POST", f"/v1/runs/{run_id}/cancel", {}, auth=True)
            except ServiceError as exc:
                return _fail(exc)
            patience = time.monotonic() + 60
        if cancelled and time.monotonic() > patience:
            print(f"run {run_id}: still stopping", file=sys.stderr)
            return 1


def cmd_run(args: argparse.Namespace) -> int:
    body: dict[str, Any] = {"experiment": args.experiment}
    if args.log_level:
        body["log_level"] = args.log_level
    if args.observability:
        body["observability"] = True
    if args.name_suffix:
        body["name_suffix"] = args.name_suffix
    try:
        run = _json("POST", "/v1/runs", body, auth=True)
    except ServiceError as exc:
        return _fail(exc)
    if not args.follow:
        print(json.dumps(run))
        return 0
    print(f"run {run['run_id']}: {run['state']}", flush=True)
    return _follow(run["run_id"], args.poll)


def cmd_artifacts(args: argparse.Namespace) -> int:
    try:
        response = _open("GET", f"/v1/runs/{args.run_id}/artifacts", auth=True)
    except ServiceError as exc:
        return _fail(exc)
    out: BinaryIO = sys.stdout.buffer
    with response:
        shutil.copyfileobj(response, out)
    out.flush()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="experiment_service.client")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("ready", help="exit 0 when the service is ready").set_defaults(
        func=cmd_ready
    )
    commands.add_parser("list", help="list the experiment names").set_defaults(func=cmd_list)
    run = commands.add_parser("run", help="start an experiment")
    run.add_argument("--experiment", required=True)
    run.add_argument("--log-level", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    run.add_argument("--observability", action="store_true")
    run.add_argument("--name-suffix")
    run.add_argument("--follow", action="store_true", help="wait for the run to end")
    run.add_argument("--poll", type=float, default=2.0, help="seconds between status checks")
    run.set_defaults(func=cmd_run)
    for name, func, help_text in (
        ("status", cmd_status, "show a run"),
        ("cancel", cmd_cancel, "cancel a run"),
        ("artifacts", cmd_artifacts, "write a run's artifact tar to stdout"),
    ):
        sub = commands.add_parser(name, help=help_text)
        sub.add_argument("run_id")
        sub.set_defaults(func=func)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
