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
axon_java_agent_version: "1.1.3"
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

This playbook fits the cluster from this course: the `nodetool` path, the service name and the `node_ip` setting are the ones used here. The collection also has a ready-made playbook for any cluster, `axonops.axonops.rolling_restart`, which takes the `nodetool` path and the service name as settings, does not need `node_ip`, and also works when JMX needs a login. The [courses for an existing cluster](../README.md#choose-a-course) use it.

## If something goes wrong

| Symptom | Cause |
|---|---|
| The cluster is not listed | Port 1888 is blocked. Check with `nc -vz 10.0.0.10 1888` from a Cassandra server |
| The agent runs but there are no metrics | Cassandra has not loaded the Java agent. `ps -ef \| grep javaagent` on the server should show `axonops` |
| `nodes limit reached` in the agent log | More than three nodes are connected without a license key |
| The cluster appears under another organization | `axon_agent_customer_name` differs from `axon_server_org_name` |

## Using an existing Cassandra cluster instead

Clusters that were not built in this course have their own courses, which add the agents and change nothing else: [AxonOps Cloud](../existing-cluster/cloud.md) or [self-hosted AxonOps](../existing-cluster/self-hosted.md).

## Where to go next

The project now builds a monitored cluster from empty servers. Next steps:

| Goal | Where to look |
|---|---|
| Manage alerts and notifications as code | [`configurations`](../../roles/configurations.md) |
| Change the version of a running cluster | [Upgrading existing deployments](../../upgrading.md) |
| Upgrade the AxonOps dashboard, server and agents | The `upgrade_dash`, `upgrade_server` and `upgrade_agents` playbooks, in that order. See [Upgrading existing deployments](../../upgrading.md#axonops-dashboard) |
| Deploy Apache Kafka | [`kafka`](../../roles/kafka.md). Read [issue 210](https://github.com/axonops/axonops-ansible-collection/issues/210) first: the collection does not yet set up Kafka monitoring completely |
| Separate servers for the AxonOps databases | [`examples/self-hosted-example`](../../../examples/self-hosted-example/). Set `cassandra_start_on_install: true`, as in this course |
| Servers without internet access | [`examples/air-gapped`](../../../examples/air-gapped/) |

Before real use, replace the default `cassandra` login, configure the dashboard login, turn on TLS and plan backups.

## Clean up

Delete the practice servers. To repeat the course, create new ones, change the addresses in the inventory and run the playbooks again: `prepare`, `cassandra`, `axonops-server`.
