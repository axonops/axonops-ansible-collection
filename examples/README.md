# AxonOps Ansible Collection Examples

This directory contains example playbooks demonstrating how to use the AxonOps Ansible Collection to deploy and manage Apache Cassandra clusters with AxonOps monitoring.

New to Ansible? Start with the [getting started course](../docs/getting-started/README.md), which explains each step and uses its own files.

## Available Examples

### Agent Deployment

#### [axon-agent.yml](axon-agent.yml)
Deploys AxonOps Agent alongside Apache Cassandra on target hosts.

**Features:**
- Installs Java 11
- Deploys Apache Cassandra 4.1
- Configures AxonOps Agent with Cassandra 4.1 agent
- Connects to AxonOps Server or SaaS

**Key Variables:**
- `axon_agent_version` / `axon_java_agent_version`: AxonOps Agent and Java agent versions (role defaults are empty, which installs the latest)
- `axon_java_agent`: Java agent package (e.g., `axon-cassandra4.1-agent`)
- `axon_agent_server_host`: AxonOps Server endpoint
- `axon_agent_customer_name`: Organization identifier. Lowercase letters, digits and dashes only; must start with a letter and must not end with a dash.
- `install_cassandra`: Set to `false` if Cassandra is already installed

### Server Deployment

#### [axon-server.yml](axon-server.yml)
Deploys a complete AxonOps Server stack including Cassandra, a search backend, and the AxonOps Dashboard.

**Components:**
- Apache Cassandra 5.0 (metrics storage)
- OpenSearch or Elasticsearch (search and configuration backend)
- AxonOps Server (API and backend)
- AxonOps Dashboard (web UI)
- AxonOps Agent (monitoring the local Cassandra)

**Key Variables:**
- `axon_server_cql_hosts`: Cassandra connection endpoints
- `axon_dash_listen_address`: Dashboard bind address
- `axon_server_searchdb_hosts`: Search backend endpoints (OpenSearch or Elasticsearch, server >= 2.0.4)
- `axon_server_searchdb_username` / `axon_server_searchdb_password`: Credentials (required for OpenSearch with Security plugin)
- `axon_server_searchdb_tls_skip_verify`: Set to `true` when using auto-generated OpenSearch TLS certificates

Login is off in this example, so everyone who can reach the dashboard can use it. Limit access to port 3000, and see [axon-server-ldap.yml](axon-server-ldap.yml) to set up login.

#### [axon-server-ldap.yml](axon-server-ldap.yml)
Connects AxonOps Server to an LDAP directory, so that people log in with their own accounts. It does not install a directory.

**Key Variables:**
- `ldap_host`, `ldap_base`: Address and base DN of the directory
- `ldap_bind_dn`, `vault_ldap_bind_password`: Account that looks up people. It needs search access only
- `ldap_user_filter`: `(uid=%s)` for most LDAP servers, `(sAMAccountName=%s)` for Active Directory (not tested)
- `ldap_*_group`: Directory group for each AxonOps role
- `axon_server_license_key`: Required. AxonOps Server ignores LDAP without a license

The playbook writes the whole `axon-server.yml`. Run it with all the values of the original installation, or the server can lose its organization name, its license or its Cassandra connection. The top of the playbook lists them.

#### [openldap.yml](openldap.yml)
Optional. Installs an OpenLDAP directory for people who have none. Skip it if there is already an LDAP server or Active Directory. At the end it prints the values for [axon-server-ldap.yml](axon-server-ldap.yml).

**Key Variables:**
- `openldap_tls_common_name`: Name that AxonOps Server uses to reach the directory
- `openldap_bind_user`, `openldap_bind_password`: Account that AxonOps Server uses to look up people (password in the vault)
- `openldap_users`: People and their groups
- `openldap_admin_password`: Password of the directory administrator (vault)

#### [opensearch.yml](opensearch.yml)
Deploys an OpenSearch cluster for use as the AxonOps Server search backend. OpenSearch is the preferred
search backend for on-premises deployments.

**Features:**
- Single-node development configuration (multi-node variant commented out)
- Automatic TLS certificate generation via searchguard-tlstool
- Security plugin with password hashing
- System tuning (vm.max_map_count, THP, memory lock)

**Key Variables:**
- `opensearch_version`: OpenSearch version (default: `3.9.0`)
- `opensearch_cluster_type`: `single-node` or `multi-node`
- `opensearch_admin_password`: Admin password (use Ansible Vault)
- `opensearch_domain_name`: Domain for certificate DNs

#### [air-gapped/](air-gapped/)
Deploys the same single-host AxonOps Server stack as `axon-server.yml` on a RHEL-family, Debian or Ubuntu host with no internet access.

**Features:**
- `fetch-bundle.sh` downloads and verifies the AxonOps RPMs or debs, the Cassandra and OpenSearch tarballs, the OpenSearch TLS tool and a Zulu 17 JRE on a connected machine
- The playbook installs the AxonOps packages and third-party downloads from the bundle, and fails early if the host can still reach `packages.axonops.com`
- `simulate-airgap.sh` blocks outbound traffic on a disposable test host so you can rehearse an offline install

**Key Variables:**
- `offline_bundle_dir`: Bundle location on the control node
- `offline_assert_no_internet`: Set to `false` to install from the bundle on a host that can reach the internet
- `axon_server_version`, `axon_agent_version`, `offline_dash_version`, `cassandra_version`, `opensearch_version`: Must match the versions passed to `fetch-bundle.sh`

See [air-gapped/README.md](air-gapped/README.md) for requirements and details.

### Cassandra Deployments

#### [cassandra-4.1.yml](cassandra-4.1.yml)
Deploys Apache Cassandra 4.1 with AxonOps Agent.

**Features:**
- Apache Cassandra 4.1.9
- Multi-node cluster support with seed configuration
- AxonOps Agent with Cassandra 4.1 integration

**Key Variables:**
- `cassandra_version`: Specific Cassandra version
- `cassandra_seeds`: Comma-separated list of seed nodes
- `cassandra_cluster_name`: Cluster identifier

#### [cassandra-5.0.yml](cassandra-5.0.yml)
Deploys Apache Cassandra 5.0 with AxonOps Agent (requires JDK 17).

**Features:**
- Apache Cassandra 5.0
- JDK 17 support
- AxonOps Agent with Cassandra 5.0 integration

**Key Variables:**
- `java_pkg`: Java package (e.g., `openjdk-17-jre-headless`)
- `axon_java_agent`: Use `axon-cassandra5.0-agent-jdk17`

### Kafka Deployments

#### [kafka.yml](kafka.yml)
Deploys Apache Kafka 4.0 in KRaft mode (no ZooKeeper) with the AxonOps Agent.

**Features:**
- Every host is a combined broker + controller; works for 1 or 3+ nodes
- Replication factors scale with the number of hosts (capped at 3)
- Java 17 installed by the kafka role
- AxonOps Agent pointed at the self-hosted AxonOps Server (SaaS option commented)

**Key Variables:**
- `kafka_node_id`: Unique per host, set in the inventory (`kafka1 kafka_node_id=1`)
- `kafka_axonops_org`: AxonOps organisation name (must match `axon_server_org_name`). Lowercase letters, digits and dashes only; must start with a letter and must not end with a dash.
- `kafka_axonops_cluster_name`: Cluster name shown in AxonOps
- `kafka_axonops_server_host`: AxonOps Server host, or remove it and set `kafka_axonops_key` for SaaS

See [docs/roles/kafka.md](../docs/roles/kafka.md) for TLS, SASL/SCRAM and ACL settings.

### Operations

#### [cassandra-rolling-start.yml](cassandra-rolling-start.yml)
Restarts Cassandra one node at a time. It now runs the playbook `axonops.axonops.rolling_restart`:
each node is drained and restarted, and the next node waits until every node is up again. It
stops before it touches a node if any node is down. It no longer starts or restarts `axon-agent`,
and the `state` variable is gone; to start stopped nodes, start the Cassandra service on each of
them.

```bash
ansible-playbook -i inventory cassandra-rolling-start.yml
```

#### Existing clusters

To connect a Cassandra cluster that this collection did not install, see
[Connecting an Existing Cassandra Cluster](../docs/existing-clusters.md).

## Prerequisites

1. **Ansible installed** on your control machine (version 2.10+), or a container runtime plus
   `ansible-navigator` — see [Running from a container with ansible-navigator](#running-from-a-container-with-ansible-navigator)
2. **SSH access** to target hosts with sudo privileges
3. **Inventory file** defining your host groups:
   - `cassandra`: Hosts for Cassandra nodes
   - `axon-server`: Hosts for AxonOps Server
   - `ldap`: Host for an OpenLDAP directory (only for [openldap.yml](openldap.yml))
4. **Network connectivity** between nodes for Cassandra cluster formation
5. **`community.general` collection** — required by the `openldap` role's LDAP modules (`ansible-galaxy collection install -r ../requirements.yml`). The role installs `python3-ldap` on the managed host itself.

## Quick Start

### 1. Install the Collection

```bash
ansible-galaxy collection install axonops.axonops
```

### 2. Create an Inventory File

```ini
[cassandra]
cassandra1 ansible_host=192.168.1.10
cassandra2 ansible_host=192.168.1.11
cassandra3 ansible_host=192.168.1.12

[axon-server]
axon-server1 ansible_host=192.168.1.20
```

### 3. Deploy AxonOps Server

```bash
ansible-playbook -i inventory examples/axon-server.yml
```

### 4. Deploy Cassandra with AxonOps Agent

```bash
ansible-playbook -i inventory examples/cassandra-4.1.yml
```

## Running from a container with ansible-navigator

[ansible-navigator.yml](ansible-navigator.yml) runs these playbooks inside the AxonOps
[Execution Environment](https://github.com/axonops/axonops-ansible-collection/blob/main/ci/execution-environment/README.md), so the control node needs no
Ansible install and no `ansible-galaxy` step — the collection and its dependencies are already in
the image.

```bash
pip install ansible-navigator
cd examples
ansible-navigator run axon-agent.yml -i inventory
```

That starts navigator's interactive TUI: number keys drill into a play, then a task, then the task
result; `Esc` goes back, `:q` quits, and `:doc <module>`, `:collections` and `:images` inspect the
environment. For plain streaming output — in CI, or when piping to a log — add `--mode stdout`.

Because `playbook-artifact` is enabled, each run is saved under `examples/artifacts/` and can be
re-examined later without re-running anything:

```bash
ansible-navigator replay artifacts/axon-agent-<timestamp>.json
```

Notes:

- Set `container-engine: podman` in the config if that is your runtime. This is also needed when
  `docker` on the host is a podman shim, which navigator cannot detect for itself.
- Navigator mounts `~/.ssh` into the container itself. Do not add your own volume mount for it —
  the container then fails to start with `duplicate mount destination`.
- Pin the image to a release tag rather than `:latest` so runs stay reproducible.

## Common Configuration Patterns

### Using AxonOps SaaS

Leave `axon_agent_server_host` unset (the role default is `agents.axonops.cloud`):

```yaml
vars:
  axon_agent_customer_name: "your-company-name"
  axon_agent_key: "your-agent-key"
```

### Using Self-Hosted AxonOps Server

Point agents to your AxonOps Server:

```yaml
vars:
  axon_agent_server_host: "{{ groups['axon-server'] | first }}"
  axon_agent_tls_mode: "disabled"  # or "TLS" for production
```

### Multi-DC Cassandra Cluster

Configure datacenter and rack topology:

```yaml
vars:
  cassandra_cluster_name: production
  cassandra_dc: dc1
  cassandra_rack: rack1
  cassandra_endpoint_snitch: GossipingPropertyFileSnitch
```

### Custom Cassandra Configuration

Override defaults from [roles/cassandra/defaults/main.yml](../roles/cassandra/defaults/main.yml):

```yaml
vars:
  cassandra_version: 4.1.9
  cassandra_max_heap_size: 8G
  cassandra_concurrent_reads: 64
  cassandra_concurrent_writes: 64
  cassandra_num_tokens: 256
```

## Important Notes

### Firewall Configuration

The examples disable `firewalld` for demonstration purposes. In production:

1. Remove the firewall disable task
2. Configure proper firewall rules for:
   - Cassandra: 7000 (storage), 7001 (SSL), 9042 (CQL), 7199 (JMX)
   - AxonOps Server: 1888 (agent connections), 8080 (API)
   - AxonOps Dashboard: 3000 (web UI)
   - OpenLDAP, if installed: 636 (LDAPS)
   - OpenSearch / Elasticsearch: 9200 (HTTP), 9300 (transport, multi-node only)

### TLS Configuration

For production deployments, enable TLS:

```yaml
vars:
  axon_agent_tls_mode: "TLS"
  cassandra_ssl_internode_encryption: "all"
  cassandra_ssl_client_encryption_enabled: true
```

### Version Compatibility

| Cassandra Version | Java Version | AxonOps Agent Package |
|-------------------|--------------|----------------------|
| 3.11.x           | Java 8       | axon-cassandra3.11-agent |
| 4.0.x            | Java 8/11    | axon-cassandra4.0-agent |
| 4.1.x            | Java 8/11    | axon-cassandra4.1-agent |
| 5.0.x            | Java 11/17   | axon-cassandra5.0-agent-jdk17 |

## Troubleshooting

### Check Service Status

```bash
ansible cassandra -i inventory -m shell -a "systemctl status cassandra axon-agent"
```

### View Logs

```bash
# Cassandra logs
tail -f /var/log/cassandra/system.log

# AxonOps Agent logs
journalctl -u axon-agent -f

# AxonOps Server logs
journalctl -u axon-server -f
```

### Verify Agent Connectivity

Check if agents are connecting to the server:

```bash
curl http://localhost:8080/api/v1/agents
```

## Additional Resources

- [AxonOps Documentation](https://docs.axonops.com/)
- [Role Defaults](../roles/)
- [Apache Cassandra Documentation](https://cassandra.apache.org/doc/)

## Support

For issues or questions:
- GitHub Issues: https://github.com/axonops/axonops-ansible-collection/issues
- AxonOps Support: support@axonops.com
