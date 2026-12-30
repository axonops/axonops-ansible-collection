"""The Apache entry points of the version_check role on three local hosts, against a stub releases.json."""
import json
import os
import pathlib
import subprocess
import sys
import time

import pytest

from conftest import COLLECTIONS_ROOT

PATH = "/json/foundation/releases.json"
HOSTS = ("h1", "h2", "h3")
BODY = {"cassandra": {"Cassandra-4.1.12": "", "Cassandra-5.0.9": ""}, "kafka": {"Kafka-4.4.1": ""}}
WARNING = "WARNING: Apache Cassandra 4.1.10 is pinned (cassandra_version), but the latest 4.1 release is 4.1.12."


@pytest.fixture
def run_plays(tmp_path):
    """Run plays on h1, h2 and h3 (local connections) and return the exit code, the output and each host's result."""

    def run(plays):
        inventory = tmp_path / "hosts.ini"
        # The symlinks are looked for in an empty folder, so nothing counts as installed.
        inventory.write_text("[nodes]\n%s\n[nodes:vars]\nansible_connection=local\nansible_python_interpreter=%s\n"
                             "cassandra_install_root=%s\nkafka_install_root=%s\n"
                             % ("\n".join(HOSTS), sys.executable, tmp_path / "none", tmp_path / "none"))
        save = {"name": "Save the result", "ansible.builtin.copy": {
            "dest": str(tmp_path) + "/{{ inventory_hostname }}.json",
            "content": "{{ {'latest': apache_latest_releases | default({}),"
                       " 'results': apache_version_check_results | default({})} | to_json }}"}}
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


def check(when=None, component="cassandra", pinned="4.1.10", **variables):
    task = {"name": "Check", "ansible.builtin.include_role": {
        "name": "axonops.axonops.version_check", "tasks_from": "apache", "apply": {"tags": ["always"]}},
        "vars": {"version_check_component": component, "version_check_pinned": pinned}}
    if when:
        task["when"] = when
    return {"vars": variables, "tasks": [task]}


def test_one_request_for_all_hosts_and_both_components(api, run_plays):
    api.responses[PATH] = (200, BODY)
    plays = [check(apache_version_check_url=api.url + PATH),
             check(component="kafka", pinned="4.4.0", apache_version_check_url=api.url + PATH)]
    code, output, results = run_plays(plays)
    assert code == 0, output
    assert len(api.requests) == 1
    assert output.count('"msg": "%s"' % WARNING) == 3
    assert output.count('"msg": "WARNING: Apache Kafka 4.4.0 is pinned (kafka_version), '
                        'but the latest 4.4 release is 4.4.1."') == 3
    for host in HOSTS:
        assert results[host]["results"]["cassandra"]["newer_line"] == "5.0"
        assert results[host]["results"]["kafka"]["upgrade_available"] is True


def test_first_host_skips_the_include(api, run_plays):
    api.responses[PATH] = (200, BODY)
    play = check(when="inventory_hostname != 'h1'", apache_version_check_url=api.url + PATH,
                 apache_version_check_fail_on_outdated=True)
    code, output, results = run_plays([play])
    assert len(api.requests) == 1
    assert code != 0, output
    assert "fatal: [h1]" not in output
    for host in ("h2", "h3"):
        assert 'fatal: [%s]: FAILED! => {\n    "changed": false,\n    "msg": "%s Set ' \
               'apache_version_check_fail_on_outdated: false to allow it."' % (host, WARNING) in output


def test_first_host_failed_earlier(api, run_plays):
    api.responses[PATH] = (200, BODY)
    play = check(apache_version_check_url=api.url + PATH)
    play["tasks"].insert(0, {"name": "Fail h1", "ansible.builtin.fail": {}, "when": "inventory_hostname == 'h1'"})
    _, output, results = run_plays([play])
    assert len(api.requests) == 1
    assert results["h2"]["latest"]["checked"] is True
    assert results["h3"]["latest"]["checked"] is True


def test_free_strategy(api, run_plays):
    api.responses[PATH] = (200, BODY)
    play = check(apache_version_check_url=api.url + PATH)
    play["strategy"] = "free"
    code, output, results = run_plays([play])
    assert code == 0, output
    assert len(api.requests) == 1
    assert all(results[host]["latest"]["checked"] is True for host in HOSTS)


def test_check_host_not_in_inventory(api, run_plays):
    api.responses[PATH] = (200, BODY)
    play = check(apache_version_check_url=api.url + PATH, apache_version_check_host="nohost.invalid",
                 apache_version_check_fail_on_outdated=True)
    play["serial"] = 1
    code, output, results = run_plays([play])
    assert code == 0, output
    assert api.requests == []
    assert "UNREACHABLE" not in output
    assert "apache_version_check_host nohost.invalid is not in the inventory" in output
    assert all(results[host]["latest"]["checked"] is False for host in HOSTS)


def test_url_with_a_password_is_not_used_or_shown(api, run_plays):
    url = api.url.replace("http://", "http://someone:pw-secret-4c5d@") + PATH
    code, output, results = run_plays([check(apache_version_check_url=url)])
    assert code == 0, output
    assert api.requests == []
    assert output.count("Could not check the latest Apache releases at the configured URL: the URL must not hold "
                        "a user name or password. No Apache version hints are shown.") == 1
    assert "pw-secret-4c5d" not in output
    assert "pw-secret-4c5d" not in json.dumps(results)


def test_turned_off_makes_no_request_and_prints_nothing(api, run_plays):
    api.responses[PATH] = (200, BODY)
    code, output, results = run_plays([check(apache_version_check_url=api.url + PATH,
                                             apache_version_check_enabled=False)])
    assert code == 0, output
    assert api.requests == []
    assert "WARNING: Apache" not in output
    assert "INFO: A newer Apache" not in output
    assert "Could not check the latest Apache releases" not in output
    assert all(results[host]["results"] == {} for host in HOSTS)


def test_free_strategy_with_a_late_first_host(api, run_plays):
    # h2 arrives first and fetches. h3 arrives while the request runs, h1 after it.
    def slow(request):
        time.sleep(2)
        return BODY

    api.responses[PATH] = (200, slow)
    play = check(apache_version_check_url=api.url + PATH)
    play["strategy"] = "free"
    play["tasks"].insert(0, {"name": "Stagger the hosts", "ansible.builtin.wait_for": {
        "timeout": "{{ {'h1': 4, 'h2': 0, 'h3': 1}[inventory_hostname] }}"}})
    code, output, results = run_plays([play])
    assert code == 0, output
    assert len(api.requests) == 1
    assert all(results[host]["latest"]["checked"] is True for host in HOSTS), results
    assert output.count('"msg": "%s"' % WARNING) == 3


def test_free_strategy_with_the_axonops_check_alongside(api, run_plays):
    # Under strategy free, h1 is still in the AxonOps check while h2 and h3 reach
    # the Apache check. Only hosts in the Apache check choose its fetching host.
    api.responses[PATH] = (200, BODY)
    api.responses["/api/public/versions"] = (200, {"axon-agent": "2.0.36"})
    axonops = {"name": "AxonOps check", "ansible.builtin.include_role": {
        "name": "axonops.axonops.version_check", "tasks_from": "axonops", "apply": {"tags": ["always"]}},
        "vars": {"version_check_packages": [{"package": "axon-agent", "pinned": "2.0.30",
                                             "variable": "axon_agent_version"}],
                 "axonops_version_check_url": api.url + "/api/public/versions"},
        "when": "inventory_hostname == 'h1'"}
    play = check(apache_version_check_url=api.url + PATH)
    play["strategy"] = "free"
    play["tasks"].insert(0, axonops)
    code, output, results = run_plays([play])
    assert code == 0, output
    assert len([r for r in api.requests if r["path"] == PATH]) == 1, api.requests
    assert all(results[host]["latest"]["checked"] is True for host in HOSTS), results


def test_rescued_failure_leaves_no_mark(api, run_plays):
    # The first include fails on h1 inside the fetch tasks and the play rescues it.
    # The next include skips h1. It must still make the request.
    api.responses[PATH] = (200, BODY)
    first = check(apache_version_check_url=api.url + PATH)["tasks"][0]
    first["vars"]["_version_check_apache_host_known"] = (
        "{{ not_defined_anywhere if inventory_hostname == 'h1' else true }}")
    play = {"vars": {"apache_version_check_url": api.url + PATH}, "tasks": [
        {"name": "First include", "block": [first],
         "rescue": [{"name": "Rescued", "ansible.builtin.debug": {"msg": "rescued"}}]},
        check(when="inventory_hostname != 'h1'")["tasks"][0],
    ]}
    code, output, results = run_plays([play])
    assert code == 0, output
    assert "rescued" in output
    assert len(api.requests) == 1
    assert results["h2"]["latest"]["checked"] is True
    assert results["h3"]["latest"]["checked"] is True
