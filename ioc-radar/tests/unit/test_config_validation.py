#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import pytest
from pydantic import ValidationError

from ioc_radar.config import Settings, format_errors

GOOD = "http://scope.test:8000"


def build(**kw):
    kw.setdefault("scope_api_base_url", GOOD)
    return Settings(_env_file=None, **kw)


def errors_for(**kw):
    with pytest.raises(ValidationError) as exc:
        build(**kw)
    return format_errors(exc.value)


def test_missing_base_url_names_the_setting():
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None)
    assert any(line.startswith("IOCCE_SCOPE_API_BASE_URL:") for line in format_errors(exc.value))


@pytest.mark.parametrize(
    "url",
    ["ftp://scope.test", "scope.test:8000", "//scope.test", "http://", "", "file:///etc/passwd"],
)
def test_bad_scheme_or_missing_host(url):
    lines = errors_for(scope_api_base_url=url)
    assert len(lines) == 1 and lines[0].startswith("IOCCE_SCOPE_API_BASE_URL:")


@pytest.mark.parametrize(
    "url",
    [
        "http://user:pw@scope.test",
        "http://user@scope.test",
        "http://:pw@scope.test",
        "https://scope.test/?token=abc",
        "https://scope.test/#frag",
    ],
)
def test_userinfo_query_fragment_rejected(url):
    lines = errors_for(scope_api_base_url=url)
    assert lines and lines[0].startswith("IOCCE_SCOPE_API_BASE_URL:")


@pytest.mark.parametrize(
    "bad_url", ["http://user:s3cretpw@scope.test", "https://scope.test/?token=s3cretpw"]
)
def test_error_output_never_contains_the_supplied_value(bad_url):
    text = "\n".join(errors_for(scope_api_base_url=bad_url))
    assert "s3cretpw" not in text and "user" not in text.split(":", 1)[1]


def test_trailing_slash_is_stripped():
    assert build(scope_api_base_url="http://scope.test:8000/").scope_api_base_url == GOOD
    assert (
        build(scope_api_base_url="https://gw.test/scope//").scope_api_base_url
        == "https://gw.test/scope"
    )


@pytest.mark.parametrize("value", [0, -1, -0.5])
def test_interval_must_be_positive(value):
    lines = errors_for(check_interval_seconds=value)
    assert lines[0].startswith("IOCCE_CHECK_INTERVAL_SECONDS:")


@pytest.mark.parametrize("value", [0, -3])
def test_timeout_must_be_positive(value):
    lines = errors_for(check_timeout_seconds=value)
    assert lines[0].startswith("IOCCE_CHECK_TIMEOUT_SECONDS:")


def test_non_numeric_interval_from_env(monkeypatch):
    monkeypatch.setenv("IOCCE_SCOPE_API_BASE_URL", GOOD)
    monkeypatch.setenv("IOCCE_CHECK_INTERVAL_SECONDS", "soon")
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None)
    lines = format_errors(exc.value)
    assert lines[0].startswith("IOCCE_CHECK_INTERVAL_SECONDS:")
    assert "soon" not in "\n".join(lines)


@pytest.mark.parametrize("port", [0, 65536, -1])
def test_port_range(port):
    assert errors_for(port=port)[0].startswith("IOCCE_PORT:")


def test_empty_host_rejected():
    assert errors_for(host="")[0].startswith("IOCCE_HOST:")


def test_multiple_errors_are_all_reported():
    lines = errors_for(check_interval_seconds=0, port=0)
    assert {line.split(":")[0] for line in lines} == {
        "IOCCE_CHECK_INTERVAL_SECONDS",
        "IOCCE_PORT",
    }


@pytest.mark.parametrize(
    "url", ["http://[::1", "http://scope.test:notaport", "http://scope.test:99999"]
)
def test_malformed_url_rejected_without_echoing_it(url):
    lines = errors_for(scope_api_base_url=url)
    assert lines == ["IOCCE_SCOPE_API_BASE_URL: must be a valid http or https URL"]
