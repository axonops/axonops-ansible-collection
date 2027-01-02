# AxonOps Ansible Collection

<p align="center">
  <a href="https://axonops.com">
    <img src="https://digitalis-marketplace-assets.s3.us-east-1.amazonaws.com/AxonopsDigitalMaster_AxonopsFullLogoBlue.jpg" alt="AxonOps" width="300">
  </a>
</p>

<p align="center">
  <em>Built and maintained by <a href="https://axonops.com">AxonOps</a></em>
</p>

[AxonOps](https://axonops.com/) can be used either via our SaaS service or you can install it locally in your environment.

This collection provides Ansible roles and playbooks to deploy [AxonOps](https://axonops.com/) components. The examples below
show how you can install the AxonOps server with OpenSearch or Elasticsearch® and Cassandra® to store metrics and configurations,
and how you can install the AxonOps agent to connect to your Apache Cassandra cluster.

**For on-premises deployments, OpenSearch is the preferred search backend.** The `opensearch` role is included in this collection
and provides a complete, production-ready OpenSearch deployment with automatic TLS certificate generation, multi-node cluster
support, and Security plugin configuration. Elasticsearch remains supported for existing deployments.

Ansible is an open-source IT automation platform that enables organizations to automate various IT processes, including provisioning, configuration management,
application deployment, and orchestration. It operates as an agentless system, using remote connections via SSH or Windows Remote Management
to execute tasks. Ansible is widely used for its simplicity and flexibility, allowing users to define infrastructure as code.
For more information about Ansible, visit the [Ansible project documentation](https://docs.ansible.com/ansible/latest/index.html).

Although this example project has been implemented using Ansible, it is possible to achieve similar results using alternative tools like Chef or Puppet,
offering flexibility for those who prefer different automation solutions.

## New to Ansible?

The [getting started course](docs/getting-started/README.md) begins with installing Ansible and ends with a three-node Cassandra cluster monitored by a self-hosted AxonOps server. It assumes no knowledge of Ansible or Ansible Galaxy, and there is no need to clone this repository.

## Before you start

> ⚠️ **BREAKING CHANGE NOTICE**
> **IMPORTANT**: Between releases **v0.2.x** and **v0.3.x**, the default Apache Cassandra installation method has changed.
>
> - **Previous default**: `cassandra_install_format: pkg`
> - **New default**: `cassandra_install_format: tar`
>
> The `tar` method is **strongly recommended** as it simplifies **upgrades and downgrades** compared to package-based installations.
>
> 🔧 If you are **upgrading from a previous version** of this role, please **review your configuration** and explicitly set the `cassandra_install_format` to match your environment.



## Roles Documentation

This collection provides the following Ansible roles. Click on each role for detailed documentation, configuration options, and examples:

### AxonOps Alerts and configurations
- **[configurations](docs/roles/configurations.md)** - Configure alerts, integrations, and monitoring settings

### AxonOps Components
- **[agent](docs/roles/agent.md)** - Install and configure AxonOps Agent for Cassandra monitoring
- **[server](docs/roles/server.md)** - Install and configure AxonOps Server (self-hosted deployments)
- **[dash](docs/roles/dash.md)** - Install and configure AxonOps Dashboard web interface
- **[cqlai](docs/roles/cqlai.md)** - Install CQL AI, the AI-powered CQL shell for Apache Cassandra

### Kubernetes / Operator
- **[operator](docs/roles/operator.md)** - Install the AxonOps Kubernetes operator and deploy AxonOpsPlatform custom resources
- **[k8ssandra](docs/roles/k8ssandra.md)** - Deploy Cassandra 5.x on Kubernetes using the K8ssandra operator with AxonOps images
- **[strimzi](docs/roles/strimzi.md)** - Deploy Apache Kafka on Kubernetes using the Strimzi operator with AxonOps images

### Infrastructure Components
- **[chrony](docs/roles/chrony.md)** - Install and configure chrony (NTP) for time synchronization, critical for Cassandra, Kafka, and OpenSearch
- **[cassandra](docs/roles/cassandra.md)** - Install and configure Apache Cassandra (3.11, 4.x, 5.x)
- **[kafka](docs/roles/kafka.md)** - Install and configure Apache Kafka in KRaft mode (no ZooKeeper)
- **[opensearch](docs/roles/opensearch.md)** - Install and configure OpenSearch for AxonOps (preferred for on-premises)
- **[elastic](docs/roles/elastic.md)** - Install and configure Elasticsearch for AxonOps
- **[java](docs/roles/java.md)** - Install Java (OpenJDK or Azul Zulu)

### Security

- **[pki](docs/roles/pki.md)** - Private CA and Cassandra node certificates, created and renewed by Ansible
- **[pki_agent](docs/roles/pki_agent.md)** - Automated PKI certificate management using OpenBao Agent
- **[openldap](docs/roles/openldap.md)** - Optional OpenLDAP directory, for people who have no LDAP server or Active Directory to connect AxonOps Server to
- **[nodetool](docs/roles/nodetool.md)** - nodetool front door that runs nodetool as the cassandra user through sudo, with a command list for each tier and a log record for each call
- **[cassandra_access](docs/roles/cassandra_access.md)** - Replace the default Cassandra superuser, set system_auth replication, and manage database roles and users

### Utilities

- **[preflight](docs/roles/preflight.md)** - Run pre-installation system checks
- **[version_check](docs/roles/version_check.md)** - Check installed and pinned AxonOps versions against the latest releases (used by `agent`, `server` and `dash`)
- **[docker](roles/docker/README.md)** - Install Docker CE and the Compose plugin (used by `devcluster`)

### Development and demo

- **[devcluster](roles/devcluster/README.md)** - Docker Compose-based AxonOps dev/demo stack (OpenSearch, axon-server, axon-dash, Cassandra). Not for production

For a complete guide including deployment patterns and quick references, see the [Role Documentation Index](docs/roles/README.md).

To change the version of an existing Cassandra, OpenSearch or Kafka cluster without an outage, see [Upgrading Existing Deployments](docs/upgrading.md).

The `upgrade_dash` playbook upgrades the AxonOps dashboard (`axon-dash` and `axon-reporting`), as described in [Upgrading Existing Deployments](docs/upgrading.md#axonops-dashboard).

The `upgrade_server` playbook then upgrades the AxonOps server (`axon-server`), as described in [Upgrading Existing Deployments](docs/upgrading.md#axonops-server).

To connect a running Cassandra cluster that this collection did not install, see [Connecting an Existing Cassandra Cluster](docs/existing-clusters.md). The playbooks `inspect_cluster`, `connect_existing_cluster`, `rolling_restart` and `disconnect_existing_cluster` install the AxonOps agents and make only the changes that guide lists.

To upgrade the AxonOps agents on Cassandra nodes one node at a time, use the playbook `upgrade_agents`. See [AxonOps agents](docs/upgrading.md#axonops-agents).

## Playbooks

### Installing the collection

#### From Ansible Galaxy (recommended)

The collection is published on [Ansible Galaxy](https://galaxy.ansible.com/ui/repo/published/axonops/axonops/). Install it with:

```sh
ansible-galaxy collection install axonops.axonops
```

To install a specific version:

```sh
ansible-galaxy collection install axonops.axonops:==0.5.1
```

To declare it as a dependency, add it to your `requirements.yml`:

```yaml
collections:
  - name: axonops.axonops
```

Then install with:

```sh
ansible-galaxy collection install -r requirements.yml
```

#### From GitHub

Download the latest release from [GitHub](https://github.com/axonops/axonops-ansible-collection/releases/). Then use `ansible-galaxy`
to install the tarball into a directory configured in [COLLECTIONS_PATHS](https://docs.ansible.com/ansible/latest/reference_appendices/config.html#collections-paths).
Release notes for each version are on the [GitHub Releases](https://github.com/axonops/axonops-ansible-collection/releases) page.

```sh
ansible-galaxy collection install <downloaded_tar>
```

You may also use this short script to download and install the latest version:

```sh
LATEST=$(curl -s https://api.github.com/repos/axonops/axonops-ansible-collection/releases/latest | jq -r '.assets[0].browser_download_url')
ansible-galaxy collection install $LATEST
```

### Collection playbooks

Run a playbook of the collection by its full name, for example `ansible-playbook -i inventory axonops.axonops.issue_client_certificate -e pki_client_name=orders`. This playbook also needs `pki_dir` and `pki_client_truststore_password` in the inventory or with `-e`. Keep the password in Ansible Vault.

| Playbook | Purpose |
|----------|---------|
| axonops.axonops.issue_client_certificate | Create the CA files and truststores for one application. Changes no Cassandra node. See [pki](docs/roles/pki.md#files-for-an-application) |

### Inventory

Before you can start using these playbooks you'll need to add your nodes to the inventory. You can find an example
in the [./examples](./examples) directory. There are two sections:

- axon-server: list here the IP address or hostname of the server where you would like to install AxonOps
- cassandra: these are the Apache Cassandra nodes where the agent will be installed

### Collection playbooks

| Playbook | Purpose |
|----------|---------|
| `axonops.axonops.check_versions` | Report the AxonOps packages installed on each host against the latest releases. Changes nothing. See [version_check](docs/roles/version_check.md) |
| `axonops.axonops.check_apache_versions` | Report Apache Cassandra and Kafka on each host against the latest release of their line. Changes nothing. See [version_check](docs/roles/version_check.md#apache-cassandra-and-kafka) |

```bash
ansible-playbook -i inventory axonops.axonops.check_versions
ansible-playbook -i inventory axonops.axonops.check_apache_versions
```

Both reports run in one command, with one request for each source:

```bash
ansible-playbook -i inventory axonops.axonops.check_versions axonops.axonops.check_apache_versions
```

## Container image

An [Ansible Execution Environment](./ci/execution-environment/README.md) bundling this collection and its
dependencies is published to `ghcr.io/axonops/axonops-ansible-ee`. Use it to run collection playbooks
from a container without installing Ansible or fetching anything from Galaxy at start-up.

## Examples

### axon-agent.yml

This playbook deploys the AxonOps Agent to Cassandra nodes. If you do not need to install
Apache Cassandra, set the switch `install_cassandra` to false.

If you have a local mirror repositories of the AxonOps, Elastic and Cassandra packages adjust
the `*_redhat_repository` URLs.

```yaml
- name: Deploy AxonOps Agent
  hosts: cassandra
  become: true
  vars:
    axon_java_agent: "axon-cassandra4.1-agent"
    axon_agent_customer_name: example
    java_pkg: java-11-openjdk-headless
    # Set to false if you already have Apache Cassandra running
    install_cassandra: true

  roles:
    - role: axonops.axonops.cassandra
      tags: cassandra
      when: install_cassandra
      vars:
        cassandra_dc: "example"

    - role: axonops.axonops.agent
      tags: agent, axonops-agent
      vars:
        axon_agent_server_host: "{{ groups['axon-server'] | first }}"
        cassandra_dc: "DC1"
        cassandra_seeds: "{{ groups['cassandra'] | map('extract', hostvars, ['ansible_default_ipv4', 'address']) | list | first }}"
```

### axon-server.yml (note - you do not need to use this if connecting to the SaaS)

This playbook deploys the AxonOps Server. It installs a local Apache Cassandra server for metrics
storage and a search backend (OpenSearch or Elasticsearch) for the AxonOps configuration.

**OpenSearch is recommended for on-premises deployments.** For more information see
[roles/opensearch/README.md](./roles/opensearch/README.md). For Elasticsearch, see
[roles/elastic/README.md](./roles/elastic/README.md).

**Note:** For AxonOps server version >= 2.0.4, the search backend configuration uses a `search_db.hosts`
array format. The `axon_server_searchdb_hosts` variable accepts a list of URLs and works with both
OpenSearch and Elasticsearch endpoints.

#### With OpenSearch (recommended for on-premises)

```yaml
- name: Deploy AxonOps Server with OpenSearch
  hosts: axon-server
  become: true
  vars:
    # OpenSearch
    opensearch_cluster_name: axonops
    opensearch_cluster_type: single-node
    opensearch_admin_password: "{{ vault_opensearch_admin_password }}"
    opensearch_domain_name: example.com

    # AxonOps Server
    axon_server_org_name: example
    axon_server_license_key: "{{ vault_axonops_license_key }}"
    axon_server_cql_hosts:
      - localhost:9042
    axon_server_searchdb_hosts:
      - "https://127.0.0.1:9200"
    axon_server_searchdb_username: admin
    axon_server_searchdb_password: "{{ vault_opensearch_admin_password }}"
    axon_server_searchdb_tls_skip_verify: true
    axon_dash_listen_address: 0.0.0.0

  roles:
    - role: axonops.axonops.cassandra
      tags: cassandra
    - role: axonops.axonops.opensearch
      tags: opensearch
    - role: axonops.axonops.server
      tags: server, axonops-server
    - role: axonops.axonops.dash
      tags: dash, axonops-dashboard
```

#### With Elasticsearch (legacy / existing deployments)

```yaml
- name: Deploy AxonOps Server with Elasticsearch
  hosts: axon-server
  become: true
  vars:
    install_cassandra: true
    install_elastic: true
    java_pkg: java-17-openjdk-headless
    axon_server_org_name: example
    axon_server_cql_hosts:
      - localhost:9042
    axon_server_searchdb_hosts:
      - http://127.0.0.1:9200
    axon_dash_listen_address: 0.0.0.0
    axon_agent_redhat_repository: "https://packages.axonops.com/yum"
    es_redhat_repository_url: https://artifacts.elastic.co/packages/7.x/yum

  roles:
    - role: axonops.axonops.cassandra
      tags: cassandra
      when: install_cassandra is defined and install_cassandra
    - role: axonops.axonops.elastic
      tags: elastic
      when: install_elastic is defined and install_elastic
    - role: axonops.axonops.server
      tags: server, axonops-server
    - role: axonops.axonops.dash
      tags: dash, axonops-dashboard
```

***

*This project may contain trademarks or logos for projects, products, or services. Any use of third-party trademarks or logos are subject to those third-party's policies. AxonOps is a registered trademark of AxonOps Limited. Apache, Apache Cassandra, Cassandra, Apache Spark, Spark, Apache TinkerPop, TinkerPop, Apache Kafka and Kafka are either registered trademarks or trademarks of the Apache Software Foundation or its subsidiaries in Canada, the United States and/or other countries. Elasticsearch is a trademark of Elasticsearch B.V., registered in the U.S. and in other countries. Docker is a trademark or registered trademark of Docker, Inc. in the United States and/or other countries.*

***

Created for [AxonOps](https://axonops.com) by [Digitalis](https://digitalis.io)
