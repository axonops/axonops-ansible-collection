# Upgrading Existing Deployments

How to change the version of Cassandra, OpenSearch or Kafka on a running cluster without an outage.

The roles install the new version and restart the service. They do not coordinate between nodes, so a cluster upgrade is a rolling upgrade driven by your playbook: one node at a time, with a health check before moving on.

## Principles

| Rule | Why |
|------|-----|
| One node at a time (`serial: 1`) | The rest of the cluster keeps serving while a node is down |
| Check health before the next node | A second node going down while the first is still recovering causes the outage you are avoiding |
| `any_errors_fatal: true` | Stops the whole play on the first failure instead of moving on to the next node |
| Back up first | Snapshot data and keep a copy of the configuration before touching production |
| One major version at a time | Skipping major versions is not supported by the upstream projects |
| Read the upstream release notes | Breaking changes and removed settings are not handled by the roles |
| Test on a non-production cluster first | Same version path, same variables |

Do not run an upgrade play with `--tags` that skips the install tasks, and do not change unrelated variables in the same run.

## Rolling upgrade pattern

```yaml
- name: Rolling upgrade
  hosts: opensearch          # the group for the component being upgraded
  become: true
  serial: 1
  any_errors_fatal: true
  pre_tasks:
    - name: Check the cluster is healthy before touching this node
      ansible.builtin.debug:
        msg: "Replace with the health check for the component, see the sections below"
  roles:
    - role: axonops.axonops.opensearch
      vars:
        opensearch_version: "3.9.0"
        # plus your existing variables
  post_tasks:
    - name: Wait until the node is healthy again
      ansible.builtin.debug:
        msg: "Replace with the health check for the component, see the sections below"
```

Keep your existing inventory variables. Change only the version variable.

## OpenSearch

### What the role does

When `opensearch_version` is newer than the installed version, the role:

1. Stops the service.
2. Copies `config/` to `<opensearch_install_root>/config.pre-upgrade-<old version>/` (mode `0700`, kept after the upgrade, one per upgrade).
3. Replaces everything in the install directory except `config`, `data` and `logs`.
4. Reinstalls the snapshot repository plugin when `opensearch_snapshot_enabled` is `true`.
5. Starts the service, or restarts it through the handler when `opensearch_start_on_install` is `false` and the service was running.

If a step fails, the role restores the previous distribution, restarts the service if it was running, and fails. Downgrades fail with a message naming both versions.

### What you must do

The role does not touch shard allocation and does not wait for cluster health.

Before upgrading each node, restrict allocation to primaries and flush so the cluster does not start moving shards while the node is down:

```yaml
  pre_tasks:
    - name: Restrict shard allocation to primaries
      ansible.builtin.uri:
        url: "https://{{ opensearch_network_host }}:9200/_cluster/settings"
        method: PUT
        user: admin
        password: "{{ opensearch_admin_password }}"
        force_basic_auth: true
        validate_certs: false
        body_format: json
        body:
          persistent:
            cluster.routing.allocation.enable: primaries
      delegate_to: localhost
      become: false

    - name: Flush indices
      ansible.builtin.uri:
        url: "https://{{ opensearch_network_host }}:9200/_flush"
        method: POST
        user: admin
        password: "{{ opensearch_admin_password }}"
        force_basic_auth: true
        validate_certs: false
      delegate_to: localhost
      become: false
```

After the role has run on the node, re-enable allocation and wait for green:

```yaml
  post_tasks:
    - name: Re-enable shard allocation
      ansible.builtin.uri:
        url: "https://{{ opensearch_network_host }}:9200/_cluster/settings"
        method: PUT
        user: admin
        password: "{{ opensearch_admin_password }}"
        force_basic_auth: true
        validate_certs: false
        body_format: json
        body:
          persistent:
            cluster.routing.allocation.enable: null
      delegate_to: localhost
      become: false

    - name: Wait for green cluster health
      ansible.builtin.uri:
        url: "https://{{ opensearch_network_host }}:9200/_cluster/health?wait_for_status=green&timeout=60s"
        user: admin
        password: "{{ opensearch_admin_password }}"
        force_basic_auth: true
        validate_certs: false
      delegate_to: localhost
      become: false
      register: _health
      until: _health.status == 200
      retries: 20
      delay: 15
```

Use `http://` and drop the credentials when `opensearch_security_enabled` is `false`. Replace `validate_certs: false` with your CA when you use custom TLS certificates.

### Things to know

- The new release's default configuration files are not applied. Compare the backup with the release notes and merge changes by hand.
- Third-party plugins are removed with `plugins/` and must be reinstalled. If you use `opensearch_snapshot_plugin_local_archive`, it must match the new `opensearch_version`.
- Single-node clusters have no replicas to fall back on, so the node is offline while the upgrade runs.
- Security certificates, internal users and the security index are kept. The role does not re-run `securityadmin` for an upgrade.

## Cassandra

### What the role does

With `cassandra_install_format: tar`, a new `cassandra_version` is extracted to its own `apache-cassandra-<version>` directory and the `cassandra_home_dir` symlink is pointed at it. The configuration is rendered for the new version and the service is restarted through the handler.

The role does not drain the node, wait for it to rejoin the ring, or run `nodetool upgradesstables`. Do those steps in your playbook.

### What you must do

Per node, in this order:

```yaml
  pre_tasks:
    - name: Drain the node
      ansible.builtin.command: nodetool drain
      changed_when: true
```

After the role has run on the node, wait for it to be up and normal:

```yaml
  post_tasks:
    - name: Wait for the node to report UN
      ansible.builtin.shell: >-
        set -o pipefail;
        nodetool status | grep -E "^UN\s+{{ ansible_default_ipv4.address }}\s"
      args:
        executable: /bin/bash
      register: _node_status
      until: _node_status.rc == 0
      retries: 30
      delay: 10
      changed_when: false
```

If `cassandra_jmx_password` is set, `nodetool` needs `-u` and `-pwf` in both tasks. See
[JMX Authentication](roles/cassandra.md#jmx-authentication).

Once every node is on the new version, rewrite the SSTables on each node, one node at a time:

```bash
nodetool upgradesstables
```

### What the role reports

Before the install, the role compares `cassandra_version` with the newest Apache Cassandra release of the same `major.minor` line, from the public Apache `releases.json`:

```text
WARNING: Apache Cassandra 4.1.10 is pinned (cassandra_version), but the latest 4.1 release is 4.1.12.
INFO: A newer Apache Cassandra release line exists: 5.0 (latest 5.0.9).
```

- The `WARNING` line means a patch release of the same line is out. `apache_version_check_fail_on_outdated: true` turns it into a failure before any download or package change.
- The `INFO` line names the highest newer line. It is information only and never fails. A move to a new line is a bigger step than a patch release: read the upgrade notes of the target version first.
- Pre-releases never count.

To see where each host stands before an upgrade:

```bash
ansible-playbook -i inventory axonops.axonops.check_apache_versions
```

It prints one line per installed component, for example `Apache Cassandra 4.1.10: latest 4.1 release 4.1.12: upgrade available; newer line 5.0 (5.0.9)`, and changes nothing. `apache_version_check_hosts` limits the hosts (default `all`). See [Latest version check](roles/cassandra.md#latest-version-check).

### Things to know

- The `cassandra` role now includes `axonops.axonops.version_check` and uses the module and filters of the collection. Install the collection (`ansible-galaxy collection install axonops.axonops`). A copy of the role folders on `roles_path` alone does not work any more.
- Upgrade one major version at a time and read the Cassandra `NEWS.txt` for the target version first.
- Do not change the schema, add or remove nodes, or run repairs while the cluster has mixed versions.
- Take a snapshot before starting: `nodetool snapshot -t pre-upgrade`.
- Rolling back after SSTables have been rewritten is not supported. Restore from the snapshot.
- TLS settings on Cassandra 5.0 (releases after collection 0.8.0): `cassandra_ssl_internode_protocol`,
  `cassandra_cipher_suites_server_encryption` and `cassandra_ssl_internode_require_client_auth`
  had no effect on 5.0 before, and with PEM neither did `cassandra_ssl_client_encryption_protocol`
  and `cassandra_cipher_suites_client_encryption`. They are now written to `cassandra.yaml`, so
  on a 5.0 cluster that already sets them, `cassandra.yaml` changes, Cassandra restarts, and
  values that were ignored now decide who can connect. Check them before the upgrade:
  - With `cassandra_ssl_internode_require_client_auth: true`, the certificate and truststore of
    every node must be valid for client authentication, or the nodes cannot connect to each
    other. `false` turns the check off between nodes, even when
    `cassandra_ssl_client_require_client_auth` is `true`. When it is not set, 5.0 still uses
    the client setting.
  - `cassandra_ssl_files` are now also copied when only client TLS is on. They replace files
    with the same name in `cassandra_ssl_path`, so the copies on the control node must be
    current.
  - `cassandra_ssl_internode_require_client_auth` no longer has a default, and the unused
    variable `cassandra_server_encryption_options_require_client_auth` was removed. Playbooks
    that read them need their own default.
- For the `cassandra_data_directory` default change in 0.6.0, see "Upgrade Notes" in the [cassandra role README](../roles/cassandra/README.md).

## Kafka

### What the role does

The tar install extracts the new `kafka_version` to its own directory and updates the home symlink. The service is restarted through the handler. The role does not check broker or controller health between nodes.

### What you must do

- Upgrade one broker at a time and wait until there are no under-replicated partitions before moving on.
- For KRaft clusters, upgrade the controllers first, then the brokers, and finalise the metadata version at the end with `kafka-features.sh`.
- Follow the upgrade notes in the Apache Kafka documentation for the target version.

### What the role reports

Before the install, the role compares `kafka_version` with the newest Apache Kafka release of the same `major.minor` line, from the public Apache `releases.json`:

```text
WARNING: Apache Kafka 4.3.1 is pinned (kafka_version), but the latest 4.3 release is 4.3.2.
INFO: A newer Apache Kafka release line exists: 4.4 (latest 4.4.0).
```

- The `WARNING` line means a patch release of the same line is out. `apache_version_check_fail_on_outdated: true` turns it into a failure before any download or package change.
- The `INFO` line names the highest newer line. It is information only and never fails. A move to a new line is a bigger step than a patch release: read the upgrade notes of the target version first.
- Pre-releases never count.

To see where each host stands before an upgrade:

```bash
ansible-playbook -i inventory axonops.axonops.check_apache_versions
```

It prints one line per installed component, for example `Apache Kafka 4.3.1: latest 4.3 release 4.3.2: upgrade available; newer line 4.4 (4.4.0)`, and changes nothing. `apache_version_check_hosts` limits the hosts (default `all`). See [Latest version check](roles/kafka.md#latest-version-check).

## AxonOps components

### What the roles report

The `agent`, `server` and `dash` roles compare each AxonOps package with the latest release before they install it. The latest releases come from the public AxonOps version service. The Kafka role installs the agent through the `agent` role, so it reports the same way.

- A pinned version (`axon_server_version` when it is not `latest`, `axon_dash_version`, `axon_agent_version` or `axon_java_agent_version` when they are not empty) older than the latest release prints:

  ```text
  WARNING: axon-agent 2.0.30 is pinned (axon_agent_version), but the latest release is 2.0.36.
  ```

- A version that is not pinned gives no warning. After the install the role prints `axon-agent 2.0.36 installed (latest release: 2.0.36).`
- `axonops_version_check_fail_on_outdated: true` turns the warning into a failure before the role changes any package. The message ends with `Set axonops_version_check_fail_on_outdated: false to allow it.`
- `axon_server_version` defaults to the pinned `2.1.0`, so the server role warns once a newer server release exists.
- The results are in the `axonops_version_check_results` fact of each host, for later tasks to read.

### Report before an upgrade

```bash
ansible-playbook -i inventory axonops.axonops.check_versions
```

It prints one line per AxonOps package installed on each host, for example `axon-agent 2.0.30, latest 2.0.36: upgrade available`, and changes nothing. `axonops_version_check_hosts` limits the hosts (default `all`).

### Things to know

- The request runs from the control node by default (`axonops_version_check_host`). The request itself gives up after 5 seconds. A slow or failed request prints `Could not check the latest AxonOps versions at <url>: <reason>. No version hints are shown.` once, and the play goes on without hints. It never fails then, also with `axonops_version_check_fail_on_outdated: true`.
- At most one request is made per run, also with `serial: 1`.
- Only the leading `x.y.z` is compared, part by part as numbers. Development builds, `0.0.0` and `1.0.0`, never get a hint. `1.0.0` is also a real past release of some Java agents, and those get no hint at `1.0.0` either.
- DSE Java agents, Java agents whose releases stopped at 1.0.x (`axon-cassandra3.0-agent`, `axon-cassandra2.2-agent`, `axon-kafka2-agent`), `axon-reporting` and `cqlai` get no hints.
- The service lists only the latest release of each component. Check the AxonOps release notes before a major upgrade.
- `axonops_version_check_enabled: false` turns the check off. `axonops_version_check_url` points it at an internal mirror. See [version_check](roles/version_check.md).
- The `agent`, `server` and `dash` roles include `axonops.axonops.version_check`, and use the module and filters of the collection. Install the collection (`ansible-galaxy collection install axonops.axonops`). A copy of the role folders on `roles_path` alone does not work any more.
- In the `kafka` role, Java and Kafka are installed before the agent role runs. With `axonops_version_check_fail_on_outdated: true` an old agent pin fails after those changes.

## Recovery after a failed upgrade

| Situation | What to do |
|-----------|------------|
| OpenSearch step failed, role restored the previous version | Read the failure message, fix the cause, re-run. The backup is in `config.pre-upgrade-<old version>/` |
| OpenSearch run interrupted (lost connection, killed play) | The role refuses to continue when `config/` exists but no core jar is found. Move the entries from `<opensearch_install_root>/.old-<old version>/` back into `<opensearch_install_root>/`, then re-run |
| Node does not rejoin after upgrade | Check the service log. Leave allocation restricted (OpenSearch) or the node drained (Cassandra) until it is healthy. Do not upgrade the next node |
| Need to go back to the old version | OpenSearch and Cassandra do not support downgrades once the data has been written by the new version. Restore from the pre-upgrade snapshot or backup |
