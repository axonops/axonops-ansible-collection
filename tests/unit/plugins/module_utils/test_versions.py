"""Version parsing, comparison and fetching for the latest version check."""
import socket
import time

import pytest

from ansible_collections.axonops.axonops.plugins.module_utils import versions

PATH = "/api/public/versions"


def test_parse_plain():
    assert versions.parse_version("2.1.0") == (2, 1, 0)


def test_parse_leading_v():
    assert versions.parse_version("v2.1.0") == (2, 1, 0)


@pytest.mark.parametrize("value", ["2.0.36-1", "2.1.0-beta+abc", "2.0.36-1.el9"])
def test_parse_ignores_suffix(value):
    assert versions.parse_version(value) == versions.parse_version(value.split("-")[0])
    assert versions.format_version(versions.parse_version(value)) == value.split("-")[0]


@pytest.mark.parametrize("value", ["abc", "2.1", "", " ", None, "latest", "2.x.1", 2])
def test_parse_malformed_is_unknown(value):
    assert versions.parse_version(value) is None


def test_compare_numeric_parts():
    assert versions.parse_version("2.0.10") > versions.parse_version("2.0.9")
    assert versions.upgrade_available("2.0.9", "2.0.10") is True
    assert versions.upgrade_available("2.0.10", "2.0.9") is False


def test_newer_latest_is_upgrade():
    assert versions.upgrade_available("2.0.30", "2.0.36") is True
    assert versions.version_status("2.0.30", "2.0.36") == "upgrade_available"


def test_equal_is_not_upgrade():
    assert versions.upgrade_available("2.0.36", "2.0.36") is False
    assert versions.upgrade_available("2.0.36-1", "v2.0.36") is False
    assert versions.version_status("2.0.36", "2.0.36") == "up_to_date"


def test_older_latest_is_not_upgrade():
    assert versions.upgrade_available("2.0.40", "2.0.36") is False
    assert versions.version_status("2.0.40", "2.0.36") == "up_to_date"


@pytest.mark.parametrize("current", ["0.0.0", "1.0.0", "v1.0.0", "1.0.0-1"])
def test_dev_build_never_warns(current):
    assert versions.upgrade_available(current, "2.0.36") is False
    assert versions.version_status(current, "2.0.36") == "unknown"


@pytest.mark.parametrize("current, latest", [("", "2.0.36"), ("2.0.30", ""), ("latest", "2.0.36"), ("2.0.30", "x")])
def test_unknown_is_not_upgrade(current, latest):
    assert versions.upgrade_available(current, latest) is None
    assert versions.version_status(current, latest) == "unknown"


def test_values_trimmed():
    assert versions.parse_version(" 2.1.0 ") == (2, 1, 0)
    assert versions.clean_versions({"axon-dash": " 2.1.0 ", "axon-agent": 2, "axon-server": None}) == {
        "axon-dash": "2.1.0"}


@pytest.mark.parametrize("package, key", [
    ("axon-server", "axon-server"),
    ("axon-dash", "axon-dash"),
    ("axon-agent", "axon-agent"),
    ("axon-cassandra3.11-agent", "cassandra-agent"),
    ("axon-cassandra4.0-agent", "cassandra-agent"),
    ("axon-cassandra4.0-agent-jdk8", "cassandra-agent"),
    ("axon-cassandra4.1-agent", "cassandra-agent"),
    ("axon-cassandra4.1-agent-jdk8", "cassandra-agent"),
    ("axon-cassandra5.0-agent-jdk11", "cassandra-agent"),
    ("axon-cassandra5.0-agent-jdk17", "cassandra-agent"),
    ("axon-kafka3-agent", "kafka-agent"),
    ("axon-kafka4-agent", "kafka-agent"),
    # These stopped at 1.0.x and do not follow the service's version lines.
    ("axon-cassandra3.0-agent", ""),
    ("axon-cassandra2.2-agent", ""),
    ("axon-kafka2-agent", ""),
    ("axon-dse6.7-agent", ""),
    ("axon-dse5.1-agent", ""),
    ("axon-reporting", ""),
    ("cqlai", ""),
    ("", ""),
])
def test_service_key(package, key):
    assert versions.service_key(package) == key


def test_fetch_good_answer(api):
    api.responses[PATH] = (200, {"axon-agent": "2.0.36"})
    assert versions.fetch_json(api.url + PATH, versions.AXONOPS_MAX_BYTES) == ({"axon-agent": "2.0.36"}, "")


@pytest.mark.parametrize("status", [404, 500])
def test_fetch_http_error(api, status):
    api.responses[PATH] = (status, "error")
    assert versions.fetch_json(api.url + PATH, versions.AXONOPS_MAX_BYTES) == (None, "HTTP %d" % status)


@pytest.mark.parametrize("body, reason", [
    ("<html>", "response is not JSON"),
    ("{", "response is not JSON"),
    ("[]", "response is not a JSON object"),
    ('"text"', "response is not a JSON object"),
    ("null", "response is not a JSON object"),
])
def test_fetch_not_an_object(api, body, reason):
    api.responses[PATH] = (200, body)
    assert versions.fetch_json(api.url + PATH, versions.AXONOPS_MAX_BYTES) == (None, reason)


def test_fetch_oversize(api):
    api.responses[PATH] = (200, '{"a": "%s"}' % ("x" * versions.AXONOPS_MAX_BYTES))
    assert versions.fetch_json(api.url + PATH, versions.AXONOPS_MAX_BYTES) == (
        None, "response is larger than 1 MB")


def test_fetch_timeout(api):
    def slow(request):
        time.sleep(10)
        return {}

    api.responses[PATH] = (200, slow)
    start = time.monotonic()
    data, reason = versions.fetch_json(api.url + PATH, versions.AXONOPS_MAX_BYTES)
    assert time.monotonic() - start < 6
    assert data is None
    assert reason == "no answer within 5 seconds"


def test_fetch_unreachable():
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        url = "http://127.0.0.1:%d%s" % (unused.getsockname()[1], PATH)
    data, reason = versions.fetch_json(url, versions.AXONOPS_MAX_BYTES)
    assert data is None
    assert "refused" in reason


def test_fetch_request_is_bare(api, tmp_path, monkeypatch):
    # A netrc entry for the host must not turn into an Authorization header.
    netrc = tmp_path / "netrc"
    netrc.write_text("machine 127.0.0.1 login someone password netrc-secret-1f2e\n")
    netrc.chmod(0o600)
    monkeypatch.setenv("NETRC", str(netrc))
    api.responses[PATH] = (200, {})
    versions.fetch_json(api.url + PATH, versions.AXONOPS_MAX_BYTES)
    [request] = api.requests
    assert request["method"] == "GET"
    assert request["path"] == PATH
    assert request["body"] == ""
    headers = {name.lower(): value for name, value in request["headers"].items()}
    assert "cookie" not in headers
    assert "authorization" not in headers
    assert headers["user-agent"] == "ansible-httpget"
