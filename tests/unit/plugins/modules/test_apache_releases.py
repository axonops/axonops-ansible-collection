"""The apache_releases module, run through Ansible against a stub releases.json."""
import json
import pathlib
import socket
import time

import pytest

PATH = "/json/foundation/releases.json"
FIXTURE = pathlib.Path(__file__).resolve().parents[2] / "fixtures" / "apache_releases.json"
BODY = json.loads(FIXTURE.read_text())
LINES = {
    "cassandra": {"3.11": "3.11.19", "4.0": "4.0.21", "4.1": "4.1.12", "5.0": "5.0.9"},
    "kafka": {"4.0": "4.0.2", "4.1": "4.1.2", "4.2": "4.2.2", "4.3": "4.3.2", "4.4": "4.4.0"},
}


@pytest.fixture
def fetch(run_playbook, tmp_path):
    """Run the module and return its registered result and the time it took."""

    def run(url, enabled=True, projects=None, check_mode=False, env=None):
        result_file = tmp_path / "result.json"
        arguments = {"url": "{{ url }}", "enabled": "{{ enabled }}"}
        if projects is not None:
            arguments["projects"] = "{{ projects }}"
        tasks = [
            {"ansible.builtin.set_fact": {"started": "{{ now(fmt='%s.%f') }}"}},
            {"axonops.axonops.apache_releases": arguments, "register": "fetched", "check_mode": check_mode},
            {"ansible.builtin.set_fact": {"finished": "{{ now(fmt='%s.%f') }}"}},
            {"ansible.builtin.copy": {"dest": str(result_file), "content": "{{ {"
                                      "'fetched': fetched, 'seconds': finished | float - started | float"
                                      "} | to_json }}"},
             "check_mode": False},
        ]
        code, output = run_playbook(tasks, {"url": url, "enabled": enabled, "projects": projects}, env)
        assert code == 0, output
        return json.loads(result_file.read_text()), output

    return run


def serve(api, body, status=200):
    api.responses[PATH] = (status, body)
    return api.url + PATH


def closed_port_url():
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        return "http://127.0.0.1:%d%s" % (unused.getsockname()[1], PATH)


def assert_not_checked(fetched, reason):
    assert fetched["checked"] is False
    assert fetched["changed"] is False
    assert "failed" not in fetched or fetched["failed"] is False
    assert fetched["releases"] == {}
    assert reason in fetched["reason"]


def test_returns_lines_per_project(api, fetch):
    result, _ = fetch(serve(api, BODY))
    fetched = result["fetched"]
    assert fetched["checked"] is True
    assert fetched["reason"] == ""
    assert fetched["changed"] is False
    assert fetched["releases"] == LINES


def test_projects_option(api, fetch):
    result, _ = fetch(serve(api, BODY), projects=["kafka"])
    assert result["fetched"]["releases"] == {"kafka": LINES["kafka"]}


def test_output_has_no_raw_body(api, fetch):
    result, output = fetch(serve(api, BODY))
    assert not {"body", "content", "data", "json", "raw"} & set(result["fetched"])
    text = json.dumps(result["fetched"])
    for name in ("Cassandra-6.0-alpha2", "Cassandra-Java-Driver-4.19.0", "Accumulo-2.1.3", "2026-08-07"):
        assert name not in text
        assert name not in output


def test_missing_project(api, fetch):
    result, _ = fetch(serve(api, {"cassandra": BODY["cassandra"]}))
    assert result["fetched"]["checked"] is True
    assert result["fetched"]["releases"] == {"cassandra": LINES["cassandra"], "kafka": {}}


@pytest.mark.parametrize("value", [["Kafka-4.4.0"], "Kafka-4.4.0", None, 4])
def test_project_not_object(api, fetch, value):
    result, _ = fetch(serve(api, {"cassandra": BODY["cassandra"], "kafka": value}))
    assert result["fetched"]["checked"] is True
    assert result["fetched"]["releases"] == {"cassandra": LINES["cassandra"], "kafka": {}}


@pytest.mark.parametrize("body, reason", [
    ("[]", "response is not a JSON object"),
    ('"text"', "response is not a JSON object"),
    ("null", "response is not a JSON object"),
    ("<html><body>Index of /</body></html>", "response is not JSON"),
    ('{"cassandra": ', "response is not JSON"),
])
def test_non_object_response(api, fetch, body, reason):
    result, _ = fetch(serve(api, body))
    assert_not_checked(result["fetched"], reason)
    assert result["fetched"]["reason"] == reason


@pytest.mark.parametrize("status", [404, 500])
def test_http_error(api, fetch, status):
    result, _ = fetch(serve(api, "error", status))
    assert_not_checked(result["fetched"], "HTTP %d" % status)


def test_timeout(api, fetch):
    def slow(request):
        time.sleep(10)
        return BODY

    result, _ = fetch(serve(api, slow))
    assert_not_checked(result["fetched"], "no answer within 5 seconds")
    # The module's own time for the fetch. The wall clock also counts Ansible and the module start.
    assert 4.9 <= result["fetched"]["elapsed"] <= 5.5
    assert result["seconds"] < 15


def test_unreachable(fetch):
    result, _ = fetch(closed_port_url())
    assert_not_checked(result["fetched"], "refused")


def test_body_too_large(api, fetch):
    result, _ = fetch(serve(api, '{"a": "%s"}' % ("x" * 10 * 1024 * 1024)))
    assert_not_checked(result["fetched"], "response is larger than 10 MB")


def test_body_under_limit(api, fetch):
    # A body over the 1 MB limit of the AxonOps check is still read.
    body = dict(BODY, padding={"Padding-%d" % number: "x" * 100 for number in range(20000)})
    result, _ = fetch(serve(api, body))
    assert result["fetched"]["checked"] is True
    assert result["fetched"]["releases"] == LINES


def test_disabled_makes_no_request(api, fetch):
    result, _ = fetch(serve(api, BODY), enabled=False)
    assert_not_checked(result["fetched"], "turned off")
    assert api.requests == []


def test_request_is_bare(api, fetch, tmp_path):
    netrc = tmp_path / "netrc"
    netrc.write_text("machine 127.0.0.1 login someone password netrc-secret-7a3c\n")
    netrc.chmod(0o600)
    _, output = fetch(serve(api, BODY), env={"NETRC": str(netrc)})
    [request] = api.requests
    assert request["method"] == "GET"
    assert request["path"] == PATH
    assert "?" not in request["path"]
    assert request["body"] == ""
    headers = {name.lower(): value for name, value in request["headers"].items()}
    assert "cookie" not in headers
    assert "authorization" not in headers
    assert headers["user-agent"] == "ansible-httpget"
    assert "netrc-secret-7a3c" not in output


def test_check_mode(api, fetch):
    result, _ = fetch(serve(api, BODY), check_mode=True)
    assert result["fetched"]["checked"] is True
    assert result["fetched"]["changed"] is False
    assert result["fetched"]["releases"] == LINES
    assert len(api.requests) == 1


def test_redirect_is_not_followed(api, fetch):
    api.responses[PATH] = (301, "", {"Location": api.url + "/landed"})
    api.responses["/landed"] = (200, BODY)
    result, _ = fetch(api.url + PATH)
    assert_not_checked(result["fetched"], "HTTP 301")
    assert [request["path"] for request in api.requests] == [PATH]


def test_other_scheme_refused(fetch):
    result, _ = fetch("file:///etc/hosts")
    assert_not_checked(result["fetched"], "the URL must start with https:// or http://")


def test_userinfo_url_refused_and_not_shown(api, fetch):
    url = api.url.replace("http://", "http://someone:pw-secret-4c5d@") + PATH
    result, output = fetch(url)
    assert_not_checked(result["fetched"], "the URL must not hold a user name or password")
    assert api.requests == []
    assert "pw-secret-4c5d" not in output
    assert "pw-secret-4c5d" not in json.dumps(result)


def test_unexpected_values_dropped(api, fetch):
    body = {"cassandra": {"Cassandra-5.0.9": "", "Cassandra-5.0.99\n\x1b[31mWARNING: fake line\x1b[0m": "",
                          "Cassandra-{{ lookup('env', 'HOME') }}": ""},
            "kafka": {"Kafka-4.4.0": ""}}
    result, output = fetch(serve(api, body))
    assert result["fetched"]["releases"] == {"cassandra": {"5.0": "5.0.9"}, "kafka": {"4.4": "4.4.0"}}
    assert "fake line" not in json.dumps(result["fetched"]["releases"])


@pytest.mark.parametrize("url", ["ftp://someone:pw-secret-7e6f@127.0.0.1/x", "someone:pw-secret-7e6f@127.0.0.1/x",
                                 "file://someone:pw-secret-7e6f@localhost/etc/hosts"])
def test_any_url_with_an_at_sign_is_not_shown(fetch, url):
    result, output = fetch(url)
    assert result["fetched"]["checked"] is False
    assert result["fetched"]["releases"] == {}
    assert "pw-secret-7e6f" not in output
    assert "pw-secret-7e6f" not in json.dumps(result)


@pytest.mark.parametrize("url", ["ftp://someone:pw-secret-7e6f@127.0.0.1/x", "someone:pw-secret-7e6f@127.0.0.1/x",
                                 "https://someone:pw-secret-7e6f@127.0.0.1/x"])
def test_module_arguments_hide_a_url_with_an_at_sign(tmp_path, url):
    # Run the module file directly: ansible-core before 2.19 returns the module arguments as "invocation".
    import os
    import subprocess
    import sys

    from conftest import COLLECTIONS_ROOT

    args = tmp_path / "args.json"
    args.write_text(json.dumps({"ANSIBLE_MODULE_ARGS": {"url": url}}))
    result = subprocess.run(
        [sys.executable, "-m", "ansible_collections.axonops.axonops.plugins.modules.apache_releases", str(args)],
        capture_output=True, text=True, check=False, timeout=60,
        env={**os.environ, "PYTHONPATH": str(COLLECTIONS_ROOT)})
    assert '"checked": false' in result.stdout
    assert "pw-secret-7e6f" not in result.stdout + result.stderr


def test_elapsed_is_returned(api, fetch):
    result, _ = fetch(serve(api, BODY))
    assert isinstance(result["fetched"]["elapsed"], float)
    assert 0 <= result["fetched"]["elapsed"] < 5
    assert result["fetched"]["elapsed"] == round(result["fetched"]["elapsed"], 2)


def test_elapsed_is_zero_when_disabled(api, fetch):
    result, _ = fetch(serve(api, BODY), enabled=False)
    assert result["fetched"]["elapsed"] == 0
