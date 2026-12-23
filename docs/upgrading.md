# Upgrading Existing Deployments

How to change the version of Cassandra, OpenSearch or Kafka on a running cluster without an outage, and how to upgrade the AxonOps dashboard and server.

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

### Things to know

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

## Recovery after a failed upgrade

| Situation | What to do |
|-----------|------------|
| OpenSearch step failed, role restored the previous version | Read the failure message, fix the cause, re-run. The backup is in `config.pre-upgrade-<old version>/` |
| OpenSearch run interrupted (lost connection, killed play) | The role refuses to continue when `config/` exists but no core jar is found. Move the entries from `<opensearch_install_root>/.old-<old version>/` back into `<opensearch_install_root>/`, then re-run |
| Node does not rejoin after upgrade | Check the service log. Leave allocation restricted (OpenSearch) or the node drained (Cassandra) until it is healthy. Do not upgrade the next node |
| `axon-server` is not active or does not listen after `upgrade_server` | Read `journalctl -u axon-server`. The run stopped before the next host. Fix the cause, then run `upgrade_server` again |
| Need to go back to the old version | OpenSearch and Cassandra do not support downgrades once the data has been written by the new version. Restore from the pre-upgrade snapshot or backup |
