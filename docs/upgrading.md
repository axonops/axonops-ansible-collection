# Upgrading Existing Deployments

How to change the version of Cassandra, OpenSearch or Kafka on a running cluster without an outage, and how to upgrade the AxonOps dashboard, server and agents.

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
- The archive is checked against the `.sha512` file next to it. If `opensearch_download_url` points to a mirror without `.sha512` files, set `opensearch_checksum` to the hash of the new version and architecture, or the download fails.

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
- The tarball is checked against the `.sha512` file next to it. If `cassandra_download_url` points to a mirror without `.sha512` files, set `cassandra_checksum` to the hash of the new version, or the install fails.
- For the `cassandra_data_directory` default change in 0.6.0, see "Upgrade Notes" in the [cassandra role README](../roles/cassandra/README.md).

### File owners and modes

The `cassandra` role now gives the config files it writes to `root` (`root:cassandra 0640`), sets the commit log
folder to `0750`, and sets `cassandra_ssl_path` to `0700` and the files of `cassandra_ssl_files` to `0600`. The first
run after the upgrade reports these changes and does not restart Cassandra.

A tool that reads keys in `cassandra_ssl_path` as a member of the `cassandra` group, for example cqlai, can no longer
read them. Set `cassandra_ssl_path_mode: "0750"` and `cassandra_ssl_files_mode: "0640"` to keep the old modes. The
reasons and the full list are in [Cassandra file ownership](roles/cassandra-file-ownership.md).

## Kafka

### What the role does

The tar install extracts the new `kafka_version` to its own directory and updates the home symlink. The service is restarted through the handler. With `kafka_start_on_install: false`, a stopped node stays stopped, so start it yourself after the upgrade. The role does not check broker or controller health between nodes.

### What you must do

- Upgrade one broker at a time and wait until there are no under-replicated partitions before moving on.
- For KRaft clusters, upgrade the controllers first, then the brokers, and finalise the metadata version at the end with `kafka-features.sh`.
- Follow the upgrade notes in the Apache Kafka documentation for the target version.
- The tarball is checked against the `.sha512` file next to it on `archive.apache.org`. When the hosts cannot reach it, set `kafka_checksum` to the hash of the new version.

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
## AxonOps dashboard

The `axonops.axonops.upgrade_dash` playbook upgrades `axon-dash` and its reporting service
`axon-reporting`, one host at a time:

```bash
ansible-playbook axonops.axonops.upgrade_dash -i inventory
```

### Order

Upgrade the dashboard first, then the AxonOps server, then the agents. `axon-server` 2.1.0 or
later needs `axon-dash` 2.1.0 or later. The `server` role stops with `requires axon-dash 2.1.0
or later` when it would install such an `axon-server` next to an older `axon-dash`.

### Variables

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `axon_dash_hosts` | string | `axonops_server` | Inventory group or host pattern to upgrade |
| `upgrade_wait_timeout` | integer | `300` | Seconds to wait for `axon-dash` to listen again on each host |
| `axon_dash_version` | string | `""` | Version of `axon-dash` to install. Empty installs the newest version in the repository. `latest` is refused; leave it empty instead |
| `axon_reporting_version` | string | `""` | Version of `axon-reporting` to install. Empty installs the newest version in the repository. `latest` is refused; leave it empty instead |
| `axon_dash_reporting_enabled` | boolean | `true` | Upgrade and check `axon-reporting` as well |
| `axon_reporting_start_at_boot` | boolean | `true` | Enable `axon-reporting` at boot when the playbook starts it |
| `axon_dash_listen_address` | string | `127.0.0.1` | Address the port check connects to. `0.0.0.0` is checked on `127.0.0.1` |
| `axon_dash_listen_port` | integer | `3000` | Port the port check connects to |

The playbook runs the `dash` role, so every other `axon_dash_*` setting applies as in the
install. Run it with the same inventory as the install. Settings that are missing fall back to
the role defaults and change `/etc/axonops/axon-dash.yml`. Running it first with `--check
--diff` shows what the role would change.

### What the playbook does

On each host, before any change:

1. Reads the installed `axon-dash` version, and the `axon-reporting` version when
   `axon_dash_reporting_enabled` is `true`. The package revision (`-1`) is ignored when
   versions are compared.
2. Stops when `axon-dash` is not installed:
   `axon-dash is not installed on <host>, so there is nothing to upgrade. Nothing was changed. Install it with the dash role first.`
3. Stops when `axon_dash_version` is `latest`:
   `axon_dash_version is latest on <host>. Leave it empty to install the newest version. Nothing was changed.`
   The same check applies to `axon_reporting_version`.
4. Stops when `axon_dash_version` is lower than the installed version:
   `Refusing to downgrade axon-dash on <host> from <installed> to <target>. Nothing was changed.`
   The same check applies to `axon_reporting_version` and an installed `axon-reporting`.
5. Refreshes the package lists (`apt` on Debian and Ubuntu, `dnf` on Rocky Linux and RHEL), so
   that an empty version installs the newest release. A set version must then be in the
   AxonOps repository, otherwise the run stops with
   `<package> <version> was not found in the AxonOps repository on <host>. Nothing was changed.`
   A version matches a repository version with or without the package revision, so `2.1.0`
   matches `2.1.0-1`. With `has_internet_access: false` both steps are skipped.
6. Prints `axon-dash <installed> -> <target>`, where the target is `axon_dash_version` or
   `latest`, and the same for `axon-reporting`.

Then it runs the `dash` role with `axon_dash_state: latest` when `axon_dash_version` is empty
and `present` when it is set, and the same for `axon_reporting_state` and
`axon_reporting_version`. The role restarts the services whose package or settings changed.

After the role, unless the run is in check mode:

1. When reporting is enabled, starts `axon-reporting`, and enables it at boot when
   `axon_reporting_start_at_boot` is `true`. The `dash` role does not start it when it
   installs the newest version.
2. `systemctl is-active` must print `active` for `axon-dash`, and for `axon-reporting` when
   reporting is enabled. The playbook waits up to 30 seconds for this.
3. `axon-dash` must accept connections on `axon_dash_listen_port` within
   `upgrade_wait_timeout` seconds. Otherwise the run stops with
   `axon-dash on <host> did not listen on port <port> within <timeout> seconds.`
   `axon-server` must be running and reachable during the upgrade.
4. Prints `axon-dash <before> -> <after>`, and the same for `axon-reporting`.

With `any_errors_fatal: true`, a failure on one host stops the run before the next host. A
second run with the same versions changes nothing.

## AxonOps server

The `axonops.axonops.upgrade_server` playbook upgrades `axon-server`, one host at a time:

```bash
ansible-playbook axonops.axonops.upgrade_server -i inventory -e axon_server_version=2.1.0
```

`axon_server_version` is required. Set it to a version in the AxonOps repository, or to
`latest` for the newest version there. Set `latest` in the inventory, for example in
`group_vars/axonops_server.yml`, and not with `-e` (see step 6 below).

### Order

Upgrade the dashboard with `upgrade_dash` first, then the server. `axon-server` 2.1.0 or later
needs `axon-dash` 2.1.0 or later on the same host. The `server` role checks this before it
installs anything, and stops with `axon-server <version> requires axon-dash 2.1.0 or later
(found <version>)`. The check uses `axon_dash_version` when the inventory sets it, and the
installed `axon-dash` otherwise. After `upgrade_dash`, set `axon_dash_version` in the inventory
to the new version, or remove it.

### Variables

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `axon_server_version` | string | none (required) | Version of `axon-server` to install, or `latest` for the newest version in the repository |
| `axon_server_hosts` | string | `axonops_server` | Inventory group or host pattern to upgrade |
| `upgrade_wait_timeout` | integer | `300` | Seconds to wait for each `axon-server` port to listen again on each host |
| `axon_server_api_listen_address` | string | not set | Address the API port check connects to. Not set or `0.0.0.0` is checked on `127.0.0.1` |
| `axon_server_listen_address` | string | `0.0.0.0` | Address the agent port check connects to. `0.0.0.0` is checked on `127.0.0.1` |
| `axon_server_listen_port` | integer | `8080` | API port that the check connects to |
| `axon_server_agents_port` | integer | `1888` | Agent port that the check connects to |

### Inventory and vault

The playbook runs the `server` role, which writes `/etc/axonops/axon-server.yml` again from
every `axon_server_*` setting. Run it with the same inventory and vault as the install.
Settings that are missing fall back to the role defaults and change `axon-server.yml`.

Run the playbook with `--check` first:

```bash
ansible-playbook axonops.axonops.upgrade_server -i inventory -e axon_server_version=2.1.0 --check
```

A dry run prints the planned versions and stops at the same checks as a real run. It changes
nothing and skips the checks after the upgrade. The package task reports `changed` when a newer
version is due. The `Configure axon-server` task reports `changed` when the file would get other
content, or another owner, group or mode. When it does, compare the inventory and the vault with
the ones from the install before the real run.

### What the playbook does

On each host, before any change:

1. Stops when `axon_server_version` is not set or empty:
   `Set axon_server_version to the version to install, or to latest. Nothing was changed.`
2. Reads the installed version, and stops when `axon-server` is not installed:
   `axon-server is not installed on <host>, so there is nothing to upgrade. Nothing was changed. Install it with the server role first.`
3. Refreshes the package lists and reads the versions in the AxonOps repository (`apt-cache` on
   Debian and Ubuntu, `dnf repoquery` on Rocky Linux and RHEL). A set version must be there,
   otherwise the run stops with
   `axon-server <version> was not found in the AxonOps repository on <host>. Nothing was changed.`
   A version matches a repository version with or without the package revision, so `2.1.0`
   matches `2.1.0-1`.
4. Works out the target: the set version, or for `latest` the newest version in the
   repository. When the repository has nothing newer than the installed version, the target is
   the installed version and nothing changes. Versions are compared without the package
   revision (`-1`), so a new revision of the installed version is not an upgrade.
5. Stops when the target is lower than the installed version:
   `Refusing to downgrade axon-server on <host> from <installed> to <target>. Nothing was changed.`
6. Stops when `latest` comes from `-e`:
   `axon_server_version=latest cannot be passed with -e, ...`. A value from `-e` takes the
   place of the version that the playbook gives the role, so the role would keep the installed
   version. A version number with `-e` works.
7. Prints `axon-server <installed> -> <target>`.

Then it runs the `server` role with `axon_server_version` set to the target and
`axon_server_state: present`. The role checks `axon-dash` as described under Order above,
installs the package, writes `axon-server.yml`, and restarts `axon-server` when either of them
changed.

After the role, unless the run is in check mode:

1. `systemctl is-active axon-server` must print `active`. The playbook waits up to 30 seconds
   for this.
2. `axon-server` must accept connections on the API port and on the agent port, each within
   `upgrade_wait_timeout` seconds. Otherwise the run stops with
   `axon-server on <host> did not listen on port <port> within <timeout> seconds.`
3. Prints `axon-server <before> -> <after>`.

With `any_errors_fatal: true`, a failure on one host stops the run before the next host. A
second run with the same inventory changes nothing.

### Configuration file mode

The `server` role now writes `/etc/axonops/axon-server.yml` with mode `0640`, owner and group `axonops`. Older releases of the collection wrote it with mode `0644`. The file holds the search database, CQL and LDAP passwords and the license key.

- On the first run after the upgrade, the template task reports a change on every host whose file still has mode `0644`, and the handler restarts `axon-server`. Agents lose their connection for a short time and reconnect. Run that first play at a quiet time, or with `serial` when there is more than one server.
- Scripts or tools that read `axon-server.yml` as a user outside the `axonops` group (for example backup or health check scripts) can no longer read it. Add that user to the `axonops` group, or read the file as root.
- The template task has `diff: false`, so `--check --diff` no longer shows any change to `axon-server.yml`, not only the secrets. Review changes to TLS, retention or other settings in the inventory instead.

## AxonOps agents

Each Cassandra node runs two AxonOps agents:

| Agent | Package | What loads a new version |
|-------|---------|--------------------------|
| Go agent | `axon-agent`, which runs as the service `axon-agent` | A restart of `axon-agent`. Cassandra keeps running |
| Java agent | The package in `axon_java_agent`, for example `axon-cassandra5.0-agent-jdk17` | A restart of Cassandra. The JVM loads the agent only when it starts |

The playbook `axonops.axonops.upgrade_agents` upgrades both, one node at a time. It uses the
inventory that connected the cluster, for example the one from
[Connecting an Existing Cassandra Cluster](existing-clusters.md):

```bash
ansible-playbook -i inventory axonops.axonops.upgrade_agents
```

Upgrade the AxonOps dashboard first, then the AxonOps server, then the agents: axon-server
2.1.0 and later need axon-dash 2.1.0 or later. AxonOps Cloud runs the server and the
dashboard, so there only the agents are upgraded.

### Variables

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `upgrade_restart_cassandra` | bool | `false` | Restart Cassandra on each node where the Java agent changed. See [The Cassandra restart](#the-cassandra-restart) |
| `axon_agent_version` | string | `""` | Target version of `axon-agent`. Empty means the newest version in the AxonOps repository |
| `axon_java_agent_version` | string | `""` | Target version of the Java agent. Empty means the newest version in the AxonOps repository |
| `axon_java_agent` | string | none, must be set | The Java agent package on the nodes, as `inspect_cluster` prints it. Empty for nodes without a Java agent |
| `cassandra_hosts` | string | `cassandra` | Inventory group of the Cassandra nodes |
| `cassandra_nodetool` | string | the `nodetool` of the running Cassandra | Path to `nodetool` |
| `cassandra_jmx_user` | string | `cassandra` | JMX user for `nodetool`, used when `cassandra_jmx_password` is set |
| `cassandra_jmx_password` | string | `""` | JMX password for `nodetool`. Empty means JMX needs no login |
| `cassandra_service` | string | `cassandra` | systemd service that runs Cassandra. Empty also means `cassandra` |
| `cassandra_restart_timeout` | int | `600` | Seconds for each wait after a Cassandra restart |
| `axon_agent_cassandra_config_directory` | string | none | Folder of `cassandra-env.sh`. When set, the restart checks that the restarted Cassandra loads the Java agent |

`axon_agent_customer_name` must be set, as for `connect_existing_cluster`.

An empty `axon_agent_version` or `axon_java_agent_version` means the newest version in the
AxonOps repository: the `Candidate:` line of `apt-cache policy` on Debian and Ubuntu, and
`dnf repoquery --refresh` on Rocky Linux and RHEL. A set one must be in the repository. It may
leave out the package revision: `1.1.2` selects `1.1.2-1`. On Rocky Linux and RHEL only
revision 1 can be installed, because the `agent` role adds `-1` to the version.

Versions are compared without the package revision, so `2.0.36-1` counts as `2.0.36`. An agent
that is already at the target, or newer than the newest version in the repository, is left
alone. A new revision of the installed version, for example `2.0.36-2` after `2.0.36-1`, is
therefore not installed.

### What the playbook does

First, on every node at the same time, it plans the upgrade and changes nothing:

1. It reads the installed versions and the versions in the AxonOps repository. On Debian and
   Ubuntu it refreshes the package lists first; on Rocky Linux and RHEL `dnf` refreshes its
   metadata.
2. It works out the target of each agent and prints one line per agent and node:

   ```text
   axon-agent 2.0.35 -> 2.0.36
   axon-cassandra5.0-agent-jdk17 1.1.1 -> 1.1.2 (Cassandra restart: yes)
   ```

   `Cassandra restart: yes` means that the Java agent changes and `upgrade_restart_cassandra`
   is `true`.
3. With `upgrade_restart_cassandra: true`, it checks every node where the Java agent changes
   as `rolling_restart` does: `cassandra-env.sh` is in `axon_agent_cassandra_config_directory`,
   and Cassandra runs as the service `cassandra_service`.
4. It stops the whole run when one of the checks in
   [Messages that stop the run](#messages-that-stop-the-run) fails on any node.

Then, one node at a time:

1. It runs `nodetool status` and stops if `nodetool` fails or if any node in the cluster is not
   up and normal (`UN`). This also happens on nodes where nothing changes.
2. When an agent changes on the node, it installs the target versions with the `agent` role.
   Only the packages change: the agent settings and `cassandra-env.sh` stay as they are. The
   install runs with `NEEDRESTART_MODE=l`, so that `needrestart` on Debian and Ubuntu does not
   restart Cassandra when the jar changes.
3. It restarts `axon-agent` when a package changed. A new Go agent alone never restarts
   Cassandra.
4. It checks that both packages are at their targets.
5. When the Java agent changed and `upgrade_restart_cassandra` is `true`, it restarts Cassandra
   with the steps of `rolling_restart`:
   1. `nodetool drain`, which writes memory to disk and stops accepting requests.
   2. A restart of the service `cassandra_service`.
   3. A wait until `nodetool statusbinary` prints `running`.
   4. A wait until a socket listens on the client port. The port is
      `-Dcassandra.native_transport_port` on the command line of the running Cassandra, or
      else `native_transport_port` in the `cassandra.yaml` that it reads (from
      `-Dcassandra.config` or its configuration folder), or else 9042.
   5. A wait until every node is up and normal, with the same number of nodes as before.
   6. When `axon_agent_cassandra_config_directory` is set, a check that the restarted
      Cassandra runs the Java agent and has the group memberships that
      `connect_existing_cluster` set up.

   A node that did not accept client connections before the restart
   (`start_native_transport: false`) is not waited for in steps 3 and 4. Each wait gets
   `cassandra_restart_timeout` seconds.

When the Java agent changed and Cassandra was not restarted, it prints, for that node:

```text
Cassandra must restart on cass1 to load Java agent 1.1.2.
```

This line stays in the output also when the run stops at a later node. At the end, the run
lists all such nodes again. A dry run lists none, because it changes no package.

### The Cassandra restart

`upgrade_restart_cassandra` is `false` by default. A Java agent loads only when the JVM
starts, so a new Java agent package has no effect until Cassandra restarts. The running
Cassandra keeps the old jar, which is replaced on disk. Restarting a production database is a
decision for the people who run it, for example inside a maintenance window, so the playbook
does not do it unless asked. With the default, the run ends with:

```text
Cassandra must restart to load the new Java agent on: cass1, cass2. Run axonops.axonops.rolling_restart with --limit cass1,cass2.
```

To restart Cassandra as part of the upgrade, one node at a time with the checks above, set
`upgrade_restart_cassandra: true`:

```yaml
# upgrade-agents.yml
- name: Upgrade the AxonOps agents and restart Cassandra where the Java agent changed
  ansible.builtin.import_playbook: axonops.axonops.upgrade_agents
  vars:
    upgrade_restart_cassandra: true
```

```bash
ansible-playbook -i inventory upgrade-agents.yml
```

Use this inside a maintenance window: each node is upgraded and restarted before the next one
is touched, and no node is left with a Java agent that differs between disk and memory.

### Dry run

`--check` prints the plan and changes no package, file or service:

```bash
ansible-playbook -i inventory axonops.axonops.upgrade_agents --check
```

On Debian and Ubuntu it still refreshes the package lists, so that the plan can name the newest
version. To try the upgrade on one node first, add `--limit <one node>`, then run it again for
the rest.

A second run after a successful one changes nothing.

### Messages that stop the run

| Message | Cause |
|---------|-------|
| `axon-agent is not installed on <node>, so there is nothing to upgrade. Nothing was changed.` | The node was never connected. Run `connect_existing_cluster` or the `agent` role first |
| `<Java agent package> is not installed on <node>, so there is nothing to upgrade. Nothing was changed.` | `axon_java_agent` names another package than the one on the node. Moving to another Java agent package is not an upgrade |
| `Refusing to downgrade <package> on <node> from <installed> to <target>. Nothing was changed.` | A pinned version is lower than the installed one |
| `<package> <version> was not found in the AxonOps repository on <node>. Nothing was changed.` | The pinned version is not in the AxonOps repository, or on Rocky Linux and RHEL it has another revision than 1 |
| `<package> was not found in the AxonOps repository on <node>. Nothing was changed.` | The version is not pinned and the AxonOps package source on the node has no version of the package |
| `upgrade_agents does not support offline installs.` | `has_internet_access` is `false` or `axon_java_agent_force_offline_install` is `true` |
| `Set axon_agent_customer_name and axon_java_agent` | One of the two is not set, or `axon_java_agent` is null. Set it to an empty string for nodes without a Java agent |
| `An empty axon_agent_version or axon_java_agent_version passed with -e is not supported` | An empty version was passed with `-e`. Leave the variable out for the newest version |
| `Not every node is up and normal, so this node was not restarted` | A node in the cluster is down, leaving, joining or moving. Nothing changes on the node |
| `nodetool status failed on <node>` | Cassandra does not run, or `cassandra_nodetool`, `cassandra_jmx_user` or `cassandra_jmx_password` is wrong |
| `Cassandra on <node> did not listen on client port <port> within <seconds> seconds.` | Cassandra was restarted but does not accept client connections. Read `system.log` on the node |

The run also stops with the messages of `rolling_restart` when a restart fails. See
[When a node does not start](existing-clusters.md#when-a-node-does-not-start).

The `upgrade-agents` Molecule scenario in `extensions/molecule/` tests the playbook on the same
platforms as the `existing-cluster` scenario: a Go agent upgrade, a second run that changes
nothing, a dry run, a refused downgrade, a pinned version that the repository does not have, a
node down, and a Java agent upgrade without and with the Cassandra restart on a client port
other than 9042. Unit tests in `tests/unit/playbooks/` check how the targets are worked out and
how the port and `cassandra.yaml` are read from the Cassandra command line.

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
| `axon-server` is not active or does not listen after `upgrade_server` | Read `journalctl -u axon-server`. The run stopped before the next host. Fix the cause, then run `upgrade_server` again |
| Need to go back to the old version | OpenSearch and Cassandra do not support downgrades once the data has been written by the new version. Restore from the pre-upgrade snapshot or backup |
