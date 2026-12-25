[Back to the course](../README.md) | Previous: [5. Change settings](../05-change-settings/) | Next: [7. Store secrets](../07-store-secrets/)

> [!NOTE]
> The course for a [new cluster on AxonOps Cloud](../new-cluster/cloud.md) does not use this lesson. It builds the three-node cluster with TLS in [Three-node cluster with TLS](../new-cluster/cluster-with-tls/).

# 6. Three-node cluster

Add two servers and grow the single node into a cluster, working on one server at a time.

## What this lesson covers

- Adding servers to a group
- `serial`: limiting how many servers change at once
- Waiting for a server to be healthy before moving on

## Before starting

Two more new servers are needed, the same size as the first. Connect to each one by hand once, as in [lesson 2](../02-connect-to-a-server/).

The three servers must be able to reach each other on TCP port 7000, which Cassandra nodes use to talk to each other. On a cloud platform this usually needs a firewall or security group rule. Applications connect on port 9042. Neither port is encrypted in this course, so allow 7000 only between the Cassandra servers, and 9042 only from the Cassandra servers and the applications that need it.

## Files

| File | Purpose |
|---|---|
| [`inventory/hosts.yml`](inventory/hosts.yml) | Adds `cass-02` and `cass-03` |
| [`inventory/group_vars/cassandra.yml`](inventory/group_vars/cassandra.yml) | Changes the seed node |
| [`playbooks/cassandra.yml`](playbooks/cassandra.yml) | Works on one server at a time |

## Add the servers

In `inventory/hosts.yml`, add the new servers:

```yaml
    cassandra:
      hosts:
        cass-01:
          ansible_host: 192.0.2.21
          node_ip: 10.0.0.21
        cass-02:
          ansible_host: 192.0.2.22
          node_ip: 10.0.0.22
        cass-03:
          ansible_host: 192.0.2.23
          node_ip: 10.0.0.23
```

Check the result. This command only reads the inventory:

```bash
ansible-inventory --graph
```

## Point every node at the same seed

A new node joins a cluster by contacting a **seed** node. Until now each server was its own seed, which would create three separate clusters. Change `cassandra_seeds` in `inventory/group_vars/cassandra.yml`:

```yaml
cassandra_seeds: "{{ hostvars[groups['cassandra'][0]].node_ip }}"
```

`groups['cassandra'][0]` is the first server in the group, and `hostvars` looks up its address. All three nodes now use `cass-01`. For a production cluster, the Apache Cassandra documentation recommends more than one seed per datacenter.

## Work on one server at a time

By default Ansible runs each task on every server at once. In Cassandra 5.0, new nodes should join one at a time, and a running cluster must never have all its nodes restarted together. Replace the contents of `playbooks/cassandra.yml` with:

```yaml
---
- name: Install Cassandra
  hosts: cassandra
  become: true
  serial: 1
  any_errors_fatal: true
  roles:
    - role: axonops.axonops.java
    - role: axonops.axonops.cassandra
  post_tasks:
    - name: Apply any pending restart now
      ansible.builtin.meta: flush_handlers

    - name: Wait until this node has joined the cluster
      when: not ansible_check_mode
      ansible.builtin.command: /opt/cassandra/bin/nodetool status
      register: ring
      changed_when: false
      until: ring.stdout is search('UN\s+' ~ (node_ip | regex_escape) ~ '\s')
      retries: 60
      delay: 10

    - name: Wait until this node accepts client connections
      when: not ansible_check_mode
      ansible.builtin.wait_for:
        host: "{{ node_ip }}"
        port: 9042
        timeout: 600
```

- `serial: 1` finishes the whole playbook on one server before starting the next.
- `any_errors_fatal: true` stops the run if a server fails, so a mistake affects one node and not three.
- `post_tasks` run after the roles. `flush_handlers` makes any restart happen now, so that the check that follows sees the restarted node.
- The last two tasks wait until the node is `UN` and then until it accepts connections. Each waits for up to 10 minutes. The `when` lines skip them during a `--check` preview.

> [!WARNING]
> This playbook does not check the other nodes. Before changing a running cluster, check that `nodetool status` shows `UN` for every node. Otherwise a restart can take down a second node.

## Run it

Prepare the new servers, then install Cassandra on them:

```bash
ansible-playbook playbooks/prepare.yml
ansible-playbook playbooks/cassandra.yml
```

`FAILED - RETRYING: [cass-02]: Wait until this node has joined the cluster` is normal. It means that the node is still starting and Ansible is waiting.

```text
PLAY RECAP *********************************************************************
cass-01                    : ok=47   changed=0    unreachable=0    failed=0    skipped=57   rescued=0    ignored=0
cass-02                    : ok=50   changed=27   unreachable=0    failed=0    skipped=56   rescued=0    ignored=0
cass-03                    : ok=50   changed=27   unreachable=0    failed=0    skipped=56   rescued=0    ignored=0
```

`cass-01` shows `changed=0`. It was already correct, so it kept running.

## Check that it works

On any of the three servers:

```bash
nodetool status
```

```text
--  Address     Load        Tokens  Owns (effective)  Host ID                               Rack
UN  10.0.0.21   127.13 KiB  16      64.7%             e8265e30-567b-4234-ab23-0b6d28cbc701  rack1
UN  10.0.0.22   80.94 KiB   16      59.3%             813367d5-3b64-4782-ab2a-d84351ed76b6  rack1
UN  10.0.0.23   85.97 KiB   16      76.0%             9cc47540-8f53-4805-9cba-a3d4c7bf94d5  rack1
```

## Copy the login data to every node

A keyspace is a group of tables that share one rule for how many copies are stored. Cassandra keeps users and passwords in a keyspace named `system_auth`, and Cassandra 5.0 stores a single copy of it by default. If the node holding that copy stops, nobody can log in. Store a copy on each node by running this once, on any server:

```bash
cqlsh 10.0.0.21 -u cassandra -p cassandra -e "ALTER KEYSPACE system_auth WITH replication = {'class': 'NetworkTopologyStrategy', 'dc1': 3}"
nodetool repair --full system_auth
```

`dc1` must match `cassandra_dc`. The repair copies the existing data to the other nodes. `nodetool status system_auth` then shows `100.0%` for every node.

When adding nodes to a cluster that already holds data, also run `nodetool cleanup` on the older nodes afterwards. It deletes the data that now belongs to the new nodes.

## If something goes wrong

| Symptom | Cause |
|---|---|
| A new node never becomes `UN` | Port 7000 is blocked between the servers |
| Each server shows only itself | `cassandra_seeds` still points at the server itself. Fix it, then rebuild the new servers, because separate Cassandra clusters cannot be merged |
| The run stopped on one node | Fix that node and run the playbook again. Finished nodes are left alone |

## Next

[7. Store secrets](../07-store-secrets/) prepares the passwords for the AxonOps server.

Further reading: [upgrading existing deployments](../../upgrading.md), [Ansible: `serial`](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_strategies.html)
