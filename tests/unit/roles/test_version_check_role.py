"""The version_check role on three local hosts, against a stub version service."""
import json
import os
import pathlib
import subprocess
import sys
import time

import pytest

from conftest import COLLECTIONS_ROOT

PATH = "/api/public/versions"
HOSTS = ("h1", "h2", "h3")
AGENT = [{"package": "axon-agent", "pinned": "2.0.30", "variable": "axon_agent_version"}]


@pytest.fixture
def run_plays(tmp_path):
    """Run plays on h1, h2 and h3 (local connections) and return the exit code, the output and each host's result."""

    def run(plays):
        inventory = tmp_path / "hosts.ini"
        inventory.write_text("[nodes]\n%s\n[nodes:vars]\nansible_connection=local\nansible_python_interpreter=%s\n"
                             % ("\n".join(HOSTS), sys.executable))
        save = {"name": "Save the result", "ansible.builtin.copy": {
            "dest": str(tmp_path) + "/{{ inventory_hostname }}.json",
            "content": "{{ axonops_latest_versions | default({}) | to_json }}"}}
        for play in plays:
            play.setdefault("hosts", "nodes")
            play.setdefault("gather_facts", False)
            play["tasks"] = play["tasks"] + [save]
        (tmp_path / "play.yml").write_text(json.dumps(plays))
        result = subprocess.run(
            [str(pathlib.Path(sys.executable).parent / "ansible-playbook"), "-vvv", "-i", str(inventory), "play.yml"],
            capture_output=True, text=True, check=False, timeout=300, cwd=tmp_path,
            env={
                **{k: v for k, v in os.environ.items() if not k.startswith("AXONOPS_")},
                "ANSIBLE_COLLECTIONS_PATH": str(COLLECTIONS_ROOT),
                "ANSIBLE_LOCALHOST_WARNING": "false",
                "ANSIBLE_LOCAL_TEMP": str(tmp_path / "local"),
                "ANSIBLE_REMOTE_TEMP": str(tmp_path / "remote"),
                "ANSIBLE_NOCOLOR": "1",
                "no_proxy": "127.0.0.1",
            })
        results = {}
        for host in HOSTS:
            saved = tmp_path / (host + ".json")
            results[host] = json.loads(saved.read_text()) if saved.exists() else None
        return result.returncode, result.stdout + result.stderr, results

    return run


def check(when=None, **variables):
    task = {"name": "Check", "ansible.builtin.include_role": {
        "name": "axonops.axonops.version_check", "tasks_from": "axonops", "apply": {"tags": ["always"]}},
        "vars": {"version_check_packages": AGENT}}
    if when:
        task["when"] = when
    return {"vars": variables, "tasks": [task]}


def test_first_host_skips_the_include(api, run_plays):
    api.responses[PATH] = (200, {"axon-agent": "2.0.36"})
    play = check(when="inventory_hostname != 'h1'", axonops_version_check_url=api.url + PATH,
                 axonops_version_check_fail_on_outdated=True)
    code, output, _ = run_plays([play])
    assert len(api.requests) == 1
    assert code != 0, output
    assert "fatal: [h1]" not in output
    for host in ("h2", "h3"):
        assert 'fatal: [%s]: FAILED! => {\n    "changed": false,\n    "msg": "WARNING: axon-agent 2.0.30 is pinned ' \
               '(axon_agent_version), but the latest release is 2.0.36. Set axonops_version_check_fail_on_outdated: ' \
               'false to allow it."' % host in output


def test_first_host_skips_the_include_and_warns(api, run_plays):
    api.responses[PATH] = (200, {"axon-agent": "2.0.36"})
    code, output, results = run_plays([check(when="inventory_hostname != 'h1'",
                                             axonops_version_check_url=api.url + PATH)])
    assert code == 0, output
    assert len(api.requests) == 1
    assert results["h1"] == {}
    assert results["h2"]["checked"] is True
    assert results["h3"]["checked"] is True


def test_first_host_failed_earlier(api, run_plays):
    api.responses[PATH] = (200, {"axon-agent": "2.0.36"})
    play = check(axonops_version_check_url=api.url + PATH)
    play["tasks"].insert(0, {"name": "Fail h1", "ansible.builtin.fail": {}, "when": "inventory_hostname == 'h1'"})
    _, output, results = run_plays([play])
    assert len(api.requests) == 1
    assert results["h2"]["checked"] is True
    assert results["h3"]["checked"] is True


def test_free_strategy(api, run_plays):
    api.responses[PATH] = (200, {"axon-agent": "2.0.36"})
    play = check(axonops_version_check_url=api.url + PATH)
    play["strategy"] = "free"
    code, output, results = run_plays([play])
    assert code == 0, output
    assert len(api.requests) == 1
    assert all(results[host]["checked"] is True for host in HOSTS)


def test_check_host_not_in_inventory(api, run_plays):
    api.responses[PATH] = (200, {"axon-agent": "2.0.36"})
    play = check(axonops_version_check_url=api.url + PATH, axonops_version_check_host="nohost.invalid",
                 axonops_version_check_fail_on_outdated=True)
    play["serial"] = 1
    code, output, results = run_plays([play])
    assert code == 0, output
    assert api.requests == []
    assert "UNREACHABLE" not in output
    assert "axonops_version_check_host nohost.invalid is not in the inventory" in output
    assert all(results[host]["checked"] is False for host in HOSTS)


def test_url_with_a_password_is_not_used_or_shown(api, run_plays):
    url = api.url.replace("http://", "http://someone:pw-secret-9a8b@") + PATH
    code, output, results = run_plays([check(axonops_version_check_url=url)])
    assert code == 0, output
    assert api.requests == []
    assert ("Could not check the latest AxonOps versions at the configured URL: "
            "the URL must not hold a user name or password.") in output
    assert "pw-secret-9a8b" not in output
    assert "pw-secret-9a8b" not in json.dumps(results)


def test_unexpected_values_never_reach_the_messages(api, run_plays):
    api.responses[PATH] = (200, {"axon-agent": "9.9.9\n\x1b[31mWARNING: fake line\x1b[0m"})
    code, output, results = run_plays([check(axonops_version_check_url=api.url + PATH)])
    assert code == 0, output
    assert "fake line" not in output
    assert "\x1b[31m" not in output
    assert results["h1"]["versions"] == {}


def test_free_strategy_with_a_late_first_host(api, run_plays):
    # h2 arrives first and fetches. h3 arrives while the request runs, h1 after it.
    def slow(request):
        time.sleep(2)
        return {"axon-agent": "2.0.36"}

    api.responses[PATH] = (200, slow)
    play = check(axonops_version_check_url=api.url + PATH)
    play["strategy"] = "free"
    play["tasks"].insert(0, {"name": "Stagger the hosts", "ansible.builtin.wait_for": {
        "timeout": "{{ {'h1': 4, 'h2': 0, 'h3': 1}[inventory_hostname] }}"}})
    code, output, results = run_plays([play])
    assert code == 0, output
    assert len(api.requests) == 1
    assert all(results[host]["checked"] is True for host in HOSTS), results
    assert output.count("WARNING: axon-agent 2.0.30 is pinned (axon_agent_version), "
                        "but the latest release is 2.0.36.") >= 3


def test_rescued_failure_leaves_no_mark(api, run_plays):
    # The first include fails on h1 inside the fetch tasks and the play rescues it.
    # The next include skips h1. It must still make the request.
    api.responses[PATH] = (200, {"axon-agent": "2.0.36"})
    first = check(axonops_version_check_url=api.url + PATH)["tasks"][0]
    first["vars"]["_version_check_host_known"] = "{{ not_defined_anywhere if inventory_hostname == 'h1' else true }}"
    play = {"vars": {"axonops_version_check_url": api.url + PATH}, "tasks": [
        {"name": "First include", "block": [first],
         "rescue": [{"name": "Rescued", "ansible.builtin.debug": {"msg": "rescued"}}]},
        check(when="inventory_hostname != 'h1'")["tasks"][0],
    ]}
    code, output, results = run_plays([play])
    assert code == 0, output
    assert "rescued" in output
    assert len(api.requests) == 1
    assert results["h2"]["checked"] is True
    assert results["h3"]["checked"] is True
