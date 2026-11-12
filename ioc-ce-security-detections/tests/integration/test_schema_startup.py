#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import json

import pytest

from ioc_ce_security_detections import main
from tests.conftest import SCHEMA_PATH

SENTINEL = "SECRET-SENTINEL-123"


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("IOCCE_OXP_API_BASE_URL", "http://oxp.test:8000")


@pytest.fixture
def served(monkeypatch):
    calls = []
    monkeypatch.setattr(main.uvicorn, "run", lambda app, **kw: calls.append((app, kw)))
    return calls


def bad_schema(tmp_path, kind):
    p = tmp_path / "schema.json"
    if kind == "not-json":
        p.write_text(f"{{{SENTINEL}")
    elif kind == "invalid":
        p.write_text(json.dumps({"type": SENTINEL}))
    return p


@pytest.mark.parametrize("kind", ["missing", "not-json", "invalid"])
def test_bad_schema_exits_2_naming_setting(kind, monkeypatch, tmp_path, capsys, served):
    monkeypatch.setenv("IOCCE_EVENT_SCHEMA_PATH", str(bad_schema(tmp_path, kind)))
    with pytest.raises(SystemExit) as exc:
        main.run()
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "IOCCE_EVENT_SCHEMA_PATH" in err and SENTINEL not in err
    assert served == []


def test_good_schema_starts_server(monkeypatch, served):
    monkeypatch.setenv("IOCCE_EVENT_SCHEMA_PATH", str(SCHEMA_PATH))
    main.run()
    assert len(served) == 1
