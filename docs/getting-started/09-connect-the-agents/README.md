[Back to the course](../README.md) | Previous: [8. AxonOps server](../08-axonops-server/)

# 9. Connect the agents

Install the AxonOps agent on the Cassandra servers and see the cluster in the dashboard.

## What this lesson covers

- Adding a role to an existing playbook
- Writing a playbook without a role
- Restarting a running cluster safely

## Files

| File | Purpose |
|---|---|
| [`inventory/group_vars/cassandra.yml`](inventory/group_vars/cassandra.yml) | Adds the agent settings |
| [`playbooks/cassandra.yml`](playbooks/cassandra.yml) | Adds the `agent` role |
| [`playbooks/restart-cassandra.yml`](playbooks/restart-cassandra.yml) | Restarts one node at a time |
| [`playbooks/existing-cluster-agent.yml`](playbooks/existing-cluster-agent.yml) | Only for clusters that were not built in this course |

## The two parts of the agent

- **axon-agent** is a service that runs beside Cassandra and sends data to the AxonOps server.
- The **Java agent** is loaded by Cassandra itself and collects its metrics. Cassandra loads it only when it starts.

## Add the agent settings

Add to the end of `inventory/group_vars/cassandra.yml`:

```yaml
# AxonOps agent
axon_agent_customer_name: mycompany   # must match axon_server_org_name in axonops_server.yml
axon_agent_server_host: "{{ hostvars['axonops-01'].node_ip }}"
axon_agent_tls_mode: disabled
axon_agent_version: "2.0.36"
axon_java_agent: axon-cassandra5.0-agent-jdk17
axon_java_agent_version: "1.1.2"
```

`axon_java_agent` must match both the Cassandra version and the Java version. The [`agent` documentation](../../roles/agent.md) lists the choices.

`axon_agent_tls_mode: disabled` sends the data unencrypted. Use TLS if the network between the servers is not trusted.

Add the role to `playbooks/cassandra.yml`, above `cassandra`:

```yaml
  roles:
    - role: axonops.axonops.java
    - role: axonops.axonops.agent
    - role: axonops.axonops.cassandra
```

## Run it

Check that `nodetool status` shows `UN` for every node, as in lesson 6. Then run:

```bash
ansible-playbook playbooks/cassandra.yml
```

This takes several minutes for each node. The roles add the Java agent to Cassandra's startup file and restart Cassandra to load it. Because of `serial: 1` and the wait from lesson 6, the nodes restart one after another and the cluster keeps running.

```text
PLAY RECAP *********************************************************************
cass-01                    : ok=69   changed=14   unreachable=0    failed=0    skipped=80   rescued=0    ignored=0
cass-02                    : ok=69   changed=14   unreachable=0    failed=0    skipped=80   rescued=0    ignored=0
cass-03                    : ok=69   changed=14   unreachable=0    failed=0    skipped=80   rescued=0    ignored=0
```

Running the playbook again shows `changed=2` for each node. In collection 0.8.0 the role stops and starts axon-agent on every run. Cassandra is not restarted.

## Check that it works

Open the dashboard at `http://192.0.2.10:3000`. The cluster `learning` is listed, with three nodes. New metrics take a minute or two to appear.

On a Cassandra server, the agent log should contain `agent bootstrapped successfully`:

```bash
sudo grep bootstrapped /var/log/axonops/axon-agent.log
```

## Write a playbook without a role

Sometimes a cluster needs a restart although no setting has changed. One example is a new `axon_java_agent_version`: the package is upgraded, but Cassandra keeps the old version loaded until it restarts.

The collection has no role for this, and none is needed. A playbook can hold tasks of its own, as in lesson 1.

Create [`playbooks/restart-cassandra.yml`](playbooks/restart-cassandra.yml):

```yaml
---
- name: Restart Cassandra one node at a time
  hosts: cassandra
  become: true
  serial: 1
  any_errors_fatal: true
  vars:
    nodetool: /opt/cassandra/bin/nodetool
  tasks:
    - name: Stop here if any node is already down
      ansible.builtin.command: "{{ nodetool }} status"
      register: before
      check_mode: false
      changed_when: false
      failed_when: before.rc != 0 or before.stdout_lines | select('match', 'UN ') | length != groups['cassandra'] | length

    - name: Stop here if node_ip does not accept client connections
      ansible.builtin.wait_for:
        host: "{{ node_ip }}"
        port: 9042
        timeout: 10

    - name: Flush writes to disk and stop accepting requests
      ansible.builtin.command: "{{ nodetool }} drain"
      changed_when: true

    - name: Restart Cassandra
      ansible.builtin.service:
        name: cassandra
        state: restarted

    - name: Wait until Cassandra accepts client connections
      ansible.builtin.wait_for:
        host: "{{ node_ip }}"
        port: 9042
        timeout: 600

    - name: Wait until every node is up
      ansible.builtin.command: "{{ nodetool }} status"
      register: ring
      check_mode: false
      changed_when: false
      until: ring.rc == 0 and ring.stdout_lines | select('match', 'UN ') | length == groups['cassandra'] | length
      retries: 60
      delay: 10
```

The first two tasks stop the run before anything is restarted: one if a node is already down, the other if `node_ip` is wrong. The last task makes Ansible wait until all nodes are `UN` before it restarts the next. `check_mode: false` runs the two `nodetool status` tasks during a `--check` preview as well, which is safe because they only read.

```bash
ansible-playbook playbooks/restart-cassandra.yml
```

## If something goes wrong

| Symptom | Cause |
|---|---|
| The cluster is not listed | Port 1888 is blocked. Check with `nc -vz 10.0.0.10 1888` from a Cassandra server |
| The agent runs but there are no metrics | Cassandra has not loaded the Java agent. `ps -ef \| grep javaagent` on the server should show `axonops` |
| `nodes limit reached` in the agent log | More than three nodes are connected without a license key |
| The cluster appears under another organization | `axon_agent_customer_name` differs from `axon_server_org_name` |

## Using an existing Cassandra cluster instead

This section replaces the rest of the lesson for servers that already run Cassandra.

> [!WARNING]
> Do not run `playbooks/cassandra.yml` from this course against an existing cluster. It would install and configure Cassandra again.

1. List the existing servers in the `cassandra` group of the inventory. Set `node_ip` to the address on which each server accepts client connections, which is `rpc_address` in `cassandra.yaml`. If that is `0.0.0.0`, use any address of the server.
2. Create `inventory/group_vars/cassandra.yml` with only the agent settings from the start of this lesson. Set `axon_java_agent` to match the running Cassandra and Java versions.
3. Add two more settings. They name the folder that holds `cassandra-env.sh`, and the line that the role adds to that file to load the Java agent:

   ```yaml
   axon_agent_cassandra_config_directory: /etc/cassandra
   axon_agent_cassandra_config: ". /usr/share/axonops/axonops-jvm.options"
   ```

   The folder is usually `/etc/cassandra` for Debian packages, `/etc/cassandra/conf` for Red Hat packages and `/opt/cassandra/conf` for installations by this collection.
4. Copy [`playbooks/existing-cluster-agent.yml`](playbooks/existing-cluster-agent.yml) into the project. It expects Cassandra to run as the user `cassandra`.
5. Run it on one server first, then on all of them:

   ```bash
   ansible-playbook playbooks/existing-cluster-agent.yml --limit cass-01
   ansible-playbook playbooks/existing-cluster-agent.yml
   ```

6. Set `nodetool` in `playbooks/restart-cassandra.yml` to the path that `which nodetool` prints on a server, then run that playbook. The playbook from step 4 does not restart Cassandra, and Cassandra loads the Java agent only at a restart.

## Where to go next

The project now builds a monitored cluster from empty servers. Next steps:

| Goal | Where to look |
|---|---|
| Manage alerts and notifications as code | [`configurations`](../../roles/configurations.md) |
| Change the version of a running cluster | [Upgrading existing deployments](../../upgrading.md) |
| Deploy Apache Kafka | [`kafka`](../../roles/kafka.md). Read [issue 202](https://github.com/axonops/axonops-ansible-collection/issues/202) first: the AxonOps agent has known problems with Kafka in collection 0.8.0 |
| Separate servers for the AxonOps databases | [`examples/self-hosted-example`](../../../examples/self-hosted-example/). Set `cassandra_start_on_install: true`, as in this course |
| Servers without internet access | [`examples/air-gapped`](../../../examples/air-gapped/) |

Before real use, replace the default `cassandra` login, configure the dashboard login, turn on TLS and plan backups. To use the air-gapped example with Debian or Ubuntu servers, wait for a release after 0.8.0.

## Clean up

Delete the practice servers. To repeat the course, create new ones, change the addresses in the inventory and run the playbooks again: `prepare`, `cassandra`, `axonops-server`.
