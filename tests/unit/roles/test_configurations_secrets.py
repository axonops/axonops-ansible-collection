"""The configurations role must not print the secrets in its configuration files."""
import json

import pytest

TOKEN = "cloud-token-5f1c"


def integrations(variable, argument, secret):
    return {variable: [{"name": "n-" + secret, argument: "secret-" + secret, "auth_token": "item-token-" + secret}]}


CONFIG = {
    "org/slack_integrations.yml": integrations("axonops_slack_integrations", "webhook_url", "slack-org"),
    "org/cl/slack_integrations.yml": integrations("axonops_slack_integrations", "webhook_url", "slack-cluster"),
    "org/teams_integrations.yml": integrations("axonops_teams_integrations", "webhook_url", "teams-org"),
    "org/cl/teams_integrations.yml": integrations("axonops_teams_integrations", "webhook_url", "teams-cluster"),
    "org/pagerduty_integrations.yml": integrations(
        "axonops_pagerduty_integrations", "integration_key", "pagerduty-org"),
    "org/cl/pagerduty_integrations.yml": integrations(
        "axonops_pagerduty_integrations", "integration_key", "pagerduty-cluster"),
    "org/cl/vault.yml": {"s3_access_key_id": "id", "s3_secret_access_key": "secret-s3"},
    "org/cl/backups.yml": {"backups": [{
        "tag": "t", "datacenters": ["dc1"], "remote": True, "remote_type": "sftp", "remote_path": "p",
        "host": "h", "ssh_user": "u", "ssh_pass": "secret-backup-ssh"}]},
    "org/cl/commitlog_archive.yml": {"axonops_commitlog_archive": [{
        "datacenters": ["dc1"], "remote_type": "sftp", "remote_path": "p",
        "host": "h", "ssh_user": "u", "ssh_pass": "secret-commitlog-ssh"}]},
}
SENT = [
    "secret-slack-org", "secret-slack-cluster", "secret-teams-org", "secret-teams-cluster",
    "secret-pagerduty-org", "secret-pagerduty-cluster", "secret-s3", "secret-backup-ssh", "secret-commitlog-ssh",
]
TASK_FILES = ["slack_integration", "teams_integration", "pagerduty_integration", "backups", "commitlogs_archive"]


@pytest.fixture
def run_role(api, run_playbook, tmp_path):
    """Run the tasks of the role that use a secret, against an API that always gives the same status."""

    def run(config, task_files, enable_logging, status):
        for name, content in config.items():
            path = tmp_path / "config" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(content))
        api.responses.update({
            "/api/v1/integrations/org/cassandra/cl": (status, {}),
            "/api/v1/cassandraScheduleSnapshot/org/cassandra/cl": (status, {"ScheduledSnapshots": []}),
            "/api/v1/nodes/org/cassandra/cl": (status, []),
            "/api/v1/cassandraSnapshot/org/cassandra/cl": (status, {}),
            "/api/v1/cassandraCommitLogsSettings/org/cassandra/cl": (status, []),
        })
        return run_playbook(
            [{
                "block": [{"ansible.builtin.include_role": {
                    "name": "axonops.axonops.configurations", "tasks_from": name}}],
                "rescue": [{"ansible.builtin.debug": {"msg": "failed as expected"}}],
            } for name in task_files],
            {"org": "org", "cluster": "cl", "base_url": api.url, "auth_token": TOKEN,
             "enable_logging": enable_logging})

    return run


@pytest.mark.parametrize("enable_logging", [False, True])
@pytest.mark.parametrize("status", [200, 500])
def test_role_hides_secrets(api, run_role, enable_logging, status):
    code, output = run_role(CONFIG, TASK_FILES, enable_logging, status)
    assert code == 0, output
    assert output.count('"msg": "failed as expected"') == (0 if status == 200 else len(TASK_FILES))
    if status == 200:
        sent = "".join(request["body"] for request in api.requests)
        assert [secret for secret in SENT if secret not in sent] == []
    leaked = [secret for secret in (*SENT, "item-token-", TOKEN) if secret in output]
    assert leaked == []
    # With logging on, the reason for a failure and the item it belongs to stay visible.
    if enable_logging:
        assert "n-slack-cluster" in output
        assert (f"{api.url}/api/v1/integrations/org/cassandra/cl failed" in output) == (status == 500)


def test_nested_lists_are_flattened(api, run_role):
    backup = CONFIG["org/cl/backups.yml"]["backups"][0]
    archive = CONFIG["org/cl/commitlog_archive.yml"]["axonops_commitlog_archive"][0]
    config = {
        "org/cl/vault.yml": CONFIG["org/cl/vault.yml"],
        "org/cl/backups.yml": {"backups": [[{**backup, "tag": "t1"}, {**backup, "tag": "t2"}], {**backup, "tag": "t3"}]},
        "org/cl/commitlog_archive.yml": {"axonops_commitlog_archive": [[archive, archive], archive]},
    }
    _, output = run_role(config, ["backups", "commitlogs_archive"], True, 200)
    assert "failed as expected" not in output
    sent = [request["path"] for request in api.requests if request["method"] == "POST"]
    assert sent.count("/api/v1/cassandraSnapshot/org/cassandra/cl") == 3
    assert sent.count("/api/v1/cassandraCommitLogsSettings/org/cassandra/cl") == 3


def test_unsupported_azure_archive_hides_its_key(run_role):
    config = {
        "org/cl/vault.yml": CONFIG["org/cl/vault.yml"],
        "org/cl/commitlog_archive.yml": {"axonops_commitlog_archive": [{
            "datacenters": ["dc1"], "remote_type": "azure", "remote_path": "p", "azure_key": "secret-azure"}]},
    }
    code, output = run_role(config, ["commitlogs_archive"], True, 200)
    assert code == 0, output
    assert "value of remote_type must be one of" in output
    assert "secret-azure" not in output
