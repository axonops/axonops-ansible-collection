# OpenSearch Role

## Overview

The `opensearch` role installs and configures OpenSearch on target nodes. It serves as the backend configuration and metrics store for self-hosted AxonOps Server deployments. The role supports both single-node development setups and multi-node production clusters, with full TLS security via the OpenSearch Security plugin. Certificates can be generated automatically or supplied from your own PKI.

**Note**: This role is only needed for self-hosted AxonOps deployments. AxonOps SaaS users do not need to install or manage OpenSearch.

## Requirements

- Ansible 2.10 or higher
- `ansible.posix` collection (`ansible-galaxy collection install ansible.posix`)
- Target nodes running a supported Linux distribution:
  - RHEL / AlmaLinux / Rocky Linux 8 or 9
  - Ubuntu (all supported releases)
  - Debian (all supported releases)
- The control node requires Java (JRE) if using `opensearch_tls_mode: generate`, as the certificate generation tool (`searchguard-tlstool`) is executed locally

## Role Variables

### Installation

| Variable | Default | Description |
|----------|---------|-------------|
| `opensearch_version` | `3.9.0` | OpenSearch version to install |
| `opensearch_download_url` | `https://artifacts.opensearch.org/releases/bundle/opensearch` | Base URL for the OpenSearch tar.gz download |
| `opensearch_checksum` | `""` | Tarball checksum in `algorithm:value` form (`sha512:...`). When empty, the SHA-512 is read from the `.sha512` file next to the tarball. A mismatch fails the role before anything is extracted. The value differs between `x64` and `arm64`, so set it per host group when `opensearch_arch` differs between hosts |
| `opensearch_arch` | derived from `ansible_architecture` | Bundle architecture: `x64` on x86_64 hosts, `arm64` on aarch64. Override only to force a specific bundle. |
| `opensearch_install_root` | `/usr/share/opensearch` | Directory where OpenSearch is extracted |
| `opensearch_conf_dir` | `{{ opensearch_install_root }}/config` | Configuration directory |
| `opensearch_user` | `opensearch` | System user that runs the OpenSearch process |
| `opensearch_group` | `opensearch` | System group for the OpenSearch process |

### Cluster Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `opensearch_cluster_name` | `opensearch` | Name of the OpenSearch cluster. Change this for every deployment — the role warns if you leave the default |
| `opensearch_cluster_type` | `multi-node` | Topology mode: `single-node` or `multi-node` |
| `opensearch_seed_hosts` | All hosts in the current play | List of hostnames or IPs used for node discovery (multi-node only). Defaults to all hosts in the current play |
| `opensearch_initial_cluster_manager_nodes` | All hosts in the current play | List of cluster-manager-eligible node names, written to `cluster.initial_cluster_manager_nodes` (multi-node only) |
| `opensearch_node_roles` | _(not set)_ | Comma-separated list of node roles (e.g. `cluster_manager, data, ingest`). When not set, the node takes all roles. Set per host in inventory |

### Network

| Variable | Default | Description |
|----------|---------|-------------|
| `opensearch_api_port` | `9200` | HTTP API port |
| `opensearch_network_host` | `{{ ansible_default_ipv4.address }}` | IP address or hostname OpenSearch binds to. Falls back to `0.0.0.0` when no default IPv4 address is detected |
| `opensearch_bootstrap_memory_lock` | `true` | Lock JVM heap in RAM to prevent swapping. Requires `LimitMEMLOCK=infinity` in the systemd unit, which this role sets automatically |

### JVM

| Variable | Default | Description |
|----------|---------|-------------|
| `opensearch_heap_size` | `1g` | JVM heap size. Applied to both `-Xms` and `-Xmx`. Use `g` for gigabytes or `m` for megabytes (e.g. `4g`, `512m`). As a rule of thumb, set this to no more than half of available RAM |
| `opensearch_jvm_disable_base64_intrinsics` | `true` | Add `-XX:-UseBASE64Intrinsics` to `jvm.options` (CVE-2026-114938 mitigation). Set to `false` to opt out |
| `opensearch_tmp_dir` | `/var/lib/opensearch/tmp` | Temporary directory for the JVM (`-Djava.io.tmpdir`) and the `OPENSEARCH_TMPDIR` environment variable in the systemd unit. Created by the role, owned by `opensearch:opensearch`, mode `0750`. Set to `""` to fall back to the distribution defaults |

### Security Plugin

| Variable | Default | Description |
|----------|---------|-------------|
| `opensearch_security_enabled` | `true` | Enable the OpenSearch Security plugin. When set to `false`, the cluster runs without TLS or authentication |
| `opensearch_admin_password` | _(required)_ | Password for the built-in `admin` user. Required when `opensearch_security_enabled` is `true`. Store with Ansible Vault |
| `opensearch_dashboards_password` | _(not set)_ | Password for the built-in `kibanaserver` user, used by OpenSearch Dashboards. Falls back to `opensearch_admin_password` when not set |
| `opensearch_auth_type` | `internal` | Authentication type: `internal` (username/password against local user database) or `oidc` (OpenID Connect) |

### TLS Mode

| Variable | Default | Description |
|----------|---------|-------------|
| `opensearch_tls_mode` | `generate` | How TLS certificates are provisioned: `generate` (self-signed, automatic) or `custom` (user-supplied from control node) |

#### TLS: `generate` mode

In `generate` mode, the role downloads and runs the `searchguard-tlstool` on the control node to create a root CA, per-node transport certificates, per-node HTTP certificates, and an admin client certificate. These are then distributed to each node. No manual certificate management is required.

| Variable | Default | Description |
|----------|---------|-------------|
| `opensearch_cert_valid_days` | `730` | Number of days the generated certificates remain valid |
| `opensearch_domain_name` | _(not set)_ | Domain suffix used in certificate Distinguished Names and DNS SANs (e.g. `example.com`). Required in generate mode |
| `opensearch_tlstool_url` | Maven Central `search-guard-tlstool-1.5.tar.gz` | Where the control node downloads `searchguard-tlstool`. Point at an internal mirror for air-gapped control nodes |
| `opensearch_tlstool_checksum` | `sha256:97efc3cb…` (tlstool 1.5) | Checksum of the archive as `<algorithm>:<hex digest>`; the download is retried and fails on mismatch (e.g. a truncated download). Update it if you change the URL to a different version |
| `opensearch_tlstool_local_archive` | `""` | Absolute path on the control node to a pre-downloaded tlstool archive (e.g. `~/Downloads/search-guard-tlstool-1.5.tar.gz`). When set, the role uses it instead of downloading; it must still match `opensearch_tlstool_checksum` |
| `opensearch_tlstool_java_home` | `""` | Java 11+ on the control node for the tlstool, e.g. the `jdk` directory of the OpenSearch archive; empty uses `java` from `PATH` |

#### TLS: `custom` mode

In `custom` mode, you supply all certificates yourself. The role copies them from the control node to each OpenSearch node. All variables in this section are required when `opensearch_tls_mode` is set to `custom`.

Certificate path values support Jinja2 expressions, which lets you reference per-host files using `{{ inventory_hostname }}`.

| Variable | Description |
|----------|-------------|
| `opensearch_tls_root_ca` | Path on the control node to the root CA certificate (PEM format) |
| `opensearch_tls_root_ca_key` | Path on the control node to the root CA private key |
| `opensearch_tls_admin_cert` | Path on the control node to the admin client certificate |
| `opensearch_tls_admin_key` | Path on the control node to the admin client private key |
| `opensearch_tls_node_cert` | Path on the control node to each node's transport certificate. Supports `{{ inventory_hostname }}` |
| `opensearch_tls_node_key` | Path on the control node to each node's transport private key. Supports `{{ inventory_hostname }}` |
| `opensearch_tls_node_http_cert` | Path on the control node to each node's HTTP (REST API) certificate. Supports `{{ inventory_hostname }}` |
| `opensearch_tls_node_http_key` | Path on the control node to each node's HTTP private key. Supports `{{ inventory_hostname }}` |
| `opensearch_tls_admin_dn` | Full Distinguished Name of the admin certificate, written to `plugins.security.authcz.admin_dn` in `opensearch.yml`. Example: `CN=admin,OU=Ops,O=Example Inc.,DC=example,DC=com` |
| `opensearch_tls_node_dn` | DN pattern that matches all node certificates, written to `plugins.security.nodes_dn`. Example: `CN=*.example.com,OU=Ops,O=Example Inc.,DC=example,DC=com` |

### Users, Roles and Role Mappings

Applied when the security plugin is enabled. Security configuration is written only on first initialisation, when certificates change, or when `opensearch_security_force_init` is `true`. Set it to `true` after changing any variable in this table on an existing cluster.

| Variable | Default | Description |
|----------|---------|-------------|
| `opensearch_users` | `[]` | Extra internal users, added next to the built-in `admin` and `kibanaserver`. Each entry needs `name` and `password` (hashed with `hash.sh`; never written in plain text). Optional keys: `backend_roles`, `opendistro_security_roles`, `attributes`, `description`, `reserved` |
| `opensearch_roles` | `{}` | Custom roles. Keys are role names; values use `cluster_permissions`, `index_permissions` (`index_patterns`, `allowed_actions`, `dls`, `fls`) and `tenant_permissions` (`tenant_patterns`, `allowed_actions`) |
| `opensearch_roles_mapping` | `{}` | Custom role mappings. Keys are role names; values use `backend_roles`, `users`, `hosts`, `description`, `reserved`. Mappings for `all_access`, `own_index`, `logstash`, `kibana_user`, `readall`, `manage_snapshots` and `kibana_server` are always included |
| `opensearch_security_force_init` | `false` | Re-apply the security configuration on an existing cluster |

Example:

```yaml
opensearch_security_force_init: true
opensearch_users:
  - name: reporting
    password: "{{ vault_reporting_password }}"
    opendistro_security_roles: [my_app_role]
opensearch_roles:
  my_app_role:
    cluster_permissions: [cluster_monitor]
    index_permissions:
      - index_patterns: ["my_app_*"]
        allowed_actions: [read]
```

### Custom Security Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `opensearch_custom_security_configs` | `[]` | List of Jinja2 template paths (relative to your playbook) to deploy into the `opensearch-security` configuration directory. Use this to supply custom `roles.yml`, `roles_mapping.yml`, and similar files |
| `opensearch_copy_custom_security_configs` | `false` | When `true`, deploys the templates listed in `opensearch_custom_security_configs` and reinitialises the security index using `securityadmin.sh` |

### OIDC Authentication

These variables apply when `opensearch_auth_type` is set to `oidc`.

| Variable | Description |
|----------|-------------|
| `opensearch_oidc.subject_key` | JWT claim to use as the username (e.g. `preferred_username`) |
| `opensearch_oidc.roles_key` | JWT claim to use for role mapping (e.g. `roles`) |
| `opensearch_oidc.connect_url` | OpenID Connect discovery endpoint URL |
| `opensearch_oidc.dashboards_url` | Public URL of OpenSearch Dashboards, used for OIDC redirects |

Example:

```yaml
opensearch_oidc:
  subject_key: preferred_username
  roles_key: roles
  connect_url: https://idp.example.com/.well-known/openid-configuration
  dashboards_url: https://dashboards.example.com
```

### System Tuning

The role applies the following kernel and system settings to every target node. All values are configurable.

| Variable | Default | Kernel parameter | Purpose |
|----------|---------|-----------------|---------|
| `opensearch_vm_max_map_count` | `262144` | `vm.max_map_count` | Required by OpenSearch for memory-mapped files. The default Linux value of `65530` is too low and prevents startup |
| `opensearch_fs_file_max` | `65536` | `fs.file-max` | Maximum number of open file descriptors system-wide |
| `opensearch_vm_swappiness` | `1` | `vm.swappiness` | Reduces the kernel's tendency to swap memory. A value of `1` is preferred over `0` to avoid OOM in edge cases |
| `opensearch_tcp_retries2` | `5` | `net.ipv4.tcp_retries2` | Reduces TCP timeout for failed connections between cluster nodes |
| `opensearch_disable_thp` | `true` | THP kernel subsystem | Disables Transparent Huge Pages for the current boot session and installs a `disable-thp` systemd service to persist across reboots. THP causes JVM performance problems and is not recommended for any JVM workload |

The systemd service unit also sets these resource limits regardless of tuning variables:

- `LimitNOFILE=65536` — maximum open file descriptors per process
- `LimitMEMLOCK=infinity` — required for `bootstrap.memory_lock: true`
- `LimitNPROC=4096` — maximum threads
- `LimitAS=infinity` — no virtual memory cap
- `LimitFSIZE=infinity` — no file size cap

### Snapshot Repositories (S3/GCS)

| Variable | Type | Default | Example | Description |
|----------|------|---------|---------|-------------|
| `opensearch_snapshot_enabled` | bool | `false` | `true` | Install the repository plugin, load credentials and register the repository |
| `opensearch_snapshot_type` | string | `s3` | `gcs` | Backend: `s3` (AWS S3 or any S3-compatible store) or `gcs` |
| `opensearch_snapshot_client` | string | `default` | `backups` | Client name used in the `s3.client.<client>.*` / `gcs.client.<client>.*` settings |
| `opensearch_snapshot_repository_name` | string | `<type>-snapshots` | `nightly` | Snapshot repository name |
| `opensearch_snapshot_bucket` | string | `""` | `opensearch-backups` | Bucket name. Required |
| `opensearch_snapshot_base_path` | string | `""` | `prod/cluster1` | Path prefix inside the bucket |
| `opensearch_snapshot_plugin_local_archive` | string | `""` | `/srv/plugins/repository-s3-3.9.0.zip` | Plugin zip on the control node, for hosts that cannot reach `artifacts.opensearch.org`. Must match `opensearch_version` |
| `opensearch_snapshot_s3_access_key` | string | `""` | `"{{ vault_s3_access_key }}"` | Static access key. Set together with the secret key |
| `opensearch_snapshot_s3_secret_key` | string | `""` | `"{{ vault_s3_secret_key }}"` | Static secret key |
| `opensearch_snapshot_s3_session_token` | string | `""` | `"{{ vault_s3_session_token }}"` | Optional session token for temporary credentials |
| `opensearch_snapshot_s3_region` | string | `""` | `eu-west-1`, `fsn1` | Signing region |
| `opensearch_snapshot_s3_endpoint` | string | `""` | `fsn1.your-objectstorage.com` | Endpoint for S3-compatible stores (Hetzner Object Storage, MinIO, Ceph RGW) |
| `opensearch_snapshot_s3_protocol` | string | `""` | `http` | `http` or `https`. Empty keeps the plugin default (`https`) |
| `opensearch_snapshot_s3_path_style_access` | bool | `false` | `true` | Use path-style URLs (`https://endpoint/bucket`) instead of virtual-hosted style |
| `opensearch_snapshot_s3_extra_settings` | dict | `{}` | `{disable_chunked_encoding: true}` | Other non-secret `s3.client.<client>.*` settings, for S3-compatible stores that need them (`signer_override`, `disable_chunked_encoding`, `legacy_md5_checksum_calculation`, timeouts) |
| `opensearch_snapshot_gcs_credentials_json` | string or mapping | `""` | `"{{ vault_gcs_sa_json }}"` | Service-account JSON |
| `opensearch_snapshot_gcs_project_id` | string | `""` | `my-project` | GCP project ID |
| `opensearch_snapshot_gcs_endpoint` | string | `""` | `https://storage.example.com` | Custom GCS endpoint |
| `opensearch_snapshot_policy` | dict | `{}` | see below | Snapshot Management policy. `name` is the policy name; the other keys are the `_plugins/_sm/policies` request body. `snapshot_config.repository` defaults to the repository name |

Credentials are written only to `opensearch.keystore` (owner `opensearch_user`, mode `0640`); they never appear in `opensearch.yml` or the Ansible output. Region, endpoint, protocol, path-style and project settings go into `opensearch.yml`.

The keystore is created without a password, so it is obfuscated rather than encrypted: protect it with file permissions and keep the source credentials in ansible-vault.

Leave the static credentials empty to use the instance identity instead: an EC2 instance profile or IRSA for S3, or GCE/GKE workload identity for GCS. The role then removes any credentials it previously stored for that client.

Installing the plugin or changing credentials restarts OpenSearch on every node at the same time. The repository and policy are registered once per cluster, and only when `opensearch_start_on_install` is `true`. Restoring snapshots is not automated.

Setting `opensearch_snapshot_enabled: false` later does not remove the plugin, the repository or the keystore credentials. Removing a key from `opensearch_snapshot_policy` does not remove it from an existing policy; delete the policy (`DELETE _plugins/_sm/policies/<name>`) and re-run the role.

### `/etc/hosts` Management

| Variable | Default | Description |
|----------|---------|-------------|
| `opensearch_populate_etc_hosts` | `true` | Add all hosts from the current play to `/etc/hosts` on each node. Useful when DNS is not available or not yet configured for cluster hostnames |
| `opensearch_domain_name` | _(not set)_ | Domain suffix appended to hostnames when writing `/etc/hosts` entries. Entries take the form `<ip> <hostname>.<domain> <hostname>` |

### Service Management

| Variable | Default | Description |
|----------|---------|-------------|
| `opensearch_start_on_boot` | `true` | Enable the `opensearch` systemd service to start automatically at boot |
| `opensearch_start_on_install` | `true` | Start OpenSearch immediately after the role finishes. When `false`, the service is configured but not started |

### IaC Mode

| Variable | Default | Description |
|----------|---------|-------------|
| `opensearch_iac_enable` | `false` | Enable Infrastructure-as-Code mode. When `true`, the role checks whether certificates exist on each node and regenerates them if any are missing. Also forces security index reinitialisation. Use this for pipelines that run the role repeatedly against existing clusters |

### Interrupted First Install

If the first run stops after the download, run the role again. It continues with the archive in `/tmp`.

If it stops while the archive is extracted, files can be missing, and the role does not always notice this. On a host without data, remove `opensearch_install_root` (`/usr/share/opensearch` by default) and `/tmp/opensearch-<version>-linux-<arch>.tar.gz`, and run the role again. The data is in `opensearch_install_root`, so do not remove it on a host that has been in use.

### Upgrading

For a rolling upgrade without an outage, including shard allocation and health checks, see [Upgrading Existing Deployments](../../docs/upgrading.md).

Change `opensearch_version` and re-run the role. When the installed version is older, the role downloads the new release, stops the service, backs up `config/` to `<opensearch_install_root>/config.pre-upgrade-<old version>/` (mode `0700`, kept after the upgrade), replaces everything in the install directory except `config`, `data` and `logs`, and starts the service. Downgrades fail with a message naming both versions.

- The new release's default configuration files are not applied. Compare the backup with the release notes and merge changes by hand.
- If a step fails, the role restores the previous distribution and restarts the service if it was running. The backup directory holds TLS keys when security is enabled, and one is kept per upgrade; remove old ones when no longer needed.
- Third-party plugins are removed with `plugins/` and must be reinstalled. The snapshot repository plugin is reinstalled when `opensearch_snapshot_enabled` is `true`; `opensearch_snapshot_plugin_local_archive` must match the new `opensearch_version`.
- A service that was stopped before the upgrade stays stopped when `opensearch_start_on_install` is `false`.
- The upgrade is in place and the node is offline while it runs. The role does not disable shard allocation or wait for green cluster health. On multi-node clusters, upgrade one node at a time (`serial: 1`) and check health between nodes.
- Skipping major versions is not supported by OpenSearch. Check the release notes before upgrading across a major version.

```yaml
- name: Upgrade OpenSearch one node at a time
  hosts: opensearch
  become: true
  serial: 1
  roles:
    - role: axonops.axonops.opensearch
      vars:
        opensearch_version: "3.9.0"
        # plus your existing variables
```

## Tags

Use tags to run only specific parts of the role:

| Tag | Tasks performed |
|-----|----------------|
| `hosts` | Populate `/etc/hosts` with cluster node entries |
| `tune` | Apply sysctl settings and Transparent Huge Pages configuration |
| `install` | Download, extract, and configure OpenSearch and its systemd unit |
| `security` | Configure the Security plugin, generate or deploy TLS certificates, and initialise the security index |
| `service` | Start the OpenSearch service and wait for it to become available |
| `health` | Query the cluster health API and display the result |
| `snapshot` | Install the snapshot repository plugin, load credentials and register the repository and policy |

Example — run only system tuning and installation:

```bash
ansible-playbook site.yml --tags tune,install
```

Example — skip the health check:

```bash
ansible-playbook site.yml --skip-tags health
```

## Dependencies

This role has no hard Ansible role dependencies. It does require the `ansible.posix` collection for the `sysctl` module used in system tuning:

```bash
ansible-galaxy collection install ansible.posix
```

When used as part of the full AxonOps stack, deploy this role before the `axonops.axonops.server` role.

## Example Playbooks

### Single-Node Development Cluster

The simplest configuration for local development or evaluation. Uses automatic certificate generation.

```yaml
- name: Deploy single-node OpenSearch
  hosts: opensearch
  become: true

  vars:
    opensearch_cluster_name: axonops-dev
    opensearch_cluster_type: single-node
    opensearch_heap_size: "1g"
    opensearch_admin_password: "{{ vault_opensearch_admin_password }}"
    opensearch_domain_name: example.com

  roles:
    - axonops.axonops.opensearch
```

### Multi-Node Production Cluster

A three-node cluster with automatically generated certificates. All nodes run the role in a single play, which causes the role to include all three in discovery and certificate generation automatically.

```yaml
- name: Deploy OpenSearch cluster
  hosts: opensearch
  become: true

  vars:
    opensearch_cluster_name: axonops-production
    opensearch_cluster_type: multi-node
    opensearch_heap_size: "8g"
    opensearch_admin_password: "{{ vault_opensearch_admin_password }}"
    opensearch_dashboards_password: "{{ vault_opensearch_dashboards_password }}"
    opensearch_domain_name: internal.example.com
    opensearch_cert_valid_days: 1095

  roles:
    - axonops.axonops.opensearch
```

Inventory for the above playbook:

```ini
[opensearch]
os-node-1.internal.example.com
os-node-2.internal.example.com
os-node-3.internal.example.com
```

### Multi-Node Cluster with Dedicated Roles

Use `opensearch_node_roles` in your inventory to separate cluster manager, data, and ingest responsibilities across nodes.

```ini
[opensearch]
os-manager-1.example.com opensearch_node_roles="cluster_manager"
os-manager-2.example.com opensearch_node_roles="cluster_manager"
os-manager-3.example.com opensearch_node_roles="cluster_manager"
os-data-1.example.com    opensearch_node_roles="data, ingest"
os-data-2.example.com    opensearch_node_roles="data, ingest"
```

```yaml
- name: Deploy OpenSearch with dedicated node roles
  hosts: opensearch
  become: true

  vars:
    opensearch_cluster_name: axonops-production
    opensearch_cluster_type: multi-node
    opensearch_heap_size: "16g"
    opensearch_admin_password: "{{ vault_opensearch_admin_password }}"
    opensearch_domain_name: example.com

  roles:
    - axonops.axonops.opensearch
```

### Custom TLS Certificates

Use certificates issued by your own CA instead of auto-generated self-signed certificates. All certificate files must exist on the control node before the play runs.

```yaml
- name: Deploy OpenSearch with custom TLS certificates
  hosts: opensearch
  become: true

  vars:
    opensearch_cluster_name: axonops-production
    opensearch_cluster_type: multi-node
    opensearch_heap_size: "8g"
    opensearch_admin_password: "{{ vault_opensearch_admin_password }}"
    opensearch_tls_mode: custom
    opensearch_tls_root_ca: /etc/pki/tls/opensearch/root-ca.pem
    opensearch_tls_root_ca_key: /etc/pki/tls/opensearch/root-ca.key
    opensearch_tls_admin_cert: /etc/pki/tls/opensearch/admin.pem
    opensearch_tls_admin_key: /etc/pki/tls/opensearch/admin.key
    # The inventory_hostname expression selects the correct file per node
    opensearch_tls_node_cert: "/etc/pki/tls/opensearch/{{ inventory_hostname }}.pem"
    opensearch_tls_node_key: "/etc/pki/tls/opensearch/{{ inventory_hostname }}.key"
    opensearch_tls_node_http_cert: "/etc/pki/tls/opensearch/{{ inventory_hostname }}_http.pem"
    opensearch_tls_node_http_key: "/etc/pki/tls/opensearch/{{ inventory_hostname }}_http.key"
    opensearch_tls_admin_dn: "CN=admin,OU=Ops,O=My Company,DC=example,DC=com"
    opensearch_tls_node_dn: "CN=*.example.com,OU=Ops,O=My Company,DC=example,DC=com"

  roles:
    - axonops.axonops.opensearch
```

### Without Security (Development Only)

Disables the Security plugin entirely. The cluster is accessible over plain HTTP with no authentication. **Do not use this in production.**

```yaml
- name: Deploy OpenSearch without security
  hosts: opensearch
  become: true

  vars:
    opensearch_cluster_name: axonops-test
    opensearch_cluster_type: single-node
    opensearch_security_enabled: false

  roles:
    - axonops.axonops.opensearch
```

### As Part of the Self-Hosted AxonOps Stack

Deploy OpenSearch alongside AxonOps Server and Dashboard in a single play. The role order matters: OpenSearch must be running before the server role starts.

```yaml
- name: Deploy self-hosted AxonOps stack
  hosts: axonops_server
  become: true

  vars:
    # OpenSearch
    opensearch_cluster_name: axonops
    opensearch_cluster_type: single-node
    opensearch_admin_password: "{{ vault_opensearch_admin_password }}"
    opensearch_domain_name: example.com

    # AxonOps Server
    axon_server_license_key: "{{ vault_axonops_license_key }}"
    axon_server_searchdb_hosts:
      - "https://127.0.0.1:9200"
    axon_server_searchdb_username: admin
    axon_server_searchdb_password: "{{ vault_opensearch_admin_password }}"
    axon_server_searchdb_tls_skip_verify: true

  roles:
    - axonops.axonops.opensearch
    - axonops.axonops.server
    - axonops.axonops.dash
```

### OIDC Authentication

Authenticate users against an external OpenID Connect provider such as Keycloak, Okta, or Azure AD.

```yaml
- name: Deploy OpenSearch with OIDC authentication
  hosts: opensearch
  become: true

  vars:
    opensearch_cluster_name: axonops-production
    opensearch_cluster_type: multi-node
    opensearch_heap_size: "8g"
    opensearch_admin_password: "{{ vault_opensearch_admin_password }}"
    opensearch_domain_name: example.com
    opensearch_auth_type: oidc
    opensearch_oidc:
      subject_key: preferred_username
      roles_key: roles
      connect_url: https://idp.example.com/auth/realms/axonops/.well-known/openid-configuration
      dashboards_url: https://dashboards.example.com

  roles:
    - axonops.axonops.opensearch
```

### IaC Pipeline (Idempotent Re-runs)

Enable `opensearch_iac_enable` when running the role from a CI/CD pipeline or applying it to a running cluster. The role checks whether certificates are present on each node and only regenerates or re-applies configuration when necessary.

```yaml
- name: Reconcile OpenSearch cluster state
  hosts: opensearch
  become: true

  vars:
    opensearch_cluster_name: axonops-production
    opensearch_cluster_type: multi-node
    opensearch_heap_size: "8g"
    opensearch_admin_password: "{{ vault_opensearch_admin_password }}"
    opensearch_domain_name: example.com
    opensearch_iac_enable: true

  roles:
    - axonops.axonops.opensearch
```

### Custom /tmp Directory

If `/tmp` is mounted with `noexec` on your hosts, OpenSearch cannot extract its native libraries there and will fail to start. CIS-hardened builds and Amazon Linux 2023 mount `/tmp` that way by default.

The role handles this out of the box: `opensearch_tmp_dir` defaults to `/var/lib/opensearch/tmp`, which the role creates as `opensearch:opensearch` with mode `0750`. That path is used for both `-Djava.io.tmpdir` in `jvm.options` and `Environment=OPENSEARCH_TMPDIR=` in the systemd unit, so plugins and helper scripts that read the environment variable land in the same place as the JVM.

`PrivateTmp=true` in the unit does not remove the `noexec` flag — a private `/tmp` namespace inherits the mount options of its parent mount.

Override the path when you want the directory somewhere else, or set `opensearch_tmp_dir: ""` to disable the override and use the distribution defaults.

```yaml
- name: Deploy OpenSearch with custom temp directory
  hosts: opensearch
  become: true

  vars:
    opensearch_cluster_name: axonops-production
    opensearch_cluster_type: multi-node
    opensearch_admin_password: "{{ vault_opensearch_admin_password }}"
    opensearch_domain_name: example.com
    opensearch_tmp_dir: /var/lib/opensearch/tmp

  roles:
    - axonops.axonops.opensearch
```

### S3 Snapshot Backups

Works with AWS S3 and with S3-compatible stores. The example below uses Hetzner Object Storage; for AWS, drop the endpoint and path-style settings and set the AWS region.

```yaml
- name: Deploy OpenSearch with S3 snapshots
  hosts: opensearch
  become: true

  vars:
    opensearch_cluster_name: axonops-production
    opensearch_admin_password: "{{ vault_opensearch_admin_password }}"
    opensearch_domain_name: example.com
    opensearch_snapshot_enabled: true
    opensearch_snapshot_type: s3
    opensearch_snapshot_bucket: opensearch-backups
    opensearch_snapshot_base_path: axonops-production
    opensearch_snapshot_s3_access_key: "{{ vault_s3_access_key }}"
    opensearch_snapshot_s3_secret_key: "{{ vault_s3_secret_key }}"
    opensearch_snapshot_s3_region: fsn1
    opensearch_snapshot_s3_endpoint: fsn1.your-objectstorage.com
    opensearch_snapshot_s3_path_style_access: true
    opensearch_snapshot_policy:
      name: daily
      creation:
        schedule:
          cron:
            expression: "0 2 * * *"
            timezone: UTC
      deletion:
        schedule:
          cron:
            expression: "0 3 * * *"
            timezone: UTC
        condition:
          max_age: 14d
          min_count: 1
      snapshot_config:
        indices: "*"

  roles:
    - axonops.axonops.opensearch
```

Check the repository after the run:

```bash
curl -k -u admin:<password> -X POST https://<node>:9200/_snapshot/s3-snapshots/_verify
```

### GCS Snapshot Backups

```yaml
- name: Deploy OpenSearch with GCS snapshots
  hosts: opensearch
  become: true

  vars:
    opensearch_cluster_name: axonops-production
    opensearch_admin_password: "{{ vault_opensearch_admin_password }}"
    opensearch_domain_name: example.com
    opensearch_snapshot_enabled: true
    opensearch_snapshot_type: gcs
    opensearch_snapshot_bucket: opensearch-backups
    opensearch_snapshot_gcs_project_id: my-project
    opensearch_snapshot_gcs_credentials_json: "{{ vault_gcs_service_account_json }}"

  roles:
    - axonops.axonops.opensearch
```

## How TLS Works

### Generate Mode (default)

1. The role downloads `searchguard-tlstool` to `/tmp/opensearch-nodecerts/` on the **control node** (once, using `run_once`).
2. A TLS configuration template is rendered that includes every node in the play with its hostname, FQDN, and IP address.
3. The tool generates a root CA, per-node transport certificates (separate from HTTP certificates), and an admin client certificate.
4. All generated certificates are copied to `{{ opensearch_conf_dir }}/` on each node.
5. The tool also produces an `opensearch.yml` snippet for each node, which the role appends to the main configuration file.
6. The `securityadmin.sh` script runs on one node to initialise the security index with the hashed user passwords.
7. The local temporary directory is cleaned up after distribution.

The generated certificates are created only once per cluster setup. To force regeneration on an existing cluster, set `opensearch_iac_enable: true`.

### Custom Mode

1. The role validates that all required certificate path variables are defined. The play fails immediately if any are missing.
2. Each certificate is copied from the control node to `{{ opensearch_conf_dir }}/` on the corresponding target node.
3. A TLS configuration block is appended to `opensearch.yml` referencing the deployed certificate files and the DN values you provided.
4. The security index is initialised as in generate mode.

## Post-Installation Verification

After the role completes, verify the cluster is healthy:

```bash
# With security enabled
curl -k -u admin:your_password \
  https://<node-ip>:9200/_cluster/health?pretty

# Without security
curl http://<node-ip>:9200/_cluster/health?pretty
```

Check the service status and logs:

```bash
systemctl status opensearch
journalctl -u opensearch -f
```

For a multi-node cluster, confirm all nodes have joined:

```bash
curl -k -u admin:your_password \
  https://<node-ip>:9200/_cat/nodes?v
```

## Notes

- **Cluster name warning**: The role issues a warning (but does not fail) when `opensearch_cluster_name` is left at the default value `opensearch`. Always set a meaningful cluster name for production deployments.

- **Memory lock**: `opensearch_bootstrap_memory_lock` is enabled by default. The systemd service unit sets `LimitMEMLOCK=infinity` automatically, so no additional configuration is needed on the host.

- **Multi-node bootstrap**: The role writes `cluster.initial_cluster_manager_nodes` to `opensearch.yml` from `opensearch_initial_cluster_manager_nodes` (default: all hosts in the play). It does not remove the setting after the cluster forms. When you add nodes to an existing cluster, set the variable explicitly to the original cluster-manager nodes.

- **Password hashing**: The role hashes `opensearch_admin_password` and `opensearch_dashboards_password` using the `hash.sh` utility bundled with OpenSearch. Plain-text passwords are never written to configuration files.

- **Custom internal users**: Define them with `opensearch_users` (see Users, Roles and Role Mappings). The role renders `internal_users.yml` from the variables; a `files/internal_users.yml` next to your playbook is not read.

- **Security index initialisation**: The `securityadmin.sh` script runs with `-nhnv` (no hostname verification) and `-icl` (ignore cluster leader). It runs on one node only (`run_once`). If the cluster is not yet fully formed when this runs, OpenSearch retries internally. Allow up to two minutes for the cluster to become available.

- **`/etc/hosts` population**: When `opensearch_populate_etc_hosts` is `true`, the role writes entries for every host in the current play to `/etc/hosts`. Entries are idempotent and managed within a marked block, so re-running the role safely updates them.

- **Supported architecture**: x86_64 and aarch64. The bundle architecture is selected automatically from `ansible_architecture` via `opensearch_arch` (`x64` / `arm64`); any other architecture is rejected by a preflight assert, since installing a bundle built for the wrong architecture leaves an unrunnable bundled JDK and the service fails at start with `Exec format error`. Note that CI exercises amd64 only.

## License

See the main collection `LICENSE` file.

## Author

AxonOps Limited
