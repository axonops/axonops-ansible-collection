"""No module may print a secret, whatever happens to the request."""
import importlib
import json

import pytest

NEW = "new-secret-41d8"
OLD = "old-secret-9b07"
TOKEN = "cloud-token-5f1c"
INTEGRATIONS = "/api/v1/integrations/org/cassandra/cl"

# module: (secret argument, other arguments, API type, stored parameters)
INTEGRATION_MODULES = {
    "slack_integration": (
        "webhook_url", {"channel": "c"}, "slack",
        {"url": OLD, "channel": "c", "axondashUrl": "u"}),
    "teams_integration": (
        "webhook_url", {}, "microsoft_teams", {"webHookURL": OLD}),
    "pagerduty_integration": (
        "integration_key", {}, "pagerduty", {"integration_key": OLD}),
    "opsgenie_integration": (
        "opsgenie_key", {}, "opsgenie", {"opsgenie_key": OLD}),
    "servicenow_integration": (
        "password", {"instance_name": "i", "user": "u"}, "servicenow",
        {"instance_name": "i", "user": "u", "password": OLD}),
}
COMMON = {"org": "org", "cluster": "cl", "auth_token": TOKEN}


def assert_no_secret(output):
    for secret in (NEW, OLD, TOKEN):
        assert secret not in output


def integration_args(api, module):
    secret_argument, extra, _, _ = INTEGRATION_MODULES[module]
    return {**COMMON, "base_url": api.url, "name": "n", secret_argument: NEW, **extra}


def store_integration(api, module, secret=OLD):
    _, _, api_type, params = INTEGRATION_MODULES[module]
    params = {k: secret if v == OLD else v for k, v in params.items()}
    api.responses[("GET", INTEGRATIONS)] = (
        200, {"Definitions": [{"ID": "1", "Type": api_type, "Params": {"name": "n", **params}}]})


SECRET_ARGUMENTS = [
    *((module, argument) for module in INTEGRATION_MODULES for argument in ("auth_token", "api_token", "password")),
    *((module, spec[0]) for module, spec in INTEGRATION_MODULES.items()),
    ("backup", "s3_secret_access_key"), ("backup", "ssh_pass"), ("backup", "azure_key"),
    ("commitlog_archive", "s3_secret_access_key"), ("commitlog_archive", "ssh_pass"),
]


@pytest.mark.parametrize("module, argument", sorted(set(SECRET_ARGUMENTS)))
def test_secret_arguments_have_no_log(monkeypatch, module, argument):
    plugin = importlib.import_module(f"ansible_collections.axonops.axonops.plugins.modules.{module}")
    specs = []

    def record(*args, **kwargs):
        specs.append(kwargs["argument_spec"])
        raise SystemExit

    monkeypatch.setattr(plugin, "AnsibleModule", record)
    with pytest.raises(SystemExit):
        plugin.run_module()
    assert specs[0][argument]["no_log"] is True


@pytest.mark.parametrize("module", INTEGRATION_MODULES)
def test_failed_request_hides_secrets(api, run_module, module):
    api.responses[("GET", INTEGRATIONS)] = (200, {})
    api.responses[("POST", INTEGRATIONS)] = (500, lambda request: "server said: " + request["body"])
    code, output = run_module(module, integration_args(api, module))
    assert code != 0
    assert "server said" in output
    assert_no_secret(output)


@pytest.mark.parametrize("module", INTEGRATION_MODULES)
def test_diff_hides_stored_secret(api, run_module, module):
    store_integration(api, module)
    api.responses[("POST", INTEGRATIONS)] = (200, {})
    code, output = run_module(module, integration_args(api, module))
    assert code == 0, output
    assert '"changed": true' in output
    assert "(changed)" in output
    assert_no_secret(output)
    assert NEW in api.requests[-1]["body"]


@pytest.mark.parametrize("module", INTEGRATION_MODULES)
def test_same_secret_is_not_a_change(api, run_module, module):
    store_integration(api, module, secret=NEW)
    args = integration_args(api, module)
    if module == "slack_integration":
        args["axonops_url"] = "u"
    code, output = run_module(module, args)
    assert code == 0, output
    assert '"changed": false' in output
    assert [r["method"] for r in api.requests] == ["GET"]
    assert_no_secret(output)


@pytest.mark.parametrize("module", INTEGRATION_MODULES)
def test_removing_hides_stored_secret(api, run_module, module):
    store_integration(api, module)
    api.responses[("DELETE", INTEGRATIONS + "/1")] = (200, {})
    code, output = run_module(
        module, {**COMMON, "base_url": api.url, "name": "n", "present": False})
    assert code == 0, output
    assert '"changed": true' in output
    assert_no_secret(output)


def test_secret_repeated_in_escaped_json_is_hidden(api, run_module):
    api.responses[("GET", INTEGRATIONS)] = (200, {})
    api.responses[("POST", INTEGRATIONS)] = (
        500, lambda request: "server said: " + request["body"].replace("&", "\\u0026"))
    _, output = run_module("teams_integration", {
        **COMMON, "base_url": api.url, "name": "n", "webhook_url": f"https://example.com/?sp=1&sig={NEW}"})
    assert "server said" in output
    assert_no_secret(output)


BACKUP_REMOTES = {
    "s3": ("s3_secret_access_key", {"s3_region": "r", "s3_access_key_id": "id"}, "secret_access_key"),
    "sftp": ("ssh_pass", {"host": "h", "ssh_user": "u"}, "pass"),
    "azure": ("azure_key", {"azure_account": "a"}, "key"),
}


@pytest.mark.parametrize("remote_type", BACKUP_REMOTES)
@pytest.mark.parametrize("status", [200, 500])
def test_backup_hides_secrets(api, run_module, remote_type, status):
    argument, extra, stored_name = BACKUP_REMOTES[remote_type]
    details = {
        "tag": "t", "RemoteConfig": f"type = {remote_type}\n{stored_name} = {OLD}", "remoteType": remote_type,
        "LocalRetentionDuration": "10d", "remotePath": "p", "RemoteRetentionDuration": "60d", "timeout": "10h",
        "transfers": 1, "tpslimit": 50, "bwlimit": "", "datacenters": ["dc1"], "schedule": True,
        "scheduleExpr": "0 1 * * *"}
    api.responses["/api/v1/cassandraScheduleSnapshot/org/cassandra/cl"] = (
        200, {"ScheduledSnapshots": [{"ID": "1", "Params": [{"BackupDetails": json.dumps(details)}]}]})
    api.responses["/api/v1/nodes/org/cassandra/cl"] = (200, [])
    api.responses["/api/v1/cassandraSnapshot/org/cassandra/cl"] = (
        status, lambda request: "server said: " + request["body"])
    code, output = run_module("backup", {
        **COMMON, "base_url": api.url, "tag": "t", "datacenters": ["dc1"], "remote": True, "remote_path": "p",
        "remote_type": remote_type, argument: NEW, **extra})
    assert (code == 0) == (status == 200), output
    assert "(changed)" in output or status == 500
    assert_no_secret(output)
    assert (api.requests[-1]["method"], api.requests[-1]["path"]) == (
        "POST", "/api/v1/cassandraSnapshot/org/cassandra/cl")


@pytest.mark.parametrize("remote_type", ["s3", "sftp"])
@pytest.mark.parametrize("status", [200, 500])
def test_commitlog_archive_hides_secrets(api, run_module, remote_type, status):
    argument, extra, _ = BACKUP_REMOTES[remote_type]
    path = "/api/v1/cassandraCommitLogsSettings/org/cassandra/cl"
    api.responses[("GET", path)] = (200, [])
    api.responses[("POST", path)] = (status, lambda request: "server said: " + request["body"])
    code, output = run_module("commitlog_archive", {
        **COMMON, "base_url": api.url, "datacenters": ["dc1"], "remote_type": remote_type, argument: NEW, **extra})
    assert (code == 0) == (status == 200), output
    assert_no_secret(output)
    assert NEW in api.requests[-1]["body"]


@pytest.mark.parametrize("env", [
    {"AXONOPS_TOKEN": NEW}, {"AXONOPS_API_TOKEN": NEW}, {"AXONOPS_USERNAME": "alice", "AXONOPS_PASSWORD": NEW}])
def test_credentials_from_the_environment_are_hidden(api, run_module, env):
    api.responses["/api/login"] = (200, {"token": OLD})
    api.responses[("GET", INTEGRATIONS)] = (403, lambda request: "server said: " + str(request["headers"]))
    code, output = run_module(
        "slack_integration",
        {"org": "org", "cluster": "cl", "base_url": api.url, "name": "n", "webhook_url": "w"}, env=env)
    assert code != 0
    assert "server said" in output
    assert_no_secret(output)
