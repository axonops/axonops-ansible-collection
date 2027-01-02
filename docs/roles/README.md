# AxonOps Ansible Collection - Role Documentation

This directory contains detailed documentation for each role in the AxonOps Ansible Collection.

New to Ansible? Start with the [getting started course](../getting-started/README.md).

Upgrading a running cluster: see [Upgrading Existing Deployments](../upgrading.md).

## Available Roles

### Core AxonOps Components

#### [agent](agent.md)
Installs and configures the AxonOps Agent on Cassandra nodes for monitoring and metric collection.

**Use when**: You want to monitor your Cassandra cluster with AxonOps (required on all Cassandra nodes).

#### [server](server.md)
Installs and configures the AxonOps Server for self-hosted deployments.

**Use when**: You're deploying AxonOps on-premises instead of using the SaaS offering.

#### [dash](dash.md)
Installs and configures the AxonOps Dashboard web interface.

**Use when**: You're deploying a self-hosted AxonOps Server and need the web UI (typically installed alongside the server).

#### [configurations](configurations.md)
Configures alerts, integrations, and monitoring settings for AxonOps.

**Use when**: You need to automate the configuration of alerts, Slack/PagerDuty integrations, or backup policies.

#### [cqlai](cqlai.md)
Installs and configures CQL AI, an AI-powered CQL shell for Apache Cassandra that provides natural-language query assistance and confirmation prompts for destructive statements.

**Use when**: You want to deploy the CQL AI tool on Cassandra nodes for AI-assisted query development and cluster exploration.

### Kubernetes

#### [k8ssandra](k8ssandra.md)
Deploys and manages Cassandra 5.x clusters on Kubernetes using the K8ssandra operator with AxonOps container images.

**Use when**: You want to run Cassandra on Kubernetes with AxonOps monitoring. Handles cert-manager, k8ssandra-operator, and cluster CR deployment.

#### [strimzi](strimzi.md)
Deploys and manages Apache Kafka clusters on Kubernetes using the Strimzi operator with AxonOps container images.

**Use when**: You want to run Kafka on Kubernetes with AxonOps monitoring. Handles Strimzi operator, broker/controller node pools, and optional Kafka Connect.

#### [operator](operator.md)
Installs the AxonOps Kubernetes operator via its OCI Helm chart and deploys `AxonOpsPlatform` custom resources that bring up the full AxonOps server stack (axon-server, dashboard, timeseries database, and search) on Kubernetes.

**Use when**: You want to run the AxonOps server stack natively on Kubernetes. The operator manages the full lifecycle of AxonOps platform components via a single custom resource.

### Infrastructure Components

#### [chrony](chrony.md)
Installs and configures chrony (`chronyd`) for NTP time synchronization.

**Use when**: Deploying Cassandra, Kafka, or OpenSearch — accurate, synchronized clocks are
critical for timestamp-based conflict resolution, log/retention timing, and cluster health.
Standalone role with no dependencies; recommended on every Cassandra, Kafka, and OpenSearch
host.

#### [cassandra](cassandra.md)
Installs and configures Apache Cassandra (versions 3.11, 4.x, and 5.x).

**Use when**: You need to deploy new Cassandra nodes or manage existing installations.

Why `root` owns the files Cassandra only reads, and what each owner and mode is for: [Cassandra file ownership](cassandra-file-ownership.md).

#### [kafka](kafka.md)
Installs and configures Apache Kafka in KRaft mode (no ZooKeeper). Supports combined broker+controller nodes, dedicated broker-only nodes, and dedicated controller-only nodes.

**Use when**: You need to deploy a native Kafka cluster on VMs or bare metal with AxonOps monitoring.

#### [opensearch](opensearch.md)
Installs and configures OpenSearch as the search backend for AxonOps Server.

**Use when**: Deploying a self-hosted AxonOps Server. OpenSearch is the preferred search backend for on-premises deployments. It provides full TLS security, multi-node clustering, and active open-source maintenance.

#### [elastic](elastic.md)
Installs and configures Elasticsearch for AxonOps Server configuration storage.

**Use when**: You have an existing Elasticsearch deployment or are migrating from an older AxonOps installation. For new on-premises deployments, prefer `opensearch`.

#### [java](java.md)
Installs Java (OpenJDK or Azul Zulu) on target systems.

**Use when**: Deploying Cassandra, Elasticsearch, or any Java-dependent component.

### Security Roles

#### [openldap](openldap.md)
Optional. Installs an OpenLDAP directory with users and groups, for people who have no directory yet.

**Use when**: AxonOps users need to log in, and there is no LDAP server or Active Directory to connect to. With an existing directory, only the [server](server.md#ldap-configuration) role is needed.

#### [nodetool](nodetool.md)
Installs a `nodetool` front door that runs `nodetool` as the `cassandra` user through `sudo`, with its own command list for readers, operators and the AxonOps agent. It adds the JMX login itself and writes a log record for each call. See also [nodetool security](nodetool-security.md).

**Use when**: Cassandra runs with `cassandra_jmx_password`, and people or services need `nodetool` without the password on the command line and without the `cassandra` group.

#### [cassandra_access](cassandra_access.md)
Replaces the default Cassandra superuser, sets the replication of `system_auth`, and creates database roles and users. Runs once, on the first Cassandra node.

**Use when**: A Cassandra cluster with `PasswordAuthenticator` still has the default login `cassandra`, or needs roles and users managed from the inventory.

### Security Roles (continued)

#### [pki](pki.md)
Private CA and Cassandra node certificates, created and renewed by Ansible.

**Use when**: Cassandra nodes need TLS certificates and there is no company CA or OpenBao. The CA keys stay on the CA host, the node keys stay on the nodes.

The playbook `axonops.axonops.issue_client_certificate` creates the CA files and truststores for an application. See [Files for an application](pki.md#files-for-an-application).

#### [pki_agent](pki_agent.md)
Automated PKI certificate management using OpenBao Agent.

**Use when**: You want certificates for Cassandra, OpenSearch or other services issued and renewed from OpenBao.

### Utility Roles

#### [preflight](preflight.md)
Performs pre-installation checks to ensure systems meet requirements.

**Use when**: Before deploying Cassandra or AxonOps components to validate system readiness.

#### [version_check](version_check.md)
Compares installed and pinned AxonOps versions with the latest releases from the public AxonOps version service. The `agent`, `server` and `dash` roles run it before their install; `axonops.axonops.check_versions` runs it as a read-only report.

**Use when**: Checking whether AxonOps components are behind the latest release. Turn it off with `axonops_version_check_enabled: false`.

#### [docker](../../roles/docker/README.md)
Installs Docker CE and the Compose plugin on Linux.

**Use when**: You use `devcluster`, or need Docker on the target host. Has no page in this directory; see the role README.

### Development and Demo

#### [devcluster](../../roles/devcluster/README.md)
Deploys an AxonOps stack (OpenSearch, axon-server, axon-dash, one to three Cassandra nodes) as Docker Compose services. Has no page in this directory; see the role README.

**Use when**: You want a throwaway dev or demo environment. Not suitable for production.

## Quick Reference

| Role | Purpose | Typically Used With |
|------|---------|-------------------|
| **agent** | Monitor Cassandra clusters | Cassandra nodes |
| **server** | Self-hosted AxonOps backend | OpenSearch (preferred) or Elastic, Cassandra (optional) |
| **dash** | Web UI for AxonOps | Server |
| **configurations** | Alert configuration | Server |
| **cqlai** | AI-powered CQL shell for Cassandra | Cassandra nodes |
| **operator** | AxonOps operator and platform on Kubernetes | Kubernetes cluster |
| **k8ssandra** | Cassandra on Kubernetes | Kubernetes cluster |
| **strimzi** | Kafka on Kubernetes | Kubernetes cluster |
| **chrony** | NTP time synchronization | Cassandra, Kafka, OpenSearch nodes |
| **cassandra** | Apache Cassandra installation | Agent, Java, Chrony |
| **kafka** | Apache Kafka (KRaft) installation | Agent, Chrony |
| **opensearch** | OpenSearch installation (preferred for on-premises) | Server, Chrony |
| **elastic** | Elasticsearch installation (legacy / existing deployments) | Server |
| **java** | Java installation | Cassandra, Elastic |
| **openldap** | LDAP directory for people who have none (optional) | Server |
| **pki** | Private CA and node certificates | Cassandra nodes |
| **nodetool** | nodetool front door, tiers and records | Cassandra nodes |
| **pki_agent** | OpenBao-managed certificates | Cassandra, OpenSearch nodes |
| **cassandra_access** | Superuser, database roles and users | Cassandra nodes (runs once) |
| **preflight** | System validation | Before any installation |
| **version_check** | Installed and pinned AxonOps versions against the latest releases | Agent, server, dash |
| **docker** | Docker CE and Compose plugin | Devcluster |
| **devcluster** | Docker Compose dev/demo stack (not for production) | Docker |

## Common Deployment Patterns

### Pattern 1: Monitor Existing Cassandra Cluster (SaaS)

Deploy AxonOps Agent on existing Cassandra nodes to monitor with AxonOps SaaS:

```yaml
- hosts: cassandra
  roles:
    - role: axonops.axonops.agent
```

**Roles needed**: `axonops.axonops.agent`

**See**: [agent.md](agent.md)

---

### Pattern 2: New Cassandra Cluster with Monitoring (SaaS)

Deploy new Cassandra cluster with AxonOps monitoring:

```yaml
- hosts: cassandra
  roles:
    - role: axonops.axonops.preflight
    - role: axonops.axonops.chrony
    - role: axonops.axonops.java
    - role: axonops.axonops.agent
    - role: axonops.axonops.cassandra
```

**Roles needed**: `axonops.axonops.preflight`, `axonops.axonops.chrony`, `axonops.axonops.java`, `axonops.axonops.agent`, `axonops.axonops.cassandra`

**See**: [cassandra.md](cassandra.md), [agent.md](agent.md), [java.md](java.md), [chrony.md](chrony.md), [preflight.md](preflight.md)

---

### Pattern 3: Self-Hosted AxonOps Server with OpenSearch (recommended)

Deploy a complete self-hosted AxonOps stack using OpenSearch as the search backend.
OpenSearch is preferred for new on-premises deployments:

```yaml
- hosts: axon-server
  vars:
    opensearch_cluster_name: axonops
    opensearch_cluster_type: single-node
    opensearch_admin_password: "{{ vault_opensearch_admin_password }}"
    opensearch_domain_name: example.com
    axon_server_org_name: example
    axon_server_searchdb_hosts:
      - "https://127.0.0.1:9200"
    axon_server_searchdb_username: admin
    axon_server_searchdb_password: "{{ vault_opensearch_admin_password }}"
    axon_server_searchdb_tls_skip_verify: true
  roles:
    - role: axonops.axonops.opensearch
    - role: axonops.axonops.cassandra  # Optional: for metrics storage
    - role: axonops.axonops.server
    - role: axonops.axonops.dash
```

**Roles needed**: `axonops.axonops.opensearch`, `axonops.axonops.server`, `axonops.axonops.dash`, optionally `axonops.axonops.cassandra`

**See**: [server.md](server.md), [opensearch.md](opensearch.md), [dash.md](dash.md)

---

### Pattern 3b: Self-Hosted AxonOps Server with Elasticsearch (legacy)

For existing deployments using Elasticsearch:

```yaml
- hosts: axon-server
  vars:
    axon_server_org_name: example
  roles:
    - role: axonops.axonops.java
    - role: axonops.axonops.elastic
    - role: axonops.axonops.cassandra  # Optional: for metrics storage
    - role: axonops.axonops.server
    - role: axonops.axonops.dash
```

**Roles needed**: `axonops.axonops.java`, `axonops.axonops.elastic`, `axonops.axonops.server`, `axonops.axonops.dash`, optionally `axonops.axonops.cassandra`

**See**: [server.md](server.md), [elastic.md](elastic.md), [dash.md](dash.md)

---

### Pattern 4: Complete Infrastructure

Deploy both AxonOps Server and a monitored Cassandra cluster. OpenSearch is the preferred search backend for on-premises deployments:

**Server host (with OpenSearch)**:
```yaml
- hosts: axon-server
  vars:
    opensearch_cluster_name: axonops
    opensearch_cluster_type: single-node
    opensearch_admin_password: "{{ vault_opensearch_admin_password }}"
    opensearch_domain_name: example.com
    axon_server_org_name: example
    axon_server_searchdb_hosts:
      - "https://127.0.0.1:9200"
    axon_server_searchdb_username: admin
    axon_server_searchdb_password: "{{ vault_opensearch_admin_password }}"
    axon_server_searchdb_tls_skip_verify: true
  roles:
    - role: axonops.axonops.opensearch
    - role: axonops.axonops.cassandra
    - role: axonops.axonops.agent
    - role: axonops.axonops.server
    - role: axonops.axonops.dash
```

**Cassandra hosts**:
```yaml
- hosts: cassandra
  roles:
    - role: axonops.axonops.preflight
    - role: axonops.axonops.java
    - role: axonops.axonops.agent
    - role: axonops.axonops.cassandra
```

**Roles needed**: `axonops.axonops.opensearch`, `axonops.axonops.cassandra`, `axonops.axonops.agent`, `axonops.axonops.server`, `axonops.axonops.dash` (server host); `axonops.axonops.preflight`, `axonops.axonops.java`, `axonops.axonops.agent`, `axonops.axonops.cassandra` (Cassandra hosts)

For existing Elasticsearch deployments, replace the `opensearch` role with `axonops.axonops.java` and `axonops.axonops.elastic`, and set `axon_server_searchdb_hosts` to `["http://127.0.0.1:9200"]`.

---

### Pattern 5: Cassandra on Kubernetes (K8ssandra)

Deploy Cassandra 5.x on Kubernetes with AxonOps monitoring:

```yaml
- hosts: localhost
  connection: local
  vars:
    k8ssandra_axon_agent_org: "my-org"
    k8ssandra_axon_agent_key: "MY-KEY"
    k8ssandra_clusters:
      - name: my-cluster
        dc_size: 3
        storage_size: 10Gi
  roles:
    - role: axonops.axonops.k8ssandra
```

**Roles needed**: `axonops.axonops.k8ssandra`

**See**: [k8ssandra.md](k8ssandra.md)

---

### Pattern 6: Kafka on Kubernetes (Strimzi)

Deploy Kafka on Kubernetes with AxonOps monitoring:

```yaml
- hosts: localhost
  connection: local
  vars:
    strimzi_axon_agent_org: "my-org"
    strimzi_axon_agent_key: "MY-KEY"
    strimzi_clusters:
      - name: my-kafka
        namespace: kafka
        broker_replicas: 3
        controller_replicas: 3
  roles:
    - role: axonops.axonops.strimzi
```

**Roles needed**: `axonops.axonops.strimzi`

**See**: [strimzi.md](strimzi.md)

---

### Pattern 7: Alert Configuration

Configure alerts and integrations for existing AxonOps deployment:

```yaml
- hosts: localhost
  roles:
    - role: axonops.axonops.configurations
```

**Roles needed**: `axonops.axonops.configurations`

**See**: [configurations.md](configurations.md)

---

### Pattern 8: AxonOps Operator on Kubernetes

Deploy the AxonOps operator and a full AxonOps platform stack on Kubernetes. The operator manages axon-server, dashboard, timeseries database, and search as a single `AxonOpsPlatform` custom resource.

```yaml
- hosts: localhost
  connection: local
  gather_facts: false
  vars:
    axonops_operator_install_cert_manager: true
    axonops_operator_install_operator: true
    axonops_operator_helm_values:
      certManager:
        enable: true
    axonops_operator_platforms:
      - name: axonops
        namespace: axonops
        spec:
          server:
            orgName: "MyOrganization"
          timeSeries: {}
          search: {}
          dashboard: {}
  roles:
    - role: axonops.axonops.operator
```

**Roles needed**: `axonops.axonops.operator`

**See**: [operator.md](operator.md)

---

### Pattern 9: Log In to Self-Hosted AxonOps with LDAP

Connect AxonOps Server to an existing LDAP server or Active Directory:

```yaml
- hosts: axon-server
  vars:
    axon_server_org_name: example
    axon_server_license_key: "{{ vault_axon_server_license_key }}"  # required for LDAP
    axon_server_ldap_enabled: true
    axon_server_ldap_setting:
      host: ldap.example.com
      port: 636
      useSSL: true
      startTLS: false
      insecureSkipVerify: false
      base: dc=example,dc=com
      bindDN: cn=axonops-bind,ou=Services,dc=example,dc=com
      bindPassword: "{{ vault_ldap_bind_password }}"
      userFilter: (uid=%s)
      rolesAttribute: memberOf
      callAttempts: 3
      rolesMapping:
        _global_:
          superUserRole: cn=axonops_super,ou=Groups,dc=example,dc=com
          adminRole: cn=axonops_admin,ou=Groups,dc=example,dc=com
          readOnlyRole: cn=axonops_readonly,ou=Groups,dc=example,dc=com
          backupAdminRole: cn=axonops_backup,ou=Groups,dc=example,dc=com
  roles:
    - role: axonops.axonops.server
```

The `server` role writes the whole `axon-server.yml`, so run it with all the values of the original installation. [axon-server-ldap.yml](../../examples/axon-server-ldap.yml) lists them.

**Roles needed**: `axonops.axonops.server`

**See**: [server.md](server.md#ldap-configuration), [axon-server-ldap.yml](../../examples/axon-server-ldap.yml)

---

### Pattern 10: Install an OpenLDAP Directory (Optional)

Only if there is no directory yet. Then make the axon-server host trust `tls/ca.crt` of the directory and connect AxonOps Server as in Pattern 9.

```yaml
- hosts: ldap
  vars:
    openldap_admin_password: "{{ vault_openldap_admin_password }}"
    openldap_tls_mode: generate
    openldap_listen_ldaps: true
    openldap_base_dn: dc=example,dc=com
    openldap_tls_common_name: ldap.example.com
    openldap_bind_user: axonops-bind    # used by AxonOps Server to look up people
    openldap_bind_password: "{{ vault_ldap_bind_password }}"
    openldap_users:
      - uid: alice
        password: "{{ vault_alice_password }}"
        groups: [axonops_admin]
  roles:
    - role: axonops.axonops.openldap
```

**Roles needed**: `axonops.axonops.openldap`

**See**: [openldap.md](openldap.md), [openldap.yml](../../examples/openldap.yml)

## Getting Started

1. **Choose your deployment pattern** from the list above
2. **Read the documentation** for each role you'll use
3. **Review the example playbooks** in each role's documentation
4. **Customize variables** to match your environment
5. **Run preflight checks** before deploying Cassandra
6. **Deploy in stages** (infrastructure first, then applications, then configuration)

## Additional Resources

- [Main README](../../README.md) - Collection overview and installation
- [Examples Directory](../../examples/) - Complete example playbooks
- [AxonOps Documentation](https://docs.axonops.com/) - Official AxonOps documentation
- [ALERTS.md](../../ALERTS.md) - Alert configuration guide

## Support

For issues, questions, or contributions:
- GitHub Issues: [axonops-ansible-collection](https://github.com/axonops/axonops-ansible-collection/issues)
- AxonOps Support: [support@axonops.com](mailto:support@axonops.com)
- Community Slack: [axonops.slack.com](https://axonops.slack.com)

## License

See the [LICENSE](../../LICENSE) file in the repository root.
