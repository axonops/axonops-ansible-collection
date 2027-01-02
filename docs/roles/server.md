# AxonOps Server Role

## Overview

The `server` role installs and configures the AxonOps Server, which is the core component for monitoring and managing Cassandra clusters. The AxonOps Server aggregates metrics, handles alerts, manages backups, and provides the API for the AxonOps Dashboard.

**Note**: This role is only needed for self-hosted deployments. If you're using AxonOps SaaS, you only need the `agent` role on your Cassandra nodes.

## Requirements

- Ansible 2.9 or higher
- Target system running a supported Linux distribution (RHEL, CentOS, Ubuntu, Debian)
- A search backend installed and running: either OpenSearch (use the `opensearch` role, preferred for on-premises) or Elasticsearch (use the `elastic` role)
- Cassandra installed for metrics storage (optional but recommended, use the `cassandra` role)
- `axon-server` 2.1.0 or later requires `axon-dash` 2.1.0 or later. The role fails before installing when `axon_dash_version`, or the `axon-dash` package already on the same host, is older.
- Sufficient system resources (minimum 4GB RAM, 20GB disk space)

## Role Variables

### Basic Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_server_state` | `present` | State of the server: `present` or `absent` |
| `axon_server_version` | `2.1.0` | Version of AxonOps Server to install. Set to `latest` to install the newest available package when none is installed |
| `axon_server_hum` | `false` | Enable Human Readable IDs |
| `axon_server_license_key` | - | License key for on-premises AxonOps deployment (required for self-hosted) |
| `axon_server_org_name` | - | Organisation name used by AxonOps Server (**required**). Lowercase letters, digits and dashes only; must start with a letter and must not end with a dash. |

### Network Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_server_listen_address` | `0.0.0.0` | IP address the server listens on |
| `axon_server_api_listen_address` | not set | IP address for the API port. If it is not set, the role writes no `api_host` |
| `axon_server_listen_port` | `8080` | API port (used by axon-dash to connect to axon-server) |
| `axon_server_agents_port` | `1888` | Agent port (used by axon-agent to connect to axon-server) |

With AxonOps Server and the dashboard on one host, the API does not have to be reachable from other hosts:

```yaml
axon_server_api_listen_address: 127.0.0.1
```

Agents still connect to `axon_server_listen_address` on port 1888. Do not use a loopback address when the dashboard runs on another host. Anything else that calls the API port from another host, such as the modules of the `configurations` role or the CLI, also stops working.

### Search Backend Configuration

AxonOps Server supports both OpenSearch and Elasticsearch as the search backend. OpenSearch is preferred
for new on-premises deployments. The same `axon_server_searchdb_*` variables are used for both.

**For AxonOps Server >= 2.0.4** (current syntax):

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_server_searchdb_hosts` | `["http://127.0.0.1:9200"]` | Array of search backend host URLs (OpenSearch or Elasticsearch) |
| `axon_server_searchdb_shards` | `1` | Number of shards for indices |
| `axon_server_searchdb_replicas` | `0` | Number of replicas for indices |
| `axon_server_searchdb_tls_skip_verify` | `false` | Skip TLS certificate verification (set to `true` when using auto-generated OpenSearch certificates) |
| `axon_server_searchdb_username` | - | Search backend username (required when OpenSearch Security plugin is enabled) |
| `axon_server_searchdb_password` | - | Search backend password |

**For older versions** (legacy syntax, pre-2.0.4):

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_server_searchdb_hosts` | `["http://127.0.0.1:9200"]` | Only the first entry is used, as `elastic_host` |
| `axon_server_searchdb_port` | `9200` | Search backend port (`elastic_port`) |

The username, password, shard, replica and `skip_verify` settings are not rendered for these versions.

### Cassandra Storage Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_server_cql_hosts` | `[]` | Array of Cassandra CQL endpoints (e.g., `["localhost:9042"]`) |
| `axon_server_username` | `cassandra` | Cassandra username |
| `axon_server_password` | `cassandra` | Cassandra password |
| `axon_server_local_dc` | `{{ cassandra_dc \| default('axonops') }}` | Local datacenter name |
| `axon_server_cql_keyspace_replication` | NetworkTopologyStrategy | Replication strategy for AxonOps keyspaces |

### TLS Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_server_tls_mode` | `disabled` | TLS mode: `disabled`, `TLS`, or `mTLS` |
| `axon_server_tls_certfile` | - | **Required** for `TLS` and `mTLS`. Server certificate path on the target host |
| `axon_server_tls_keyfile` | - | **Required** for `TLS` and `mTLS`. Server private key path on the target host |
| `axon_server_tls_cafile` | - | **Required** for `mTLS`. Path on the target host of the CA file that client certificates are checked with |
| `axon_server_tls_skipverify` | `false` | Boolean. Skip client certificate verification. Used by `mTLS` only |

### LDAP Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_server_ldap_enabled` | `false` | Enable LDAP authentication |
| `axon_server_ldap_setting` | - | LDAP configuration object (see example below) |

When `axon_server_ldap_enabled` is true, `axon_server_ldap_setting.port` is required and must be an integer between 1 and 65535. A numeric string such as `"636"` is converted to an integer when rendered; anything else fails the preflight check.

AxonOps Server can use any LDAP directory, including Active Directory, that has:

- an address that the axon-server host can reach, with LDAPS and a certificate that the host trusts
- an account that can search for people, for `bindDN` and `bindPassword`. Search access is enough
- one group for each AxonOps role, for `rolesMapping`
- the groups of each person in an attribute, for `rolesAttribute`. This is usually `memberOf`

`userFilter` finds the person who logs in. `%s` is replaced by the name that is typed. Most LDAP servers use `(uid=%s)`, and Active Directory uses `(sAMAccountName=%s)`. Active Directory was not tested with this collection.

LDAP needs a license key in `axon_server_license_key`. Without one, AxonOps Server ignores these settings.

[axon-server-ldap.yml](../../examples/axon-server-ldap.yml) is a complete playbook. The role writes the whole `axon-server.yml`, so run it with all the values of the original installation. These are the `axon_server_*` variables and, if they were set, `cassandra_dc` and the repository variables. The [AxonOps LDAP page](https://axonops.com/docs/authentication/ldap/) describes the settings.

No directory yet? The optional [openldap](openldap.md) role installs one.

### SAML Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_server_saml_enabled` | `false` | Enable SAML single sign-on. Cannot be combined with LDAP |
| `axon_server_saml_setting` | not set | SAML settings, written to `auth.settings` with the same keys and values |
| `axon_server_saml_certificate_src` | not set | Service certificate on the control node, copied to the path in `serviceCertificate` |
| `axon_server_saml_key_src` | not set | Private key on the control node, copied to the path in `serviceKey` |
| `axon_server_saml_idp_metadata_src` | not set | Identity provider metadata on the control node, copied to the path in `idpMetadataFile` |

SAML needs an AxonOps Enterprise license. Without one, AxonOps Server runs without authentication. The keys of `axon_server_saml_setting` and the steps at the identity provider are in [SAML single sign-on for self-hosted AxonOps](https://axonops.com/docs/authentication/saml-self-hosted/).

```yaml
axon_server_saml_enabled: true
axon_server_saml_setting:
  idpMetadataFile: saml_idp_metadata.xml
  entityId: http://axonops/
  serviceCertificate: axonops-saml.crt
  serviceKey: axonops-saml.key
  dashboardUrl: https://axonops.example.com/
  groupsAttribute: Role
  nameAttribute: name
  emailAttribute: email
  rolesMapping:
    _global_:
      superUserRole: axonops-superusers
      adminRole: axonops-admins
      backupAdminRole: axonops-backupadmins
      readOnlyRole: axonops-readonly

axon_server_saml_certificate_src: files/axonops-saml.crt
axon_server_saml_key_src: files/axonops-saml.key
axon_server_saml_idp_metadata_src: files/saml_idp_metadata.xml
```

The service key must be an RSA key, because AxonOps Server does not support EC keys for SAML. Create the key and certificate, then encrypt the key with Ansible Vault before it goes into version control. The role decrypts it when it copies the file:

```bash
openssl req -new -newkey rsa:3072 -sha256 -days 3650 -nodes -x509 \
  -subj "/CN=axonops-saml" -keyout files/axonops-saml.key -out files/axonops-saml.crt
ansible-vault encrypt files/axonops-saml.key
```

A relative path in the settings is relative to `/etc/axonops`. Any other folder must exist. Files that are already on the server only need their path in `axon_server_saml_setting`, and the `axonops` user must be able to read them. The role restarts AxonOps Server when one of the copied files changes.

`serviceCertificate`, `serviceKey` and `idpMetadataFile` also accept the content itself. File paths are the better choice for the key: an inline key is stored in `axon-server.yml`, and an unencrypted key in a variables file can appear in Ansible error messages.

The role stops before it changes anything when a required setting is missing, a source file is not found, `dashboardUrl` does not end with a slash, the `_global_` scope is missing, or a scope does not have all four roles. Use `""` for a role without a group.

After the first run every user signs in through the identity provider, so test with one user from each group. Users in no mapped group can sign in but have no access to any cluster.

### Retention Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_server_retention.events` | `4w` | Retention period for events |
| `axon_server_retention.security_events` | `8w` | Retention period for security events |
| `axon_server_retention.metrics.high_resolution` | `30d` | High-resolution metrics retention |
| `axon_server_retention.metrics.med_resolution` | `24w` | Medium-resolution metrics retention |
| `axon_server_retention.metrics.low_resolution` | `24M` | Low-resolution metrics retention |
| `axon_server_retention.metrics.super_low_resolution` | `3y` | Super low-resolution metrics retention |
| `axon_server_retention.backups.local` | `10d` | Local backup retention |
| `axon_server_retention.backups.remote` | `30d` | Remote backup retention |

### Notification Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_server_notification_interval` | `3h` | Interval between repeated notifications for the same alert |

### Reporting Configuration (Reports v2)

From Reports v2, the `axon_dash` config block and `axon_dash_url` option are removed from the
AxonOps Server config. This role only ever templated the scalar `axon_dash_url` (never an
`axon_dash:` block), and now gates it to `axon-server < 2.0.39`. For `axon_server_version` `latest`
or `>= 2.0.39` it instead templates `axon_reporting_url` from the variable below, telling the server
where to reach the reporting service (`axon-reporting`, installed by the `dash` role).

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_server_reporting_url` | `http://127.0.0.1:8081` | `AXON_REPORTING_URL`; where `axon-server` reaches the reporting service. Override when `axon-dash` is on a different host |

### Repository Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_server_public_repository` | `present` | Enable public repository |
| `axon_server_beta_repository` | `absent` | Enable beta repository |
| `axonops_debian_repository` | `deb https://packages.axonops.com/apt axonops-apt main` | Debian repository as `deb URI SUITE COMPONENT`, without options (e.g. an internal mirror) |
| `axonops_debian_repository_key_url` | `https://packages.axonops.com/apt/repo-signing-key.gpg` | URL of the Debian repository signing key. Hosts that already have the key keep it: if the mirror signs with another key, delete `/tmp/axonops-repo-signing-key.gpg` and `/usr/share/keyrings/axonops-archive-keyring.gpg` on them |
| `axonops_redhat_repository` | `https://packages.axonops.com/yum` | RedHat repository URL |

## Latest version check

Before the package install, the role compares `axon-server` with the latest release from the public AxonOps version service, through the [version_check](version_check.md) role. The request runs from the control node by default, at most once per run. The request itself gives up after 5 seconds, and the check never stops the install on its own.

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `axonops_version_check_enabled` | bool | `true` | `false` makes no request and shows no hints |
| `axonops_version_check_url` | str | `https://version.axonops.cloud/api/public/versions` | The version service, or an internal mirror that serves the same JSON object |
| `axonops_version_check_host` | str | `localhost` | The host the request runs from. A managed host needs Python 3.6 or later |
| `axonops_version_check_fail_on_outdated` | bool | `false` | `true` fails on a pinned version older than the latest release, before any package changes |

`axon_server_version` is a pin unless it is `latest`. A pinned version older than the latest release prints:

```text
WARNING: axon-server 2.1.0 is pinned (axon_server_version), but the latest release is 2.1.1.
```

With `axonops_version_check_fail_on_outdated: true` the play fails with the same line, followed by `Set axonops_version_check_fail_on_outdated: false to allow it.` It never fails when the service could not be checked.

A version that is not pinned gives no warning. After the install the role prints:

```text
axon-server 2.1.1 installed (latest release: 2.1.1).
```

When the service cannot be checked, the play prints `Could not check the latest AxonOps versions at <url>: <reason>. No version hints are shown.` once and goes on.

`axon_server_version` defaults to the pinned `2.1.0`. Once a newer server release exists, the role prints the warning on every run until `axon_server_version` is raised or set to `latest`.

To turn the check off, set `axonops_version_check_enabled: false`, or skip it for one run with `--skip-tags version_check`. The results are kept in the `axonops_version_check_results` fact. `ansible-playbook axonops.axonops.check_versions` reports the installed versions and installs nothing.

## Dependencies

- A search backend — one of:
  - OpenSearch (installed via `opensearch` role) — preferred for on-premises deployments
  - Elasticsearch (installed via `elastic` role) — for existing or legacy deployments
- Cassandra (optional but recommended, installed via `cassandra` role)
- Java (installed automatically by dependencies when using the `elastic` role)

## Example Playbooks

### Self-Hosted Server with OpenSearch (recommended for on-premises)

Deploy AxonOps Server with OpenSearch as the search backend. OpenSearch is deployed on the same host
using `single-node` mode with automatically generated TLS certificates:

```yaml
- name: Deploy AxonOps Server with OpenSearch
  hosts: axon-server
  become: true
  vars:
    # OpenSearch configuration
    opensearch_cluster_name: axonops
    opensearch_cluster_type: single-node
    opensearch_admin_password: "{{ vault_opensearch_admin_password }}"
    opensearch_domain_name: example.com

    # AxonOps Server configuration
    axon_server_org_name: "mycompany"
    axon_server_license_key: "your-license-key-here"
    axon_server_cql_hosts:
      - localhost:9042
    axon_server_searchdb_hosts:
      - "https://127.0.0.1:9200"
    axon_server_searchdb_username: admin
    axon_server_searchdb_password: "{{ vault_opensearch_admin_password }}"
    axon_server_searchdb_tls_skip_verify: true

  roles:
    - role: axonops.axonops.opensearch
      tags: opensearch
    - role: axonops.axonops.server
      tags: server
    - role: axonops.axonops.dash
      tags: dash
```

### Basic Self-Hosted Server with Elasticsearch

```yaml
- name: Deploy AxonOps Server
  hosts: axon-server
  become: true
  vars:
    axon_server_org_name: "mycompany"
    axon_server_license_key: "your-license-key-here"
    axon_server_cql_hosts:
      - localhost:9042
    axon_server_searchdb_hosts:
      - http://127.0.0.1:9200

  roles:
    - role: axonops.axonops.server
```

### Complete Server Stack

```yaml
- name: Deploy Complete AxonOps Server Stack
  hosts: axon-server
  become: true
  vars:
    install_cassandra: true
    install_elastic: true
    java_pkg: java-17-openjdk-headless

    # Cassandra Configuration
    cassandra_cluster_name: axonops
    cassandra_dc: default
    cassandra_rack: rack1
    axon_java_agent: "axon-cassandra5.0-agent-jdk17"
    axon_agent_server_host: localhost
    axon_agent_tls_mode: "disabled"
    axon_agent_customer_name: "mycompany"
    cassandra_start_on_boot: true
    cassandra_listen_address: "localhost"
    cassandra_rpc_address: "localhost"

    # Elasticsearch Configuration
    es_version: 7.17.0
    es_heap_size: 2g

    # AxonOps Server Configuration
    axon_server_org_name: "mycompany"
    axon_server_license_key: "your-license-key-here"
    axon_server_cql_hosts:
      - localhost:9042
    axon_server_searchdb_hosts:
      - http://127.0.0.1:9200
    axon_server_listen_address: 0.0.0.0

    # Dashboard Configuration
    axon_dash_listen_address: 0.0.0.0

  roles:
    - role: axonops.axonops.java
      tags: java

    - role: axonops.axonops.agent
      tags: agent

    - role: axonops.axonops.cassandra
      tags: cassandra
      when: install_cassandra

    - role: axonops.axonops.elastic
      tags: elastic
      when: install_elastic

    - role: axonops.axonops.server
      tags: server

    - role: axonops.axonops.dash
      tags: dash
```

### Server with External Cassandra

```yaml
- name: Deploy AxonOps Server with External Cassandra
  hosts: axon-server
  become: true
  vars:
    axon_server_org_name: "mycompany"
    axon_server_license_key: "your-license-key-here"
    axon_server_cql_hosts:
      - cassandra-1.example.com:9042
      - cassandra-2.example.com:9042
      - cassandra-3.example.com:9042
    axon_server_username: axonops_user
    axon_server_password: "{{ vault_cassandra_password }}"
    axon_server_local_dc: DC1
    axon_server_searchdb_hosts:
      - http://127.0.0.1:9200

  roles:
    - role: axonops.axonops.elastic
      tags: elastic

    - role: axonops.axonops.server
      tags: server
```

### Server with LDAP Authentication

```yaml
- name: Deploy AxonOps Server with LDAP
  hosts: axon-server
  become: true
  vars:
    axon_server_org_name: "mycompany"
    axon_server_license_key: "your-license-key-here"
    axon_server_cql_hosts:
      - localhost:9042
    axon_server_searchdb_hosts:
      - http://127.0.0.1:9200
    axon_server_ldap_enabled: true
    axon_server_ldap_setting:
      host: "ldap.example.com"
      port: 636
      useSSL: true
      startTLS: false
      insecureSkipVerify: false
      # serverName: "ldap.example.com"  # optional: override TLS SNI hostname (defaults to host)
      base: "dc=example,dc=com"
      bindDN: "cn=axonops-bind,ou=Services,dc=example,dc=com"
      bindPassword: "{{ vault_ldap_bind_password }}"
      userFilter: "(uid=%s)"  # Active Directory: (sAMAccountName=%s)
      rolesAttribute: memberOf
      callAttempts: 3
      rolesMapping:
        # Global defaults — applied to all clusters unless overridden below
        _global_:
          superUserRole: "cn=axonops_super,ou=Groups,dc=example,dc=com"
          adminRole: "cn=axonops_admin,ou=Groups,dc=example,dc=com"
          readOnlyRole: "cn=axonops_readonly,ou=Groups,dc=example,dc=com"
          backupAdminRole: "cn=axonops_backup,ou=Groups,dc=example,dc=com"
        # Optional: override roles for a specific cluster (org/type/cluster)
        mycompany/cassandra/prod:
          superUserRole: "cn=prod_superusers,ou=Groups,dc=example,dc=com"
          adminRole: none
          readOnlyRole: "cn=prod_readonly,ou=Groups,dc=example,dc=com"
          backupAdminRole: none

  roles:
    - role: axonops.axonops.server
```

### Server with Custom Retention

```yaml
- name: Deploy AxonOps Server with Custom Retention
  hosts: axon-server
  become: true
  vars:
    axon_server_org_name: "mycompany"
    axon_server_license_key: "your-license-key-here"
    axon_server_cql_hosts:
      - localhost:9042
    axon_server_searchdb_hosts:
      - http://127.0.0.1:9200
    axon_server_retention:
      events: 8w
      security_events: 12w
      metrics:
        high_resolution: 60d
        med_resolution: 48w
        low_resolution: 36M
        super_low_resolution: 5y
      backups:
        local: 7d
        remote: 90d

  roles:
    - role: axonops.axonops.server
```

### Server with Elasticsearch Authentication

```yaml
- name: Deploy AxonOps Server with Elasticsearch Security
  hosts: axon-server
  become: true
  vars:
    axon_server_org_name: "mycompany"
    axon_server_license_key: "your-license-key-here"
    axon_server_cql_hosts:
      - localhost:9042
    axon_server_searchdb_hosts:
      - https://127.0.0.1:9200
    axon_server_searchdb_username: elastic
    axon_server_searchdb_password: "{{ vault_elastic_password }}"
    axon_server_searchdb_tls_skip_verify: false

  roles:
    - role: axonops.axonops.server
```

### Multi-Organization Configuration

```yaml
- name: Deploy AxonOps Server for Multiple Organizations
  hosts: axon-server
  become: true
  vars:
    axon_server_license_key: "your-license-key-here"
    axon_server_cql_hosts:
      - localhost:9042
    axon_server_searchdb_hosts:
      - http://127.0.0.1:9200
    axon_server_org_name: "production"

  roles:
    - role: axonops.axonops.server
```

## Post-Installation

After installation, the AxonOps Server will be running on the configured listen address and port (default: `http://0.0.0.0:8080`).

### Initial Setup

1. Access the AxonOps Dashboard (typically on port 3000)
2. Log in with the default credentials (set during installation)
3. Configure your first organization and cluster
4. Install the AxonOps Agent on your Cassandra nodes

### Verify Installation

```bash
# Check server status
systemctl status axon-server

# Check server logs
journalctl -u axon-server -f

# Verify API is responding
curl http://localhost:8080/health
```

## Cassandra Keyspace Replication

The server creates several keyspaces in Cassandra. Configure replication appropriately:

```yaml
axon_server_cql_keyspace_replication: "{ 'class': 'NetworkTopologyStrategy', 'DC1': 3 }"
```

For single datacenter:
```yaml
axon_server_cql_keyspace_replication: "{ 'class': 'NetworkTopologyStrategy', 'DC1': 1 }"
```

For multiple datacenters:
```yaml
axon_server_cql_keyspace_replication: "{ 'class': 'NetworkTopologyStrategy', 'DC1': 3, 'DC2': 3 }"
```

## Version Compatibility

### Search Backend Configuration Format

The role automatically detects the server version and applies the appropriate configuration format:

- **Version >= 2.0.4** (or `latest`): Uses the `search_db.hosts` array format. Supports both OpenSearch and Elasticsearch. Set `axon_server_searchdb_hosts` to a list of host URLs
- **Version < 2.0.4**: Uses the legacy `elastic_host` and `elastic_port` format. Only Elasticsearch is supported with these older server versions

To upgrade an installed server, use the `upgrade_server` playbook described in [Upgrading Existing Deployments](../upgrading.md#axonops-server).

## Tags

| Tag | Tasks |
|-----|-------|
| `axon_server_repo` | Package repository setup |
| `axon_server_install` | Package installation |
| `axon_server_configure` | `axon-server.yml` configuration |
| `version_check` | Latest version check (also runs with `axon_server_install`) |

The role has no `server` tag. Use `tags: server` on the role entry in your play to select it as a whole.

## Notes

- **License Key**: A license key is required for on-premises/self-hosted AxonOps deployments. Set the `axon_server_license_key` variable with your license key. Contact AxonOps to obtain a license
- **SaaS vs Self-Hosted**: Only use this role for self-hosted deployments. For SaaS, use `agents.axonops.cloud` as your `axon_agent_server_host`
- **Resources**: Ensure adequate resources (minimum 4GB RAM recommended for production)
- **Backup**: Regularly backup the Cassandra cluster storing AxonOps data
- **Monitoring**: Monitor the AxonOps Server itself for health and performance
- **Security**: Configure TLS and authentication for production deployments
- **Configuration file permissions**: `/etc/axonops/axon-server.yml` holds the search database, CQL and LDAP passwords and the license key. It has mode `0640` and belongs to `axonops:axonops`, so only root and members of the `axonops` group can read it. The role does not show a diff for this file
- **High Availability**: For HA deployments, consider running multiple AxonOps Server instances behind a load balancer

## Firewall Configuration

Ensure the following ports are accessible:
- `8080` (or custom): AxonOps Server API (axon-dash to axon-server)
- `1888` (or custom): Agent communication (axon-agent to axon-server)
- `9042`: Cassandra CQL (if using local Cassandra)
- `9200`: OpenSearch or Elasticsearch HTTP API
- `9300`: OpenSearch or Elasticsearch transport port (multi-node clusters only)

## License

See the main collection LICENSE file.

## Author

AxonOps Limited
