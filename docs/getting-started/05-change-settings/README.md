[Back to the course](../README.md) | Previous: [4. Single-node Cassandra](../04-single-node-cassandra/) | Next: [6. Three-node cluster](../06-three-node-cluster/)

> [!NOTE]
> On the course for a [new cluster on AxonOps Cloud](../new-cluster/cloud.md), go on with [Store secrets](../07-store-secrets/) at the end of this lesson. That course adds the other servers later, in [Three-node cluster with TLS](../new-cluster/cluster-with-tls/).

# 5. Change settings

Move the settings out of the playbook, preview a change, then apply it.

## What this lesson covers

- `group_vars`: one settings file per group of servers
- Previewing a run with `--check --diff`
- Handlers: why a changed setting restarts Cassandra

## Files

| File | Purpose |
|---|---|
| [`inventory/group_vars/cassandra.yml`](inventory/group_vars/cassandra.yml) | Settings for the `cassandra` group |
| [`playbooks/cassandra.yml`](playbooks/cassandra.yml) | The same playbook, without the settings |
| [`ansible.cfg`](ansible.cfg) | Adds `max_diff_size` |

## Separate settings from steps

Ansible looks for a file named after each group in `inventory/group_vars/`. The name must match the group exactly, so settings for the `cassandra` group go in `inventory/group_vars/cassandra.yml`:

```yaml
---
cassandra_version: "5.0.9"
cassandra_cluster_name: learning
cassandra_dc: dc1
cassandra_rack: rack1
cassandra_listen_address: "{{ node_ip }}"
cassandra_rpc_address: "{{ node_ip }}"
cassandra_seeds: "{{ node_ip }}"
cassandra_start_on_install: true
cassandra_start_on_boot: true

cassandra_compaction_throughput: 32MiB/s
```

The last line is new. Cassandra regularly merges its data files, which is called compaction, and this setting limits how much disk bandwidth it uses. The role default is `64MiB/s`.

Replace the contents of `playbooks/cassandra.yml` with this shorter version:

```yaml
---
- name: Install Cassandra
  hosts: cassandra
  become: true
  roles:
    - role: axonops.axonops.java
    - role: axonops.axonops.cassandra
```

A setting in the playbook's `vars` overrides the same setting in `group_vars`, so each setting should be kept in one place only.

## Preview the change

Add one line to the end of `ansible.cfg`. Ansible hides the changes in large files unless this limit is raised, and `cassandra.yaml` is a large file:

```ini
max_diff_size = 1048576
```

Then preview:

```bash
ansible-playbook playbooks/cassandra.yml --check --diff
```

`--check` reports what would change without changing it. `--diff` shows the lines that differ:

```diff
-compaction_throughput: 64MiB/s
+compaction_throughput: 32MiB/s
```

The preview also lists `RUNNING HANDLER ... Restart Cassandra`, which means that the real run will restart Cassandra.

Read this output before every change to a server that matters. If it shows lines that nobody meant to change, stop and find out why.

## Apply it

```bash
ansible-playbook playbooks/cassandra.yml --diff
```

```text
RUNNING HANDLER [axonops.axonops.cassandra : Restart Cassandra] ****************
changed: [cass-01]
```

Cassandra 5.0 reads most of its configuration only when it starts. The role therefore has a **handler**: a task that runs at the end, and only if something it depends on has changed.

On several servers, this playbook would restart all of them at the same time. Lesson 6 fixes that.

Wait a minute for the restart, then check the new value on the server:

```bash
nodetool getcompactionthroughput
```

```text
Current compaction throughput: 32 MB/s
```

To undo a change, set the old value and run the playbook again. Keeping the project in Git records the old values. The later lessons keep `32MiB/s`.

## If something goes wrong

| Symptom | Cause |
|---|---|
| The setting has no effect | The file name does not match the group name, or the setting is still in the playbook |
| Cassandra does not start after a change | Run `sudo journalctl -u cassandra`. The message usually names the wrong setting |

## Next

[6. Three-node cluster](../06-three-node-cluster/) adds two servers.

Further reading: [Ansible: using variables](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_variables.html), [`cassandra` role variables](../../roles/cassandra.md#role-variables)
