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


def test_fetch_redirect_is_not_followed(api):
    api.responses[PATH] = (302, "", {"Location": api.url + "/landed"})
    api.responses["/landed"] = (200, {"axon-agent": "2.0.36"})
    assert versions.fetch_json(api.url + PATH, versions.AXONOPS_MAX_BYTES) == (None, "HTTP 302")
    assert [request["path"] for request in api.requests] == [PATH]


@pytest.mark.parametrize("url", ["ftp://127.0.0.1/versions", "file:///etc/hosts", "127.0.0.1/versions",
                                 "gopher://127.0.0.1/", ""])
def test_fetch_refuses_other_schemes(url):
    assert versions.fetch_json(url, versions.AXONOPS_MAX_BYTES) == (
        None, "the URL must start with https:// or http://")


def test_fetch_scheme_is_checked_before_the_request(api):
    url = api.url.replace("http://", "ftp://") + PATH
    assert versions.fetch_json(url, versions.AXONOPS_MAX_BYTES)[0] is None
    assert api.requests == []


@pytest.mark.parametrize("userinfo", ["someone:pw-secret-9a8b@", "someone@", ":pw-secret-9a8b@"])
def test_fetch_refuses_userinfo(api, userinfo):
    url = api.url.replace("http://", "http://" + userinfo) + PATH
    data, reason = versions.fetch_json(url, versions.AXONOPS_MAX_BYTES)
    assert data is None
    assert reason == "the URL must not hold a user name or password"
    assert api.requests == []


@pytest.mark.parametrize("url, problem", [
    ("https://version.example.com/api/public/versions", ""),
    ("HTTP://mirror.example.com:8080/versions.json", ""),
    ("https:///versions", "the URL has no host name"),
    ("https://user:pw@mirror.example.com/v", "the URL must not hold a user name or password"),
    ("ftp://mirror.example.com/v", "the URL must start with https:// or http://"),
    (None, "the URL must start with https:// or http://"),
])
def test_url_problem(url, problem):
    assert versions.url_problem(url) == problem


@pytest.mark.parametrize("url, text", [
    ("https://mirror.example.com/v", "https://mirror.example.com/v"),
    (" http://mirror.example.com:8080/v?x=1 ", "http://mirror.example.com:8080/v?x=1"),
])
def test_safe_url(url, text):
    assert versions.safe_url(url) == text


@pytest.mark.parametrize("url", [
    "https://user:pw-secret-9a8b@mirror.example.com:8443/v?x=1",
    "http://user@[::1]:80/v",
    "ftp://u:pw-secret-9a8b@mirror.example.com/x",
    "u:pw-secret-9a8b@mirror.example.com/x",
    "file:///etc/hosts",
    "https:///v",
    "",
    None,
])
def test_safe_url_hides_a_refused_url(url):
    assert versions.safe_url(url) == "the configured URL"


def test_clean_versions_keeps_only_service_keys():
    assert versions.clean_versions({
        "axon-agent": "2.0.36", "cassandra-agent": "1.1.2", "kafka-agent": "1.1.0",
        "axon-server": "2.1.1", "axon-dash": "2.1.0", "other": "1.2.3", "axon-agent ": "9.9.9"}) == {
        "axon-agent": "2.0.36", "cassandra-agent": "1.1.2", "kafka-agent": "1.1.0",
        "axon-server": "2.1.1", "axon-dash": "2.1.0"}


@pytest.mark.parametrize("value", [
    "9.9.9\n\x1b[31mWARNING: fake line\x1b[0m",
    "2.0.36\nWARNING: fake line",
    "2.0.36 extra words",
    "{{ lookup('pipe', 'id') }}",
    "2.0.36{{ 7 * 7 }}",
    "1234567.0.0",
    "2.0.36-" + "a" * 32,
    "latest",
    "2.0",
])
def test_clean_versions_drops_unexpected_values(value):
    assert versions.clean_versions({"axon-agent": value}) == {}


@pytest.mark.parametrize("value", ["2.0.36", "v2.0.36", "2.0.36-1.el9", "2.1.0+build~1", "2.0.36-" + "a" * 31])
def test_clean_versions_keeps_version_shapes(value):
    assert versions.clean_versions({"axon-agent": value}) == {"axon-agent": value}


def test_fetch_deep_nesting_is_not_json(api):
    api.responses[PATH] = (200, "[" * 200000 + "]" * 200000)
    assert versions.fetch_json(api.url + PATH, versions.AXONOPS_MAX_BYTES) == (None, "response is not JSON")


def test_no_six_imports():
    source = open(versions.__file__).read()
    assert "module_utils.six" not in source


def test_fetch_deadline_covers_every_step():
    # Each step stays under the 5 second socket timeout, but together they take
    # 3 seconds to accept the request and send headers, then a body that drips
    # one byte a second. The whole fetch must still end after 5 seconds.
    import threading

    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]

    def serve():
        connection, _ = server.accept()
        with connection:
            connection.recv(65536)
            time.sleep(3)
            connection.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 40\r\n\r\n")
            try:
                for _ in range(40):
                    time.sleep(1)
                    connection.sendall(b" ")
            except OSError:
                pass

    threading.Thread(target=serve, daemon=True).start()
    start = time.monotonic()
    data, reason = versions.fetch_json("http://127.0.0.1:%d%s" % (port, PATH), versions.AXONOPS_MAX_BYTES)
    seconds = time.monotonic() - start
    server.close()
    assert data is None
    assert reason == "no answer within 5 seconds"
    assert 4.9 <= seconds <= 5.5
