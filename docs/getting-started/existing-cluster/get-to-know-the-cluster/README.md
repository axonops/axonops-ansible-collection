Course: [existing cluster on AxonOps Cloud](../cloud.md) | [existing cluster on a self-hosted AxonOps server](../self-hosted.md)

# Get to know the cluster

Read from the running cluster what the agents need. Nothing is changed.

## What this lesson covers

- Listing existing servers in the inventory
- Running a playbook that comes with the collection
- Why the agent must match the Cassandra and Java versions

## Before starting

The project from the earlier lessons, with the collection installed. The inventory from lesson 2 lists one server; this lesson lists all of them.

## Files

| File | Purpose |
|---|---|
| [`inventory/hosts.yml`](inventory/hosts.yml) | The Cassandra servers. Change the existing file instead of replacing it |

## List the servers

Put every server of the cluster in the `cassandra` group of `inventory/hosts.yml`, as in lesson 2. The group name matters: the playbooks of the following lessons work on the group `cassandra`, and the restart in the last lesson restarts every server in it.

```yaml
---
all:
  vars:
    ansible_user: ubuntu
  children:
    cassandra:
      hosts:
        cass-01:
          ansible_host: 192.0.2.21
        cass-02:
          ansible_host: 192.0.2.22
        cass-03:
          ansible_host: 192.0.2.23
```

Connect to each new server by hand once, as in lesson 2, so that SSH trusts it.

On the self-hosted course, the inventory also has the `axonops_server` group from the AxonOps server lesson. Keep it, with its `node_ip`, and replace only the example Cassandra servers that lesson showed. The playbooks of this course do not use `node_ip` for the Cassandra servers.

## Run it

The collection has a playbook for this. It is run by its full name, like a role:

```bash
ansible-playbook axonops.axonops.inspect_cluster
```

On the self-hosted course, add the `node_ip` of `axonops-01`, so that the playbook checks the connection to the AxonOps server:

```bash
ansible-playbook axonops.axonops.inspect_cluster -e axon_agent_server_host=10.0.0.10
```

For each server, the playbook finds the running Cassandra process and reads its version, the Java version, the user and group it runs as, its systemd service and the folder of its `cassandra-env.sh`. It also checks that the server can reach AxonOps, and asks `nodetool status` whether every node is up and normal:

```text
ok: [cass-01] =>
    msg:
    - Cassandra 5.0.9 on Java 17
    - 'Settings for the inventory:'
    - 'axon_java_agent: axon-cassandra5.0-agent-jdk17'
    - 'axon_agent_cassandra_config_directory: /etc/cassandra'
    - 'cassandra_user: cassandra'
    - 'cassandra_group: cassandra'
    - 'cassandra_service: cassandra'
    - 'cassandra_nodetool: /usr/bin/nodetool'
```

Ansible asks for the vault password, as with every playbook since the Store secrets lesson. The playbook changes nothing on the servers.

## Why the versions matter

The Java agent runs inside Cassandra, so there is one agent package for each Cassandra version and Java version. `axon_java_agent` names that package. The playbook picks it from the versions that really run, not from what is installed on disk, because a server can have several versions of Java.

## Read the problems

Lines that start with `PROBLEM` must be fixed before going on:

| Line | What to do |
|---|---|
| `there is no AxonOps agent for this combination of Cassandra and Java` | Contact AxonOps support |
| `cannot connect to ... Check the firewall.` | Open the firewall from the server to that address and port. On the Cloud course, the next lesson shows how to test the connection, so this line can wait until then. On the self-hosted course, port 1888 of the AxonOps server must be open to every Cassandra server |
| `the folder with cassandra-env.sh was not found` | Find the folder by hand and use it as `axon_agent_cassandra_config_directory` |
| `Cassandra does not run as a systemd service` | The playbooks cannot connect this cluster. Contact AxonOps support |
| `node(s) are not up and normal` | Repair the cluster first |

Lines that start with `NOTE` are for information:

| Line | Meaning |
|---|---|
| `nodetool status failed` | Usually, JMX needs a login. The playbook does not use one. The last lesson shows how to give it to the restart |
| `an AxonOps Java agent is already loaded` | The cluster is already connected. Contact AxonOps support before going on |

## Keep the settings

Copy the lines below `Settings for the inventory` into a new file, `inventory/group_vars/cassandra.yml`, without the dash and the quotes, for example `axon_java_agent: axon-cassandra5.0-agent-jdk17`. The next lesson adds to it.

If the servers print different values, put the ones that differ in a file for each server instead, for example `inventory/host_vars/cass-02.yml`.

## If something goes wrong

| Message | Cause |
|---|---|
| `the playbook: axonops.axonops.inspect_cluster could not be found` | The installed collection is too old. Run `ansible-galaxy collection install --upgrade axonops.axonops` |
| `No running Cassandra was found` | Cassandra is stopped on that server, or runs in a container |
| `This server runs DataStax Enterprise` | The playbooks cover Apache Cassandra only. Contact AxonOps support |
| `Permission denied` or `Missing sudo password` | As in lesson 2 |

## Next

Go back to the course page: [AxonOps Cloud](../cloud.md) or [self-hosted](../self-hosted.md).

Further reading: [Existing Cassandra clusters](../../../existing-clusters.md)
