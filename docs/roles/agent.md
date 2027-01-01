# AxonOps Agent Role

## Overview

The `agent` role installs and configures the AxonOps Agent on Cassandra nodes. The AxonOps Agent collects metrics, logs, and diagnostic information from your Apache Cassandra or DataStax Enterprise (DSE) clusters and sends them to the AxonOps Server for monitoring and analysis.

To upgrade the agents on a running Cassandra cluster, use the playbook `axonops.axonops.upgrade_agents`: see [AxonOps agents](../upgrading.md#axonops-agents).

## Requirements

- Ansible 2.9 or higher
- Target system running a supported Linux distribution (RHEL, CentOS, Ubuntu, Debian)
- Apache Cassandra or DataStax Enterprise installed (or install it using the `cassandra` role)
- Network connectivity to AxonOps Server (self-hosted or SaaS)

## Role Variables

### Required Variables

| Variable | Description | Example |
|----------|-------------|---------|
| `axon_agent_server_host` | Server name or IP where the AxonOps server is running | `agents.axonops.cloud` or `192.168.1.10` |
| `axon_agent_customer_name` | Organization name to identify your deployment. Lowercase letters, digits and dashes only; must start with a letter and must not end with a dash. | `mycompany` |

### Java Agent Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_java_agent` | `axon-cassandra5.0-agent-jdk17` | Java agent version to install. Options: `axon-cassandra3.11-agent`, `axon-cassandra4.1-agent`, `axon-cassandra5.0-agent-jdk17`, `axon-dse6.0-agent`, `axon-dse6.7-agent`, `axon-dse5.1-agent`, or empty string to skip |
| `axon_agent_version` | `""` (latest) | Version of the `axon-agent` package to install. Required when `has_internet_access` is `false` |
| `axon_java_agent_version` | `""` (latest) | Version of the Java agent package to install, independently of `axon_agent_version`. Required for an offline install (`has_internet_access: false` or `axon_java_agent_force_offline_install: true`) when `axon_java_agent` is set |
| `axon_agent_download_path` | _unset_ | Offline install (`has_internet_access: false`): path on the control node to the `axon-agent` `.rpm` or `.deb`. Requires `axon_agent_version` |
| `axon_java_agent_download_path` | _unset_ | Offline install: path on the control node to the Java agent `.rpm` or `.deb`. Requires `axon_java_agent_version` |
| `has_internet_access` | `true` | When `false`, both packages are copied from the control node and installed |
| `axon_java_agent_force_offline_install` | `false` | Install only the Java agent from `axon_java_agent_download_path`, even with internet access |

### Network Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_agent_server_port` | `443` (SaaS) or `1888` (self-hosted) | Port to connect to AxonOps Server |
| `axon_agent_host_name` | `{{ ansible_hostname }}` | Override the agent hostname if needed |

### TLS Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_agent_tls_mode` | undefined | TLS mode: `disabled`, `TLS`, or `mTLS`. Leave undefined for the SaaS or the default server settings |
| `axon_agent_tls_certfile` | - | Path to the client certificate. Required for `mTLS`, not used for `TLS` |
| `axon_agent_tls_keyfile` | - | Path to the key of the client certificate. Required for `mTLS`, not used for `TLS` |
| `axon_agent_tls_cafile` | - | Path to CA certificate file |
| `axon_agent_tls_skipverify` | `false` | Skip server certificate verification (TLS/mTLS) |

### Cassandra Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_agent_cassandra_config_directory` | - | Path to Cassandra configuration directory (e.g., `/opt/cassandra/conf`) to enable automatic agent configuration in `cassandra-env.sh` |
| `axon_agent_cassandra_config` | - | Configuration line to add to `cassandra-env.sh`. Preferred for agents >= 1.1.0 (Cassandra 3.11/4.0/4.1/5.0): `. /usr/share/axonops/axonops-jvm.options`. Older agents: `JVM_OPTS="$JVM_OPTS -javaagent:/usr/share/axonops/axon-cassandra4.0-agent.jar=/etc/axonops/axon-agent.yml"` |

### Other Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_agent_start_at_boot` | `true` | Enable the agent to start at boot |
| `axon_agent_state` | `present` | State of the agent: `present` or `absent` |
| `axon_agent_needrestart_exclude` | `[]` | Debian/Ubuntu: systemd units, e.g. `["cassandra"]`, that `needrestart` must not restart after a package upgrade. Written to `/etc/needrestart/conf.d/axonops.conf` |
| `axon_agent_ntp_server` | undefined | NTP server written to `axon-agent.yml`. Not set by default |
| `axon_agent_key` | - | Agent key for the AxonOps server or SaaS organisation |
| `axon_agent_cluster_name` | - | Cluster name reported by the agent |
| `axon_agent_limitnofile` | - | If set, adds a systemd drop-in with `LimitNOFILE` for `axon-agent` |
| `axon_agent_hostid` | - | If set, writes `/var/lib/axonops/hostId` |
| `axon_agent_kafka_config_directory` | - | Kafka `bin` directory; when set, adds `axon_agent_kafka_config` to `kafka-server-start.sh` |
| `axon_agent_kafka_config` | - | Line added to `kafka-server-start.sh` (e.g. `. /usr/share/axonops/axonops-jvm.options`) |
| `axon_agent_kafka_client_properties` | `""` | Path to a Kafka `client.properties` file used by the AxonOps Kafka admin client |
| `axon_agent_jvm_options` | - | If set, replaces the content of `/usr/share/axonops/axonops-jvm.options` |
| `axon_agent_install` / `axon_agent_configure` | `true` | Run the install and configure task files |
| `axon_agent_sudoers` | rule for `systemctl start`, `restart`, `stop` and `status` of `cassandra` | Content of `/etc/sudoers.d/axonops`. Checked with `visudo` before it is written (unchecked if visudo is not installed). Set to `""` to skip the file |

## Latest version check

Before the package install, the role compares `axon-agent` with the latest release from the public AxonOps version service, through the [version_check](version_check.md) role. The request runs from the control node by default, at most once per run. The request itself gives up after 5 seconds, and the check never stops the install on its own.

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `axonops_version_check_enabled` | bool | `true` | `false` makes no request and shows no hints |
| `axonops_version_check_url` | str | `https://version.axonops.cloud/api/public/versions` | The version service, or an internal mirror that serves the same JSON object |
| `axonops_version_check_host` | str | `localhost` | The host the request runs from. A managed host needs Python 3.6 or later |
| `axonops_version_check_fail_on_outdated` | bool | `false` | `true` fails on a pinned version older than the latest release, before the agent role changes any package |

The Java agent in `axon_java_agent` is checked too: Cassandra Java agents against `cassandra-agent`, Kafka Java agents against `kafka-agent`. DSE Java agents, Java agents whose releases stopped at 1.0.x (`axon-cassandra3.0-agent`, `axon-cassandra2.2-agent`, `axon-kafka2-agent`) and an empty `axon_java_agent` get no hint. The full list is in [version_check](version_check.md#packages-and-service-keys). `axon_agent_version` and `axon_java_agent_version` are pins when they are not empty. A pinned version older than the latest release prints:

```text
WARNING: axon-agent 2.0.30 is pinned (axon_agent_version), but the latest release is 2.0.36.
```

With `axonops_version_check_fail_on_outdated: true` the play fails with the same line, followed by `Set axonops_version_check_fail_on_outdated: false to allow it.` It never fails when the service could not be checked. The failure comes before the agent role changes any package. When the `kafka` role runs the agent role, Java and Kafka are already installed by then, so the failure comes after those changes.

A version that is not pinned gives no warning. After the install the role prints:

```text
axon-agent 2.0.36 installed (latest release: 2.0.36).
```

When the service cannot be checked, the play prints `Could not check the latest AxonOps versions at <url>: <reason>. No version hints are shown.` once and goes on.

To turn the check off, set `axonops_version_check_enabled: false`. The results are kept in the `axonops_version_check_results` fact. `ansible-playbook axonops.axonops.check_versions` reports the installed versions and installs nothing.

## Dependencies

None

## Example Playbooks

### Basic Agent Installation with SaaS

```yaml
- name: Install AxonOps Agent for SaaS
  hosts: cassandra
  become: true
  vars:
    axon_agent_customer_name: mycompany
    axon_java_agent: "axon-cassandra4.1-agent"

  roles:
    - role: axonops.axonops.agent
```

### Agent with Self-Hosted Server

```yaml
- name: Install AxonOps Agent with Self-Hosted Server
  hosts: cassandra
  become: true
  vars:
    axon_agent_server_host: "{{ groups['axon-server'] | first }}"
    axon_agent_customer_name: mycompany
    axon_java_agent: "axon-cassandra5.0-agent-jdk17"
    axon_agent_version: "2.0.36"
    axon_java_agent_version: "1.1.3"

  roles:
    - role: axonops.axonops.agent
      tags: agent
```

### Agent with TLS Enabled

```yaml
- name: Install AxonOps Agent with TLS
  hosts: cassandra
  become: true
  vars:
    axon_agent_server_host: axon-server.example.com
    axon_agent_customer_name: mycompany
    axon_java_agent: "axon-cassandra4.1-agent"
    axon_agent_tls_mode: "TLS"
    axon_agent_tls_cafile: /etc/axonops/certs/ca.crt

  roles:
    - role: axonops.axonops.agent
```

### Complete Stack: Java, Agent, and Cassandra

```yaml
- name: Deploy Complete Cassandra Stack with AxonOps
  hosts: cassandra
  become: true
  vars:
    axon_agent_server_host: "{{ groups['axon-server'] | first }}"
    axon_agent_customer_name: mycompany
    axon_java_agent: "axon-cassandra4.1-agent"
    java_pkg: java-11-openjdk-headless
    cassandra_dc: "DC1"
    cassandra_cluster_name: "production"
    cassandra_seeds: "{{ groups['cassandra'] | map('extract', hostvars, ['ansible_default_ipv4', 'address']) | list | first }}"

  roles:
    - role: axonops.axonops.java
      tags: java

    - role: axonops.axonops.agent
      tags: agent

    - role: axonops.axonops.cassandra
      tags: cassandra
```

### Agent with Automatic Cassandra Configuration

```yaml
- name: Install AxonOps Agent with Auto-Configuration
  hosts: cassandra
  become: true
  vars:
    axon_agent_server_host: "{{ groups['axon-server'] | first }}"
    axon_agent_customer_name: mycompany
    axon_java_agent: "axon-cassandra4.1-agent"
    # Automatically configure cassandra-env.sh
    axon_agent_cassandra_config_directory: /opt/cassandra/conf
    # Preferred for AxonOps agents >= 1.1.0 (3.11/4.0/4.1/5.0 all ship this file):
    axon_agent_cassandra_config: '. /usr/share/axonops/axonops-jvm.options'
    # Older agents that do not ship the options file use the raw -javaagent line:
    # axon_agent_cassandra_config: 'JVM_OPTS="$JVM_OPTS -javaagent:/usr/share/axonops/axon-cassandra4.0-agent.jar=/etc/axonops/axon-agent.yml"'

  roles:
    - role: axonops.axonops.agent
```

## Notes

- **Sudoers Configuration**: The role writes `axon_agent_sudoers` to `/etc/sudoers.d/axonops` so the axonops user can manage the Cassandra service. The file is checked with `visudo -cf` before it is written. An invalid `axon_agent_sudoers` fails the run with `failed to validate` and leaves the existing file unchanged, so a typo cannot break sudo on the host. A colon in a service name (for example `cassandra:dc1`) is a sudoers syntax error and is refused the same way. If `/usr/sbin/visudo` is missing (sudo not installed), the file is written as before without a syntax check, and the role prints one message saying so. Set `axon_agent_sudoers: ""` to skip the file
- **Automatic Cassandra Configuration**: You can optionally configure the role to automatically add the AxonOps agent configuration to Cassandra's `cassandra-env.sh` file by setting `axon_agent_cassandra_config_directory` and `axon_agent_cassandra_config`. Prefer sourcing the options file (`. /usr/share/axonops/axonops-jvm.options`), shipped by AxonOps Cassandra agents >= 1.1.0 for 3.11/4.0/4.1/5.0; older agents use the raw `-javaagent:` line. The role matches any existing AxonOps line and replaces it, so switching methods on an existing install does not add the agent twice. Check the [AxonOps documentation](https://axonops.com/docs/get_started/agent_setup/) for the correct configuration line for your Cassandra version
- **Agent Config Permissions**: `/etc/axonops/axon-agent.yml` holds the agent key and is written with mode `0640`, as the [AxonOps documentation](https://axonops.com/docs/get_started/agent_setup/) recommends. The Cassandra/Kafka service user must be in the `axonops` group to read it (the `cassandra` and `kafka` roles do this)
- **needrestart**: upgrading the axon-agent or Java agent package can make `needrestart`, in automatic mode, restart the Cassandra or Kafka service (whose JVM holds the Java agent jar open) on every host of the play at once. The [AxonOps documentation](https://axonops.com/docs/get_started/agent_setup/) warns about this and recommends removing `needrestart`; `axon_agent_needrestart_exclude` keeps it but leaves the restart to you.
- **Service Configuration**: By default, the role does not include the service-specific configuration in `axon-agent.yml` unless `axon_agent_include_service_config` is set to `true`
- **Repository Management**: The role supports public, beta, and dev repositories. Use `axon_agent_public_repository`, `axon_agent_beta_repository`, and `axon_agent_dev_repository` to control which repositories are enabled. On Debian, `axonops_debian_repository` and `axonops_debian_repository_key_url` point the public one at an internal mirror
- **Offline Installation**: For air-gapped environments, set `has_internet_access: false`. Both packages are then copied from the control node (`axon_agent_download_path` and `axon_java_agent_download_path`) and installed. With internet access, `axon_java_agent_force_offline_install: true` installs only the Java agent from `axon_java_agent_download_path`. An offline install needs `axon_java_agent_version` and `axon_java_agent_download_path` unless `axon_java_agent` is empty; with `has_internet_access: false` it also needs `axon_agent_version` and `axon_agent_download_path`

## Tags

The latest version check is tagged `version_check`; `--skip-tags version_check` skips it. The role defines no other tags. Apply a tag to the role in the playbook (for example `tags: axonops-agent`) to run it selectively.

## License

See the main collection LICENSE file.

## Author

AxonOps Limited
