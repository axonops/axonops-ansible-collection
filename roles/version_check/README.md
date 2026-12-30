# AxonOps Version Check Ansible Role

Compares installed and pinned AxonOps versions with the latest releases from the public AxonOps version service.

The `agent`, `server` and `dash` roles run this check before their package install. The `kafka` role installs the agent through the `agent` role, so it is checked too. The role can also run on its own as a report.

The check never stops an install unless `axonops_version_check_fail_on_outdated` is `true`. A failed or slow request prints one message and the play goes on.

## Variables

| Variable | Type | Default | Description |
|---|---|---|---|
| `axonops_version_check_enabled` | bool | `true` | `false` makes no request and shows no hints |
| `axonops_version_check_url` | str | `https://version.axonops.cloud/api/public/versions` | The version service, or an internal mirror that serves the same JSON object. It must start with `https://` or `http://` and must not hold a user name or password |
| `axonops_version_check_host` | str | `localhost` | The host the request runs from: `localhost` or a host in the inventory. It needs Python (3.6 or later on a managed host) and access to the URL |
| `axonops_version_check_fail_on_outdated` | bool | `false` | `true` fails on a pinned version older than the latest release, before the calling role changes any package. It never fails when the service could not be checked |

Set these in inventory or play variables, so the `agent`, `server` and `dash` roles see them too.

Plain `http` has no integrity protection: anyone on the network path can change the answer. Prefer `https`, also for an internal mirror. Redirects are not followed.

## Turning the check off

```yaml
axonops_version_check_enabled: false
```

With the check off, no request is made and the roles print nothing. The report prints one line that says the check is turned off. Air-gapped sites can set this, or point `axonops_version_check_url` at an internal mirror.

## Messages

A pinned version older than the latest release:

```text
WARNING: axon-agent 2.0.30 is pinned (axon_agent_version), but the latest release is 2.0.36.
```

With `axonops_version_check_fail_on_outdated: true`, the same line ends with `Set axonops_version_check_fail_on_outdated: false to allow it.` and the play fails.

A package that is not pinned, after the install:

```text
axon-agent 2.0.36 installed (latest release: 2.0.36).
```

When the service cannot be checked, once per run:

```text
Could not check the latest AxonOps versions at <url>: <reason>. No version hints are shown.
```

## Report

```bash
ansible-playbook -i inventory axonops.axonops.check_versions
```

The playbook prints one line per AxonOps package installed on each host, and changes nothing:

```text
axon-agent 2.0.30, latest 2.0.36: upgrade available
```

Set `axonops_version_check_hosts` to limit the hosts (default `all`). The same report runs with `tasks_from: axonops_report`, or with the role on its own.

## Results

Each host gets two facts:

- `axonops_latest_versions`: `checked`, `reason`, `url`, `versions` (the service answer) and `elapsed` (seconds the request took, `0` when no request ran).
- `axonops_version_check_results`: one entry per package, keyed by package name, with `package`, `key`, `variable`, `installed`, `pinned`, `latest`, `upgrade_available` and `status` (`upgrade_available`, `up_to_date` or `unknown`).

## Entry points

| `tasks_from` | Purpose |
|---|---|
| `axonops` | Before an install: compare `version_check_packages`, warn and, when asked, fail |
| `axonops_installed` | After an install: print the installed version of each unpinned package |
| `axonops_report` | Report every installed AxonOps package (also `main`) |
| `fetch_axonops` | Only fetch the latest versions |

`version_check_packages` is a list of `{package, pinned, variable}`:

```yaml
- name: Check the agent versions
  ansible.builtin.include_role:
    name: axonops.axonops.version_check
    tasks_from: axonops
  vars:
    version_check_packages:
      - {package: axon-agent, pinned: "{{ axon_agent_version }}", variable: axon_agent_version}
```

See [docs/roles/version_check.md](../../docs/roles/version_check.md) for the comparison rules and limits.

## Apache Cassandra and Kafka

The `cassandra` and `kafka` roles run a second check with `tasks_from: apache`. It compares `cassandra_version` or `kafka_version` with the newest Apache release of the same `major.minor` line, from the public Apache `releases.json`, and names a higher line as information only. Pre-releases never count.

| Variable | Type | Default | Description |
|---|---|---|---|
| `apache_version_check_enabled` | bool | `true` | `false` makes no request and shows no hints |
| `apache_version_check_url` | str | `https://projects.apache.org/json/foundation/releases.json` | The release list, or a mirror that serves the same JSON object |
| `apache_version_check_host` | str | `localhost` | The host the request runs from |
| `apache_version_check_fail_on_outdated` | bool | `false` | `true` fails on a pin behind the latest release of its line, before any download or package change |

```text
WARNING: Apache Cassandra 4.1.10 is pinned (cassandra_version), but the latest 4.1 release is 4.1.12.
INFO: A newer Apache Cassandra release line exists: 5.0 (latest 5.0.9).
```

`ansible-playbook -i inventory axonops.axonops.check_apache_versions` reports the installed versions. The facts are `apache_latest_releases` and `apache_version_check_results`. See [Apache Cassandra and Kafka](../../docs/roles/version_check.md#apache-cassandra-and-kafka).
