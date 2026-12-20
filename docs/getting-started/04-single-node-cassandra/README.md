[Back to the course](../README.md) | Previous: [3. Install the collection](../03-install-the-collection/) | Next: [5. Change settings](../05-change-settings/)

# 4. Single-node Cassandra

Install Apache Cassandra on one server, start it and run a query.

## What this lesson covers

- Controlling a role with variables
- Checking that a service really works after a playbook succeeds

## Files

| File | Purpose |
|---|---|
| [`playbooks/cassandra.yml`](playbooks/cassandra.yml) | Installs Java and Cassandra |

## Variables

Every role has settings, called **variables**, and a default value for each. The role documentation lists them: see [`cassandra`](../../roles/cassandra.md). A playbook sets only the ones that should differ from the default. They go under `vars`.

Create `playbooks/cassandra.yml`:

```yaml
---
- name: Install Cassandra
  hosts: cassandra
  become: true
  vars:
    cassandra_version: "5.0.9"
    cassandra_cluster_name: learning
    cassandra_dc: dc1
    cassandra_rack: rack1
    cassandra_listen_address: "{{ node_ip }}"
    cassandra_rpc_address: "{{ node_ip }}"
    cassandra_seeds: "{{ node_ip }}"
    cassandra_start_on_install: true
    cassandra_start_on_boot: true
  roles:
    - role: axonops.axonops.java
    - role: axonops.axonops.cassandra
```

| Variable | Meaning |
|---|---|
| `cassandra_version` | The version to install. The `java` role reads it too, and installs Java 17 for Cassandra 5.0 |
| `cassandra_cluster_name` | The cluster name. It is stored with the data and is hard to change later |
| `cassandra_dc`, `cassandra_rack` | Where the node is located: its datacenter and rack |
| `cassandra_listen_address` | The address for traffic between Cassandra nodes |
| `cassandra_rpc_address` | The address for applications and queries |
| `cassandra_seeds` | The node that others contact to join the cluster. With one node, it is the node itself |
| `cassandra_start_on_install` | Start Cassandra after installing it. The default is `false`, so without this line Cassandra is installed but not running |
| `cassandra_start_on_boot` | Start Cassandra when the server boots |

`{{ node_ip }}` is replaced with the value from the inventory, so the address is written in one place only.

## Run it

```bash
ansible-playbook playbooks/cassandra.yml
```

The first run takes several minutes, most of it downloading. The role also prepares the operating system for a database: it turns off swap, adjusts kernel settings and removes the `needrestart` package, which can restart services without warning.

## Check that it works

`failed=0` means that every task finished. It does not prove that Cassandra is healthy, so always check the service itself.

The first start takes a minute or two. Log in to the server and ask for its status with `nodetool`, Cassandra's administration command:

```bash
ssh ubuntu@192.0.2.21
nodetool status
```

```text
Datacenter: dc1
===============
Status=Up/Down
|/ State=Normal/Leaving/Joining/Moving
--  Address     Load        Tokens  Owns (effective)  Host ID                               Rack
UN  10.0.0.21   116.29 KiB  16      100.0%            e8265e30-567b-4234-ab23-0b6d28cbc701  rack1
```

`UN` stands for Up and Normal. If `nodetool` reports an error instead, wait a minute and try again.

Then run a query with `cqlsh`, the Cassandra query shell. Use the server's `node_ip`:

```bash
cqlsh 10.0.0.21 -u cassandra -p cassandra -e "SELECT cluster_name, release_version FROM system.local"
```

```text
 cluster_name | release_version
--------------+-----------------
     learning |           5.0.9
```

> [!WARNING]
> In Cassandra 5.0, `cassandra` with the password `cassandra` is the default administrator login. It must be replaced before a cluster holds real data or can be reached from an untrusted network.

## Run it again

Back on the control node:

```bash
ansible-playbook playbooks/cassandra.yml
```

The recap shows `changed=0`. Nothing was reinstalled and Cassandra was not restarted.

## If something goes wrong

| Symptom | What to do |
|---|---|
| `nodetool: command not found` | Log out and in again. The role adds Cassandra to the path at login |
| Cassandra does not start | Run `sudo journalctl -u cassandra` and read `/var/log/cassandra/system.log` |
| A download fails | Check that the server can reach `downloads.apache.org` and `archive.apache.org` |

## Next

[5. Change settings](../05-change-settings/) moves the settings to a better place and changes one.

Further reading: [`cassandra`](../../roles/cassandra.md), [`java`](../../roles/java.md)
