Course: [new cluster on AxonOps Cloud](../cloud.md)

# Connect to AxonOps Cloud

Add the `agent` role to the Cassandra playbook, with the AxonOps Cloud settings, and run it. Each node gets the agents and restarts once, one node at a time, to load the Java agent.

> [!NOTE]
> This lesson has not been run. Nothing in the collection tests the AxonOps agents against a cluster with a client port that accepts TLS only, the default login `cassandra` disabled and a JMX password. This lesson is the first place where the agents meet all three. The output in this lesson is an example and does not come from a run of this course. See [If the agent cannot connect](#if-the-agent-cannot-connect).

## What this lesson covers

- The two parts of the agent, and the settings for AxonOps Cloud
- Why the `agent` role runs before the `cassandra` role
- A rolling restart through the playbook of lesson 9
- The `axonops` user and the `nodetool` group
- What to check when the agent cannot connect

## Before starting

The project from [JMX and nodetool](../jmx-and-nodetool/), with three nodes that show `UN` in `nodetool status`, and the two values of [AxonOps Cloud account](../../existing-cluster/cloud-account/), lesson 12, in the encrypted file.

The servers must reach `packages.axonops.com` and `agents.axonops.cloud` on TCP port 443. Lesson 12 shows how to check the second. All the connections are in [Firewall rules](../cloud.md#firewall-rules).

The checks in this lesson run on `cass-02`, as `ubuntu`, like those of lessons 9 to 11.

## Files

| File | Purpose |
|---|---|
| [`inventory/group_vars/cassandra.yml`](inventory/group_vars/cassandra.yml) | Adds the AxonOps Cloud settings and the Java agent |
| [`inventory/group_vars/all/vault.yml.example`](inventory/group_vars/all/vault.yml.example) | The whole encrypted file after lesson 12 |
| [`playbooks/cassandra.yml`](playbooks/cassandra.yml) | Adds the `agent` role |

## The two parts of the agent

- **axon-agent** is a service that runs beside Cassandra and sends data to AxonOps Cloud. It connects to `agents.axonops.cloud` on port 443, with TLS.
- The **Java agent** is loaded by Cassandra itself and collects its metrics. Cassandra loads it only when it starts, so each node needs one restart.

## The settings

Add these lines to the end of `inventory/group_vars/cassandra.yml`:

```yaml
# AxonOps Cloud. The agent connects to AxonOps Cloud unless another server is set.
axon_agent_customer_name: "{{ vault_axonops_org_name }}"
axon_agent_key: "{{ vault_axonops_agent_key }}"
axon_agent_tls_mode: TLS
# The Java agent for Cassandra 5.0 on Java 17. The cassandra role reads it too, and
# adds the lines that load it to cassandra-env.sh.
axon_java_agent: axon-cassandra5.0-agent-jdk17
```

| Variable | Meaning |
|---|---|
| `axon_agent_customer_name` | The organization name, from lesson 12. The `agent` role accepts lowercase letters, digits and dashes only, starting with a letter and not ending with a dash |
| `axon_agent_key` | The agent key, from lesson 12 |
| `axon_agent_tls_mode` | AxonOps Cloud accepts TLS connections only, hence `TLS` |
| `axon_java_agent` | The Java agent package. It must match the Cassandra version and the Java version: here Cassandra 5.0 on Java 17 |

No server address is needed: `axon_agent_server_host` is `agents.axonops.cloud` by default, on port 443. The [`agent` role documentation](../../../roles/agent.md) lists every variable.

The settings go in `group_vars` and not in the playbook, because two roles read `axon_java_agent`. The `agent` role installs that package. The `cassandra` role adds the lines that load it to `cassandra-env.sh`: when `/usr/share/axonops/axonops-jvm.options` exists, `cassandra-env.sh` reads it, and otherwise it names the `.jar` of the Java agent. So `axon_agent_cassandra_config_directory` of the `agent` role stays unset. With it, the two roles would both write to `cassandra-env.sh`.

`axon_agent_version` and `axon_java_agent_version` are not set, so the role installs the latest release of each package. Lesson 9 of the course with a self-hosted AxonOps server sets them to fixed versions. A fixed version makes later runs repeatable. When a newer release exists, the role then prints a `WARNING:` line.

> [!WARNING]
> `/etc/axonops/axon-agent.yml` on each server holds the agent key. The `agent` role writes it with mode `0644`, so every user on the server can read it. Do not run the playbook with `--diff`, which prints the changes to that file, key included. Avoid `-vvv` as well. Pull request [#194](https://github.com/axonops/axonops-ansible-collection/pull/194) changes the mode to `0640`, and issue [#316](https://github.com/axonops/axonops-ansible-collection/issues/316) keeps the key out of `--diff` output.

## The playbook

Add the `agent` role to `playbooks/cassandra.yml`, after `java` and before `cassandra`:

```yaml
  roles:
    - role: axonops.axonops.java
    # Before cassandra: the Java agent must be installed before Cassandra starts with it.
    - role: axonops.axonops.agent
    - role: axonops.axonops.cassandra
    - role: axonops.axonops.nodetool
```

The whole file is in [`playbooks/cassandra.yml`](playbooks/cassandra.yml). The `pre_tasks` and `post_tasks` of lessons 9 and 11 stay as they are. Lesson 9 of the course with a self-hosted AxonOps server, [Connect the agents](../../09-connect-the-agents/), uses the same order.

Why this order:

- `cassandra-env.sh` loads the Java agent at every start of Cassandra. On a new server, the `cassandra` role starts Cassandra in one of its own tasks. The Java agent must be installed by then. Lesson 16 adds such a server.
- The `cassandra` role puts the `axonops` user in the `cassandra` group, and the `cassandra` user in the `axonops` group, so that the two agents can read each other's files. When it has to change the groups of `axonops` while `axon-agent` runs, it stops `axon-agent` first and starts it again afterwards.
- The `nodetool` role adds `axonops` to the `nodetool` group, which lets the agent run the wrapper of lesson 11. It needs the user, which the `cassandra` role creates.

## The axonops user and the nodetool group

The `cassandra` role creates the `axonops` user on every run, also before any agent is installed. In lesson 11 the `nodetool` role therefore already added `axonops` to the `nodetool` group. `axon-agent` starts for the first time in this run, after that change, so it has the group from its start.

A running program keeps the groups it started with. The `nodetool` role does not restart `axon-agent` when it adds `axonops` to the group. In this run that does not matter: the package install notifies the handler `Restart axon-agent`, and Ansible runs the handlers after all the roles, so after the `nodetool` role. In a later run where only the group changes, restart the agent by hand on each node: `sudo systemctl restart axon-agent`. A restart of `axon-agent` does not restart Cassandra.

## Run it

On `cass-02`, run `nodetool status` and check that it shows `UN` for every node. Then, on the control node, run:

```bash
ansible-playbook playbooks/cassandra.yml
```

`serial: 1` from lesson 9 does the work one node at a time. On `cass-01`:

1. The `agent` role adds the AxonOps package repository, installs `axon-agent` and the Java agent, writes `/etc/axonops/axon-agent.yml`, and writes a `sudo` rule that lets the `axonops` user start, stop, restart and check the status of the Cassandra service, and nothing else.
2. The `cassandra` role writes the new `cassandra-env.sh`, which loads the Java agent.
3. After the roles, the handlers restart `axon-agent` and Cassandra.
4. The playbook waits until `cass-01` is `UN` again and accepts client connections, and then goes on with `cass-02` and `cass-03`.

This is a rolling restart: one node is down at a time, and the cluster keeps running. `FAILED - RETRYING: [cass-01]: Wait until this node has joined the cluster` is normal during the restart. The recap shows `failed=0`.

The `agent` role also compares the agent packages with the latest AxonOps releases and prints the result. See [Latest version check](../../../roles/agent.md#latest-version-check).

> [!WARNING]
> This playbook restarts each node. Before running it on a cluster in use, check that `nodetool status` shows `UN` for every node.

## Check that it works

### The agent log

On `cass-02`:

```bash
sudo grep -E 'Successfully subscribed|bootstrapped' /var/log/axonops/axon-agent.log
```

The log is expected to hold a line with `Successfully subscribed`, and then `agent bootstrapped successfully`. The exact text of these lines is not checked in this course. An example of the output, shortened, not from a run of this course:

```text
... Successfully subscribed ...
... agent bootstrapped successfully
```

`agent bootstrapped successfully` means that `axon-agent` and the Java agent are connected. When the lines do not appear within a few minutes, read the last lines of the log, `sudo tail -n 50 /var/log/axonops/axon-agent.log`, and see [If the agent cannot connect](#if-the-agent-cannot-connect).

### The Java agent and the groups

```bash
pgrep -af javaagent | grep -o -- '-javaagent:[^ ]*' | grep axonops
id axonops
ps -o supgrp= -p "$(systemctl show -p MainPID --value axon-agent)"
```

- The first command shows a path under `/usr/share/axonops/`: Cassandra runs the Java agent. Without `| grep axonops`, it also shows the `jamm` agent that Cassandra always loads.
- `id axonops` lists the groups `cassandra` and `nodetool`.
- The last command lists the groups of the running `axon-agent`. It is expected to list `cassandra` and `nodetool` too. Without `nodetool`, restart the agent with `sudo systemctl restart axon-agent`.

### The console

Open the AxonOps Cloud console at <https://console.axonops.cloud>. The cluster `learning` is expected to be listed with three nodes. New metrics can take a few minutes to appear.

## Run it again

Back on the control node:

```bash
ansible-playbook playbooks/cassandra.yml
```

The recap should show `changed=0` for each node, and no handler should restart Cassandra or `axon-agent`.

## If the agent cannot connect

The agents of this course meet three things that the collection does not test them with:

| In this course | Since |
|---|---|
| The client port, 9042, accepts TLS 1.3 with the P-384 group only | Lesson 9 |
| The default login `cassandra` is disabled, and `dbadmin` is the only superuser | Lesson 10 |
| JMX needs a password | Lesson 11 |

What the collection holds for each, as far as this course can tell:

- **CQL with TLS.** The `agent` role has no variable for a CA file for CQL. `axon_agent_tls_cafile` is for the connection to the AxonOps server, not for Cassandra. The CA chain of the nodes is `/etc/cassandra/tls/client-ca-chain.pem`. Its folder is open to the `cassandra` group, which `axonops` is a member of, so the agent can read that file. The keys in the folder are for the `cassandra` user only.
- **A CQL login.** The `agent` role has no variable for a CQL user or password. The [`cassandra_access` role](../../../roles/cassandra_access.md#the-order) warns that a CQL login of the agent as `cassandra` breaks once `cassandra` is disabled. If the agent needs a CQL login, give it a user of its own with only the rights it needs, in `cassandra_access_users` of lesson 10, not `dbadmin` (opinion of the `cassandra_access` role).
- **The JMX password.** The `agent` role has no variable for a JMX login. The `nodetool` role puts `axonops` in the `nodetool` group, so the wrapper of lesson 11 adds the JMX login for the agent when the agent runs `/usr/local/bin/nodetool`. Whether the agent runs `nodetool`, and with which path, is not checked here.
- **The P-384 group.** Lesson 9 sets `-Djdk.tls.namedGroups=secp384r1` for the whole Java process of Cassandra, and the Java agent runs inside that process. The [AxonOps agent setup](https://axonops.com/docs/get_started/agent_setup/) says that the Java agent "reaches out directly to the AxonOps Agent binary". It does not say how. If that connection uses TLS, the setting applies to it as well. This is something to check, not a known fault. `axon-agent` is a separate program, so the setting does not apply to its connection to AxonOps Cloud.

The `axon-agent.yml` that the `agent` role writes holds no settings for CQL or JMX. If the log shows errors about CQL, a login, JMX or TLS, contact AxonOps support, with the lines from the log. Do not turn TLS, the logins or the JMX password off to make the agent connect.

<!-- TODO(owner): after a run of this lesson, replace this section with the settings the agent really needed, if any. -->

## If something goes wrong

| Symptom | Cause |
|---|---|
| `axon_agent_customer_name '...' is invalid` | The organization name in the encrypted file has other characters than lowercase letters, digits and dashes, or starts with a digit or ends with a dash. Check it in the console |
| `'vault_axonops_agent_key' is undefined` | The encrypted file is missing a value from lesson 12, or is not in `inventory/group_vars/all/` |
| `websocket: bad handshake` in the agent log | AxonOps Cloud does not accept the agent key. Check that the key comes from **Agent setup**, then **Agent keys**, and is not an API token |
| A node does not come back after the restart | Read the end of `/var/log/cassandra/system.log` on that node and `sudo journalctl -u cassandra`. Lines that mention `axonops` or `-javaagent` point to the Java agent. Contact AxonOps support before going on |
| The agent runs, but the console shows no metrics | Cassandra has not loaded the Java agent. `pgrep -af javaagent` on the node shows whether it has |
| The package install fails | The server cannot reach `packages.axonops.com` on port 443 |

The playbooks of this course do not set up a proxy. For servers that reach the internet only through a proxy, [Behind a proxy](../../existing-cluster/connect-to-cloud/#behind-a-proxy) in the course for an existing cluster shows the setting for `axon-agent`. Its first step, `axon_agent_check_connection`, belongs to a playbook of that course and does not apply here.

## Next

Lesson 14, Rotate certificates, is not written yet. Go on with [Add an application](../add-an-application/), lesson 15. The [course page](../cloud.md) lists all lessons.

Further reading: [`agent` role](../../../roles/agent.md), [AxonOps agent setup](https://axonops.com/docs/get_started/agent_setup/)
