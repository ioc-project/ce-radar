#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Entry point of the experiment service: ``mad-attack-service`` / ``python -m experiment_service``."""

from __future__ import annotations

import logging
import signal
import threading
from types import FrameType

from experiment_service.app import make_server
from experiment_service.experiments import build_table
from experiment_service.runs import RunManager
from experiment_service.settings import Settings, readiness

log = logging.getLogger("experiment_service")


def main() -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    settings = Settings.from_env()
    table = build_table(settings.stack_dir)
    manager = RunManager(settings, table)
    server = make_server(settings, table, manager)

    def stop(signum: int, _frame: FrameType | None) -> None:
        log.info("signal %s: stopping", signal.Signals(signum).name)
        # shutdown() waits for serve_forever(), which runs in this (main) thread.
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    ready, reason = readiness(settings, len(table))
    log.info("listening on %s:%s with %d experiments", settings.host, settings.port, len(table))
    if not ready:
        log.warning("not ready: %s", reason)
    try:
        server.serve_forever()
    finally:
        manager.shutdown()
        server.server_close()
    log.info("stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
