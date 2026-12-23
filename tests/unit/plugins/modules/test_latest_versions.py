"""The latest_versions module, run through Ansible against a stub version service."""
import json
import socket
import time

import pytest

PATH = "/api/public/versions"
BODY = {"axon-agent": "2.0.36", "axon-dash": "2.1.0", "axon-server": "2.1.0",
        "cassandra-agent": "1.1.2", "kafka-agent": "1.1.0"}


@pytest.fixture
def fetch(run_playbook, tmp_path):
    """Run the module, then compare the pinned versions with the axonops_version_results filter."""

    def run(url, pinned=None, enabled=True, check_mode=False, env=None):
        result_file = tmp_path / "result.json"
        tasks = [
            {"ansible.builtin.set_fact": {"started": "{{ now(fmt='%s.%f') }}"}},
            {"axonops.axonops.latest_versions": {"url": "{{ url }}", "enabled": "{{ enabled }}"},
             "register": "fetched", "check_mode": check_mode},
            {"ansible.builtin.set_fact": {"finished": "{{ now(fmt='%s.%f') }}"}},
            {"ansible.builtin.copy": {"dest": str(result_file), "content": "{{ {"
                                      "'fetched': fetched, 'seconds': finished | float - started | float,"
                                      "'results': pinned | axonops.axonops.axonops_version_results("
                                      "fetched.versions, {})} | to_json }}"},
             "check_mode": False},
        ]
        packages = [{"package": package, "pinned": version, "variable": "v"}
                    for package, version in (pinned or {}).items()]
        code, output = run_playbook(tasks, {"url": url, "enabled": enabled, "pinned": packages}, env)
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
    assert fetched["versions"] == {}
    assert reason in fetched["reason"]


def test_newer(api, fetch):
    result, _ = fetch(serve(api, BODY), {"axon-agent": "2.0.30"})
    assert result["fetched"]["checked"] is True
    assert result["fetched"]["reason"] == ""
    assert result["fetched"]["changed"] is False
    assert result["fetched"]["versions"] == BODY
    agent = result["results"]["axon-agent"]
    assert agent["latest"] == "2.0.36"
    assert agent["upgrade_available"] is True
    assert agent["status"] == "upgrade_available"


def test_equal(api, fetch):
    result, _ = fetch(serve(api, BODY), {"axon-agent": "2.0.36", "axon-cassandra4.1-agent": "1.1.2"})
    for entry in result["results"].values():
        assert entry["upgrade_available"] is False
        assert entry["status"] == "up_to_date"


def test_older(api, fetch):
    result, _ = fetch(serve(api, BODY), {"axon-agent": "2.0.40"})
    assert result["results"]["axon-agent"]["upgrade_available"] is False


@pytest.mark.parametrize("version", ["0.0.0", "1.0.0"])
def test_dev_build_version(api, fetch, version):
    result, _ = fetch(serve(api, BODY), {"axon-agent": version, "axon-kafka3-agent": version})
    for entry in result["results"].values():
        assert entry["upgrade_available"] is False


def test_malformed_version(api, fetch):
    result, _ = fetch(serve(api, {"axon-agent": "latest"}), {"axon-agent": "2.0.30"})
    assert result["fetched"]["versions"] == {}
    assert result["results"]["axon-agent"]["upgrade_available"] is False
    assert result["results"]["axon-agent"]["status"] == "unknown"


def test_missing_key(api, fetch):
    result, _ = fetch(serve(api, {"axon-dash": "2.1.1"}), {"axon-agent": "2.0.30", "axon-dash": "2.1.0"})
    assert result["results"]["axon-agent"]["latest"] == ""
    assert result["results"]["axon-agent"]["status"] == "unknown"
    assert result["results"]["axon-dash"]["upgrade_available"] is True


def test_non_string_values_ignored(api, fetch):
    result, _ = fetch(serve(api, {"axon-agent": 2, "axon-dash": None, "axon-server": " 2.1.0 "}))
    assert result["fetched"]["checked"] is True
    assert result["fetched"]["versions"] == {"axon-server": "2.1.0"}


@pytest.mark.parametrize("body, reason", [
    ("[]", "response is not a JSON object"),
    ('"text"', "response is not a JSON object"),
    ("null", "response is not a JSON object"),
    ("<html>", "response is not JSON"),
    ('{"axon-agent": ', "response is not JSON"),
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

    result, _ = fetch(serve(api, slow), {"axon-agent": "2.0.30"})
    assert_not_checked(result["fetched"], "no answer within 5 seconds")
    # The module's own time for the fetch. The wall clock also counts Ansible and the module start.
    assert 4.9 <= result["fetched"]["elapsed"] <= 5.5
    assert result["seconds"] < 15
    assert result["results"]["axon-agent"]["upgrade_available"] is False


def test_unreachable(fetch):
    result, _ = fetch(closed_port_url())
    assert_not_checked(result["fetched"], "refused")


def test_oversize(api, fetch):
    result, _ = fetch(serve(api, '{"a": "%s"}' % ("x" * 1024 * 1024)))
    assert_not_checked(result["fetched"], "response is larger than 1 MB")


def test_disabled_makes_no_request(api, fetch):
    result, _ = fetch(serve(api, BODY), enabled=False)
    assert_not_checked(result["fetched"], "turned off")
    assert api.requests == []


def test_request_is_bare(api, fetch, tmp_path):
    netrc = tmp_path / "netrc"
    netrc.write_text("machine 127.0.0.1 login someone password netrc-secret-1f2e\n")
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
    assert "netrc-secret-1f2e" not in output


def test_check_mode(api, fetch):
    result, _ = fetch(serve(api, BODY), check_mode=True)
    assert result["fetched"]["checked"] is True
    assert result["fetched"]["changed"] is False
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
    url = api.url.replace("http://", "http://someone:pw-secret-9a8b@") + PATH
    result, output = fetch(url)
    assert_not_checked(result["fetched"], "the URL must not hold a user name or password")
    assert api.requests == []
    assert "pw-secret-9a8b" not in output
    assert "pw-secret-9a8b" not in json.dumps(result)


def test_unexpected_values_dropped(api, fetch):
    result, output = fetch(serve(api, {"axon-agent": "9.9.9\n\x1b[31mWARNING: fake line\x1b[0m",
                                       "axon-server": "2.1.1", "other": "1.0.0"}), {"axon-agent": "2.0.30"})
    assert result["fetched"]["versions"] == {"axon-server": "2.1.1"}
    assert result["results"]["axon-agent"]["status"] == "unknown"


@pytest.mark.parametrize("url", ["ftp://someone:pw-secret-9a8b@127.0.0.1/x", "someone:pw-secret-9a8b@127.0.0.1/x",
                                 "file://someone:pw-secret-9a8b@localhost/etc/hosts"])
def test_any_url_with_an_at_sign_is_not_shown(fetch, url):
    result, output = fetch(url)
    assert result["fetched"]["checked"] is False
    assert "pw-secret-9a8b" not in output
    assert "pw-secret-9a8b" not in json.dumps(result)


@pytest.mark.parametrize("url", ["ftp://someone:pw-secret-9a8b@127.0.0.1/x", "someone:pw-secret-9a8b@127.0.0.1/x",
                                 "https://someone:pw-secret-9a8b@127.0.0.1/x"])
def test_module_arguments_hide_a_url_with_an_at_sign(tmp_path, url):
    # Run the module file directly: ansible-core before 2.19 returns the module arguments as "invocation".
    import os
    import subprocess
    import sys

    from conftest import COLLECTIONS_ROOT

    args = tmp_path / "args.json"
    args.write_text(json.dumps({"ANSIBLE_MODULE_ARGS": {"url": url}}))
    result = subprocess.run(
        [sys.executable, "-m", "ansible_collections.axonops.axonops.plugins.modules.latest_versions", str(args)],
        capture_output=True, text=True, check=False, timeout=60,
        env={**os.environ, "PYTHONPATH": str(COLLECTIONS_ROOT)})
    assert '"checked": false' in result.stdout
    assert "pw-secret-9a8b" not in result.stdout + result.stderr


def test_elapsed_is_returned(api, fetch):
    result, _ = fetch(serve(api, BODY))
    assert isinstance(result["fetched"]["elapsed"], float)
    assert 0 <= result["fetched"]["elapsed"] < 5
    assert result["fetched"]["elapsed"] == round(result["fetched"]["elapsed"], 2)


def test_elapsed_is_zero_when_disabled(api, fetch):
    result, _ = fetch(serve(api, BODY), enabled=False)
    assert result["fetched"]["elapsed"] == 0
