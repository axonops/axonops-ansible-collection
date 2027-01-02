# Kafka Role

Installs and configures Apache Kafka in **KRaft mode** (no ZooKeeper) on RHEL/Debian-family systems. The role handles binary installation, cluster UUID management, storage formatting, systemd service configuration, and optional topic creation.

## Overview

| Item | Value |
|------|-------|
| Default version | 4.4.0 |
| Mode | KRaft only (no ZooKeeper) |
| Installation | Tar archive from Apache mirrors |
| Topologies | Combined broker+controller, broker-only, controller-only |
| TLS/SASL/ACL | Opt-in via `kafka_security_enabled`; PLAINTEXT remains the default |

## Requirements

- Ansible 2.12+
- Java 17 on target hosts (installed by the role via `kafka_java_version` unless `kafka_java_install: false`)
- All Kafka hosts must be in the **same play** — the role builds the controller quorum voters list from `ansible_play_hosts`

## How It Works

1. Creates the `kafka` system user and group
2. Downloads and extracts the Kafka tarball with checksum verification (tarball fetched from `archive.apache.org`, SHA-512 from the `.sha512` file next to it, unless `kafka_checksum` is set)
3. Creates a symlink at `/opt/kafka` pointing to `/opt/kafka_2.13-<version>`
4. Writes `/etc/sysconfig/kafka` with JVM heap and opts settings
5. Templates `server.properties` for KRaft mode based on `kafka_node_roles`
6. On first run: generates a cluster UUID, persists it to `/opt/kafka/CLUSTER_UUID.lock`, and formats storage directories
7. On subsequent runs: reads the UUID from the lock file — UUID is never regenerated
8. Enables and optionally starts the `kafka` systemd service
9. Creates any topics defined in `kafka_topics` (idempotent — requires a running broker)

## Role Variables

The full variable reference, with types, defaults and allowed values, is generated from `meta/argument_specs.yml` and lives in the [role README](../../roles/kafka/README.md#variable-reference). Run `ansible-doc -t role axonops.axonops.kafka` for the same information on the command line.

## Latest version check

Before the install, the role compares `kafka_version` with the newest Apache Kafka release of the same `major.minor` line. The data is the public release list of the Apache projects, `releases.json`. The check prints hints and never stops the install, unless `apache_version_check_fail_on_outdated` is `true`. The `version_check` role runs it, and the same check runs in the `cassandra` role.

| Variable | Type | Default | Purpose |
|----------|------|---------|---------|
| `apache_version_check_enabled` | bool | `true` | `false` makes no request and shows no hints |
| `apache_version_check_url` | str | `https://projects.apache.org/json/foundation/releases.json` | The release list, or a mirror that serves the same JSON object: a full copy, or one trimmed to the `cassandra` and `kafka` keys |
| `apache_version_check_host` | str | `localhost` | The host the request runs from. It needs Python (3.6 or later on a managed host) and access to the URL |
| `apache_version_check_fail_on_outdated` | bool | `false` | `true` fails on a pin behind the latest release of its line, before any download or package change |

Set these in inventory or play variables. They are separate from the `axonops_version_check_*` variables of the AxonOps check, so each check can be switched off or pointed at a mirror on its own.

### Same-line rule

Apache keeps several release lines current at the same time. A version is compared with the newest release of its own line, the first two numbers: `4.3.1` is compared with the newest `4.3` release, `4.3.2`. Each part is compared as a number, so `4.1.12` is newer than `4.1.9`. Only the leading `x.y.z` counts, so a package revision such as `-1` is ignored.

- A pin behind the newest release of its line prints:

  ```text
  WARNING: Apache Kafka 4.3.1 is pinned (kafka_version), but the latest 4.3 release is 4.3.2.
  ```

- When a higher line exists, the role prints the highest one. This is information only and never fails:

  ```text
  INFO: A newer Apache Kafka release line exists: 4.4 (latest 4.4.0).
  ```

- A pin equal to or newer than the newest release of its line gives no warning.
- A version whose line is not in the release list, or that has no leading `x.y.z`, gives no hint.
- Only names of the form `Kafka-x.y.z` count. Pre-releases (`alpha`, `beta`, `rc`) never count, nor do other artefacts such as drivers. The release dates are not used.

### Failing on an outdated pin

With `apache_version_check_fail_on_outdated: true`, the warning becomes a failure, before any download, extraction or package change:

```text
WARNING: Apache Kafka 4.3.1 is pinned (kafka_version), but the latest 4.3 release is 4.3.2. Set apache_version_check_fail_on_outdated: false to allow it.
```

It never fails when the release list could not be read, or for a newer line alone.

### The request

- A bare `GET` to `apache_version_check_url`, with the same request rules as the AxonOps check: no query string, body, cookies or `Authorization` header, a generic User-Agent, TLS certificates validated and the proxy environment variables honoured. Nothing about the hosts, the cluster or the organisation is sent. No other Apache site is contacted for the check.
- At most 5 seconds in total and at most 10 MB of the answer.
- Only `https://` and `http://` URLs are used, and redirects are not followed. A URL with a user name or password is refused, with no request, and messages and results show `the configured URL` in place of it. The same applies to any other URL the check refuses. Plain `http` has no integrity protection, so prefer `https` for a mirror too.
- The check host must be `localhost` or a host in the inventory. Any other name gives the reason `apache_version_check_host <name> is not in the inventory`, with no request.
- At most one request per run for each URL and check host, also with `serial`. One request covers both Cassandra and Kafka. With `strategy: free` the other hosts wait up to 7 seconds for the host that fetches.
- A timeout, a connection or TLS error, a status other than 200, or an answer that is not a JSON object prints this once, and the play goes on without hints:

  ```text
  Could not check the latest Apache releases at <url>: <reason>. No Apache version hints are shown.
  ```

`apache_version_check_enabled: false` makes no request and prints nothing. The check is tagged `version_check`, so `--skip-tags version_check` skips it for one run.

### Results

The role sets two facts on each host:

- `apache_latest_releases`: `checked`, `reason`, `url`, `releases`, the newest release of each line per project, and `elapsed`, the seconds the request took (`0` when no request ran).
- `apache_version_check_results`, keyed by component. `installed` is the version on the host before the install, or empty:

  ```yaml
  apache_version_check_results:
    kafka:
      component: kafka
      installed: ""
      pinned: "4.3.1"
      line: "4.3"
      latest_in_line: "4.3.2"
      upgrade_available: true
      newer_line: "4.4"
      newer_line_latest: "4.4.0"
  ```

`ansible-playbook -i inventory axonops.axonops.check_apache_versions` reports the installed versions and changes nothing. See [version_check](version_check.md#apache-cassandra-and-kafka).

### Things to know

- The installed version comes from the target of the `<kafka_install_root>/kafka` symlink. Older `kafka_<scala>-<version>` folders are never read.
- Lines that are no longer on the download site are not reported as such. The release list has no end-of-life field, and the check does not guess one.
- A pinned release that is no longer on `downloads.apache.org` already fails at "Get Kafka checksum from Apache", unless `kafka_checksum` is set. The tarball itself comes from `archive.apache.org`.

## Tags

| Tag | What it runs |
|-----|-------------|
| `install` | Latest version check, download, extract, user/group, symlink, service unit |
| `version_check` | Latest version check of `kafka_version` against the Apache releases |
| `firewall` | Open broker/controller ports in firewalld or ufw |
| `security` | Master tag for TLS, SASL and ACL configuration |
| `tls` | Subset of `security` covering certificate handling |
| `sasl` | Subset of `security` covering SASL pre-flight and SCRAM user management |
| `acl` | Apply declarative `kafka_acls` rules via `kafka-acls.sh` |
| `config` | `server.properties` and `/etc/sysconfig/kafka` |
| `cluster` | UUID management and storage formatting |
| `topics` | Topic creation |
| `service` | Start/enable systemd service |
| `axonops_user` | Create `axonops` user and cross-group membership |
| `axonops_agent` | Install and configure AxonOps agent |

## Example Playbooks

### Single-node (development)

```yaml
- hosts: kafka
  roles:
    - role: axonops.axonops.kafka
  vars:
    kafka_node_id: 1
    kafka_start_on_install: true
    kafka_start_on_boot: true
```

### Three-node cluster (combined broker + controller)

Set per-host variables in inventory:

```ini
[kafka]
kafka1 ansible_host=192.168.1.11 kafka_node_id=1 kafka_node_ip=192.168.1.11
kafka2 ansible_host=192.168.1.12 kafka_node_id=2 kafka_node_ip=192.168.1.12
kafka3 ansible_host=192.168.1.13 kafka_node_id=3 kafka_node_ip=192.168.1.13
```

```yaml
- hosts: kafka
  roles:
    - role: axonops.axonops.kafka
  vars:
    kafka_heap_size: 4G
    kafka_replication_factor: 3
    kafka_offsets_topic_replication_factor: 3
    kafka_transaction_state_log_replication_factor: 3
    kafka_transaction_state_log_min_isr: 2
    kafka_data_dirs:
      - /data/kafka
    kafka_start_on_install: true
    kafka_start_on_boot: true
    kafka_topics:
      - name: my-events
        partitions: 9
        replication_factor: 3
```

### Separated broker and controller nodes

> **Important**: All nodes — both controllers and brokers — must be targeted by a **single play**. The role uses `ansible_play_hosts` to build the controller quorum voters list. If controllers and brokers run in separate plays, brokers will not know about the controllers and the cluster will not form.

Inventory:

```ini
[kafka_controllers]
ctrl1 ansible_host=10.0.0.1 kafka_node_id=1 kafka_node_ip=10.0.0.1
ctrl2 ansible_host=10.0.0.2 kafka_node_id=2 kafka_node_ip=10.0.0.2
ctrl3 ansible_host=10.0.0.3 kafka_node_id=3 kafka_node_ip=10.0.0.3

[kafka_brokers]
broker1 ansible_host=10.0.1.1 kafka_node_id=4 kafka_node_ip=10.0.1.1
broker2 ansible_host=10.0.1.2 kafka_node_id=5 kafka_node_ip=10.0.1.2
broker3 ansible_host=10.0.1.3 kafka_node_id=6 kafka_node_ip=10.0.1.3

[kafka:children]
kafka_controllers
kafka_brokers
```

`group_vars/kafka_controllers/main.yml`:

```yaml
kafka_node_roles:
  - controller
```

`group_vars/kafka_brokers/main.yml`:

```yaml
kafka_node_roles:
  - broker
```

Playbook — targets the parent `kafka` group so that all nodes are in the same play:

```yaml
- hosts: kafka
  roles:
    - role: axonops.axonops.kafka
  vars:
    kafka_heap_size: 4G
    kafka_replication_factor: 3
    kafka_offsets_topic_replication_factor: 3
    kafka_transaction_state_log_replication_factor: 3
    kafka_transaction_state_log_min_isr: 2
    kafka_start_on_install: true
    kafka_start_on_boot: true
```

### Custom topics with retention

```yaml
kafka_topics:
  - name: events
    partitions: 12
    replication_factor: 3
    config:
      retention_ms: 604800000    # 7 days
      cleanup_policy: delete
  - name: audit-log
    partitions: 3
    replication_factor: 3
    config:
      retention_ms: 2592000000   # 30 days
      retention_bytes: 10737418240
```

## Notes

- **`kafka_node_id` is mandatory** — the role fails immediately if it is not defined for a host.
- **UUID persistence** — the cluster UUID is written to `/opt/kafka/CLUSTER_UUID.lock` on the first controller node and is never regenerated. Delete this file only if you are intentionally re-initialising the cluster.
- **Storage format** — `kafka-storage.sh format` is skipped if `meta.properties` already exists in any data directory. Re-runs are safe.
- **Java 17** — Kafka 4.x requires Java 17. The role installs `openjdk-17-jre-headless` (Debian) or `java-17-openjdk-headless` (RHEL). Set `kafka_java_install: false` to skip this step if Java is managed by another role.
- **Topics require a running broker** — `kafka_topics` is processed only when `kafka_start_on_install: true` and the broker port is reachable. Topics are not created on configuration-only runs.
- **Security** — TLS, SASL (SCRAM-SHA-512 / PLAIN) and ACL are opt-in via `kafka_security_enabled`. With the master switch off the role's behaviour is unchanged from previous versions. See the Security sections above for details.
- **Base64 intrinsics mitigation** — `-XX:-UseBASE64Intrinsics` is added to `KAFKA_OPTS` by default (CVE-2026-114938). Set `kafka_jvm_disable_base64_intrinsics: false` to opt out.
- **AxonOps agent** — the role adds the `axonops` user to the `kafka` group and the `kafka` user to the `axonops` group so that `axon-agent` can access Kafka files without requiring root.
- **Latest version check**: the AxonOps agent is installed through the `agent` role, which checks `axon-agent` and the Kafka Java agent (`kafka_axonops_java_agent`, checked under the `kafka-agent` service key) against the latest AxonOps releases. See [Latest version check](agent.md#latest-version-check). The `kafka` role installs Java and Kafka before it runs the `agent` role, so with `axonops_version_check_fail_on_outdated: true` an old pin fails the play after those changes, before the agent packages. Set `axonops_version_check_enabled: false` to turn it off.

## License

Apache 2.0 — see [LICENSE](../../LICENSE) for details.

## Author

[AxonOps Limited](https://axonops.com)
