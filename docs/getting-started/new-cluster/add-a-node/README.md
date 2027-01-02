Course: [new cluster on AxonOps Cloud](../cloud.md)

# Add a node

Add a fourth server to the cluster. It gets its certificates first and then joins, with TLS, the JMX password and the agents from its first start. The three nodes that run already are not restarted, and their trust files do not change.

> [!NOTE]
> This lesson has not been run. The output in this lesson is an example and does not come from a run of this course.

## What this lesson covers

- Why a new node needs no change on the other nodes
- Running the playbooks on one server with `--limit`
- What a node does when it joins
- `nodetool cleanup` on the old nodes
- Checking that nothing else changed

## Before starting

The project from [Add an application](../add-an-application/), with three nodes that show `UN` in `nodetool status`.

One more new server is needed, the same size as the others. Connect to it by hand once, as in [lesson 2](../../02-connect-to-a-server/). It must reach the other Cassandra servers on TCP port 7000, and they must reach it. All the connections are in [Firewall rules](../cloud.md#firewall-rules). Add the new server to the rules for ports 7000 and 9042.

The checks in this lesson run on `cass-02`, as `ubuntu`, like those of the lessons before, and on the control node.

## Files

| File | Purpose |
|---|---|
| [`inventory/hosts.yml`](inventory/hosts.yml) | Adds `cass-04` |
| [`playbooks/cleanup.yml`](playbooks/cleanup.yml) | Runs `nodetool cleanup` on one node at a time |

## Why the other nodes do not change

From lesson 9 on, a node trusts the internode CA for other nodes, not each node certificate. The new node gets a certificate from the same CA, so the other nodes trust it with the files they already have. No trust file changes, and no node restarts.

The settings of the new node come from `inventory/group_vars/cassandra.yml`, like those of the other nodes. Only its address differs. Its seed is `cass-01`, the first server of the group, like for the others.

## Write down the state of the old nodes

On the control node, before anything changes, write down when Cassandra last started on each node, and the checksums of its TLS files:

```bash
ansible cassandra -f 1 -a "systemctl show cassandra -p ActiveEnterTimestamp" > /tmp/started-before.txt
ansible cassandra --become -f 1 -m ansible.builtin.shell -a "find /etc/cassandra/tls -type f -exec sha256sum {} + | sort" > /tmp/tls-before.txt
```

`-f 1` works on one node at a time, so the output comes in the same order each time. Ansible asks for the vault password at each command.

## Add the server

In `inventory/hosts.yml`, add the new server below `cass-03`:

```yaml
        cass-04:
          ansible_host: 192.0.2.24
          node_ip: 10.0.0.24
```

The whole file is in [`inventory/hosts.yml`](inventory/hosts.yml). Check the result. This command only reads the inventory:

```bash
ansible-inventory --graph
```

## Prepare the new server

```bash
ansible-playbook playbooks/prepare.yml --limit cass-04
```

`--limit cass-04` runs the playbook on the new server only. It sets up the time service of lesson 4 and runs the checks of lesson 3. The settings in `group_vars/all/time.yml` apply to the new server too. The clock must be right before the new server gets its certificates, and before Cassandra starts: see [Why the clocks matter](../time/#why-the-clocks-matter).

## Add the node to the cluster

```bash
ansible-playbook playbooks/cassandra.yml --limit cass-04
```

The playbook of lesson 13 runs on `cass-04` only:

1. The `pre_tasks` create the `cassandra` user and the certificates of `cass-04`. The node makes its keys, and the CA on the control node signs them. The output shows these tasks as `cass-04 -> localhost`.
2. The roles install Java, the agents, Cassandra and the `nodetool` front door, in the order that [lesson 13](../connect-to-cloud/#the-playbook) explains.
3. The `cassandra` role starts Cassandra with TLS, the JMX password and the Java agent. The node contacts `cass-01`, its seed, and joins the cluster.
4. The handlers run after the roles. On a new server they restart Cassandra once more, as for the new nodes of lesson 9. The node can still be joining at that point. The playbook then waits, as below, for up to 10 minutes.
5. The playbook waits until `cass-04` is `UN` and accepts client connections.

`FAILED - RETRYING: [cass-04]: Wait until this node has joined the cluster` is normal. The recap shows `failed=0`, for `cass-04` only. When the wait ends with a failure, read `/var/log/cassandra/system.log` on `cass-04` before running the playbook again.

### Why --limit works here

`--limit` keeps the other nodes out of the play. The playbook still works, because nothing in it needs facts or results from them:

- `cassandra_seeds` reads `node_ip` of the first server of the group from the inventory. `groups['cassandra']` lists every server of the inventory, also with `--limit`, and `node_ip` is set in `inventory/hosts.yml`, not gathered from the server.
- The certificates of `cass-04` hold its own names and addresses.
- The `pki` tasks that work on the CA run on the control node, once for each run of the play on a node (`run_once`, with `serial: 1`). `--limit cass-04` does not stop them. These tasks never create a CA, and they stop when one is missing.

So no `prepare.yml` run on the other nodes and no fact gathering is needed for this run.

### What the node does when it joins

A new node that is not a seed joins in a process that Cassandra calls bootstrapping. It takes its share of the token ranges, and the nodes that held those ranges stream the data of the ranges to it. Only then does it show `UN`. In this course there is little data, so it takes a short time. Add one node at a time: the next node must wait until this one is `UN`.

The old nodes keep the copies of the ranges that moved. They no longer serve reads for them, but the data stays on their disks until a cleanup.

## Check the cluster

On `cass-02`:

```bash
nodetool status
```

All four lines start with `UN`. An example of the output, not from a run of this course:

```text
--  Address     Load        Tokens  Owns (effective)  Host ID                               Rack
UN  10.0.0.21   312.41 KiB  16      ...               e8265e30-567b-4234-ab23-0b6d28cbc701  rack1
UN  10.0.0.22   290.07 KiB  16      ...               813367d5-3b64-4782-ab2a-d84351ed76b6  rack1
UN  10.0.0.23   287.55 KiB  16      ...               9cc47540-8f53-4805-9cba-a3d4c7bf94d5  rack1
UN  10.0.0.24   201.12 KiB  16      ...               3b0d2f6e-1c5a-4f8e-9d2b-7a4e5c6d8f10  rack1
```

```bash
nodetool status shop
```

The keyspace `shop` keeps three copies in `dc1`, so the `Owns (effective)` column adds up to 300%, spread over four nodes.

The new node uses the JMX password and the `nodetool` front door like the others. On `cass-04`, `nodetool status` works for `ubuntu`, after a new login. The AxonOps Cloud console is expected to list four nodes for the cluster `learning`. On `cass-04`, `sudo grep bootstrapped /var/log/axonops/axon-agent.log` shows `agent bootstrapped successfully`, as in [lesson 13](../connect-to-cloud/#the-agent-log).

<!-- TODO(owner): say whether an AxonOps Cloud plan limits the number of nodes, and what the console or the agent log shows when the limit is reached. -->

## Check that the old nodes did not change

Back on the control node:

```bash
ansible 'cassandra:!cass-04' -f 1 -a "systemctl show cassandra -p ActiveEnterTimestamp" > /tmp/started-after.txt
ansible 'cassandra:!cass-04' --become -f 1 -m ansible.builtin.shell -a "find /etc/cassandra/tls -type f -exec sha256sum {} + | sort" > /tmp/tls-after.txt
diff /tmp/started-before.txt /tmp/started-after.txt
diff /tmp/tls-before.txt /tmp/tls-after.txt
```

`'cassandra:!cass-04'` means every server of the group except `cass-04`. Both `diff` commands print nothing: Cassandra on the old nodes still runs since the same time, and their TLS files are the same.

## Clean up the old nodes

The Apache Cassandra documentation says: "Run `nodetool cleanup` on the nodes that lost ranges to the joining node", and "If you do not do this the old data will still be counted against the load on that node."

`nodetool cleanup` removes the data that a node no longer owns. It reads and writes the data files, so it uses disk and CPU while it runs. Create `playbooks/cleanup.yml`:

```yaml
---
- name: Remove the data that each node no longer owns
  hosts: cassandra
  become: true
  serial: 1
  any_errors_fatal: true
  tasks:
    # The front door of the nodetool role adds the JMX login.
    - name: Stop here if any node is not up and normal
      ansible.builtin.command: /usr/local/bin/nodetool status
      register: ring
      check_mode: false
      changed_when: false
      failed_when: ring.rc != 0 or ring.stdout_lines | select('match', 'UN ') | length != groups['cassandra'] | length

    - name: Run nodetool cleanup on this node
      ansible.builtin.command: /usr/local/bin/nodetool cleanup
      changed_when: true
```

- `serial: 1` runs the cleanup on one node at a time, so only one node does the extra work at once.
- The first task stops the run when a node is not `UN`. `groups['cassandra']` counts every server of the inventory, also with `--limit`, so all four nodes must be `UN`.
- Both tasks use the front door of lesson 11, which adds the JMX login. They run as `root`, so they use the direct tier. Each call writes a record to the system log of the node.
- `changed_when: true` reports the cleanup as a change, because Ansible cannot tell whether it removed anything.

Run it on the old nodes:

```bash
ansible-playbook playbooks/cleanup.yml --limit 'cassandra:!cass-04'
```

The new node holds only the ranges it owns, so it needs no cleanup. The recap shows `failed=0` for `cass-01`, `cass-02` and `cass-03`.

On `cass-02`, the record of the call:

```bash
sudo journalctl -t nodetool _UID=0 -o cat | grep cleanup
```

An example of a record, not from a run of this course:

```text
caller=root login=ubuntu tier=direct result=allowed reason=cleanup argc=1 args="cleanup"
```

The cleanup does not restart Cassandra. Run the first `diff` of the last section again to see that.

## Check the database logins

Back on the control node:

```bash
ansible-playbook playbooks/database-logins.yml
```

The recap should show `changed=0` for each node, also for `cass-04`. The role counts the nodes of `dc1` in the inventory, now four. It keeps three copies of `system_auth`, its maximum, so the replication stays as it is. The new node already has the logins: it received its share of `system_auth` when it joined, like the data of `shop`. The run also checks again that the login as `cassandra` is refused.

## If something goes wrong

| Symptom | Cause |
|---|---|
| `cass-04` never becomes `UN` | Port 7000 is blocked between `cass-04` and the other servers. Read `/var/log/cassandra/system.log` on `cass-04` |
| `cass-04` shows up as a cluster of its own | `cassandra_seeds` points at `cass-04` itself. Fix it in `group_vars`, then rebuild the new server, because separate Cassandra clusters are not merged afterwards |
| `These CA certificates do not exist: ...` | `pki_dir` does not point to the CA of lesson 8, or `pki/` is missing on this control node |
| `Stop here if any node is not up and normal` fails | A node is down or still joining. Wait until `nodetool status` shows `UN` for every node, then run the playbook again |
| One of the `diff` commands prints lines | A run without `--limit cass-04` changed the old nodes, or something else did. Read the lines: they name the node and the file |
| `database-logins.yml` shows `changed` | The inventory and the cluster differ: check that `cass-04` is `UN` and in the group `cassandra` |

## Next

This is the last lesson of the course that is written. Later lessons are meant to cover client certificates (mutual TLS), alerts with an API token, and upgrading AxonOps. Lesson 14, Rotate certificates, is not written yet.

Turning on TLS or database logins on a cluster that is in use needs a conversation with AxonOps support first. This course turned them on before the cluster held any data.

Go back to the [course page](../cloud.md).

Further reading: [Apache Cassandra: Adding, replacing, moving and removing nodes](https://cassandra.apache.org/doc/latest/cassandra/managing/operating/topo_changes.html), [`pki` role](../../../roles/pki.md)
