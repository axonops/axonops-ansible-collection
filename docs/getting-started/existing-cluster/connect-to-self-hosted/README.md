Course: [existing cluster on a self-hosted AxonOps server](../self-hosted.md)

# Connect to the AxonOps server

Install the AxonOps agents on the Cassandra servers, one server at a time. Cassandra keeps running and is not restarted.

## What this lesson covers

- A playbook that checks the settings against the running server before it changes anything
- Trying a change on one server first with `--limit`

## Files

| File | Purpose |
|---|---|
| [`inventory/group_vars/cassandra.yml`](inventory/group_vars/cassandra.yml) | The settings from the last lesson and the AxonOps server settings |

## Add the AxonOps server settings

`inventory/group_vars/cassandra.yml` holds the settings from [Get to know the cluster](../get-to-know-the-cluster/). Add these lines below them:

```yaml
# Self-hosted AxonOps server
axon_agent_customer_name: mycompany   # must match axon_server_org_name in axonops_server.yml
axon_agent_server_host: "{{ hostvars['axonops-01'].node_ip }}"
axon_agent_tls_mode: disabled
```

`axon_agent_server_host` reads the address of the AxonOps server from the inventory, so it is written only once. The agents use port 1888 unless `axon_agent_server_port` says otherwise. The server from the [AxonOps server](../../08-axonops-server/) lesson does not use TLS for the agents, which is why `axon_agent_tls_mode` is `disabled`. The finished file is [`inventory/group_vars/cassandra.yml`](inventory/group_vars/cassandra.yml) in the lesson folder.

`mycompany` and the address 10.0.0.10 are examples. Use the `axon_server_org_name` from `inventory/group_vars/axonops_server.yml` and the `node_ip` of `axonops-01` from `inventory/hosts.yml`.

> [!WARNING]
> `axon_agent_tls_mode: disabled` sends the agent data over the network without encryption. It suits the lab server of this course only. A production AxonOps server needs TLS for the agents: see the TLS settings of the [`server`](../../../roles/server.md#tls-configuration) and [`agent`](../../../roles/agent.md#tls-configuration) roles.

## What the playbook does

The playbook `axonops.axonops.connect_existing_cluster` works on one server at a time and stops at the first error. Before it changes a server, it checks:

- that `axon_java_agent` is the right package for the Cassandra and Java versions that run on the server;
- that Cassandra runs under systemd, as the user, group and service in the settings, and reads `cassandra-env.sh` from the folder in the settings;
- that the server can reach the AxonOps server on port 1888.

Then it installs the agents and adds the line that loads the Java agent to `cassandra-env.sh`. Last, it checks the group memberships and that the line is there once. It does not restart Cassandra, so the Java agent is not loaded yet.

## Run it on one server

```bash
ansible-playbook axonops.axonops.connect_existing_cluster --limit cass-01
```

`--limit` runs a playbook on some of the servers in the inventory. The AxonOps server is not changed, because the playbook works only on the `cassandra` group. Check the result on the Cassandra server, from the control node:

```bash
ansible cass-01 -a "systemctl is-active axon-agent"
ansible cass-01 -a "grep -n axonops /etc/cassandra/cassandra-env.sh"
```

The same two commands can also run on `cass-01` itself, after logging in with `ssh`, without the `ansible cass-01 -a` part.

The first command prints `active`. The second shows the new line, `. /usr/share/axonops/axonops-jvm.options`. Use the folder from the settings if it is not `/etc/cassandra`.

## Run it on all servers

```bash
ansible-playbook axonops.axonops.connect_existing_cluster
```

The server from the first run is checked again and not changed. A second run of the playbook changes nothing on any server.

## If something goes wrong

The playbook stops before it changes a server when a check fails. Fix the cause and run it again.

| Message | Cause |
|---|---|
| `axon_java_agent is "...", which does not match Cassandra ...` | The setting is wrong or copied from another server. The message names the right package |
| `The settings do not match the running Cassandra` | A setting from the last lesson is wrong for this server. The message shows what the running Cassandra uses |
| `was not started by systemd` | Cassandra was started by hand or by another tool. Contact AxonOps support |
| `Timeout when waiting for 10.0.0.10:1888` | Port 1888 is blocked between this server and the AxonOps server, or `node_ip` of `axonops-01` is not an address that the Cassandra servers can reach |

The check of port 1888 can fail while the agent connection itself works, for example through a proxy. Then add `axon_agent_check_connection: false` to the settings to skip the check, as [Existing Cassandra clusters](../../../existing-clusters.md#step-3-connect-one-server-then-the-rest) explains. If `axon-agent` was given a proxy, as in [Behind a proxy](../connect-to-cloud/#behind-a-proxy) of the Cloud course, add the address of the AxonOps server to `no_proxy`, so that the agent connects to it directly.

The playbook can finish without errors while the agent is not connected yet. To see whether it is, read its log on a Cassandra server:

```bash
sudo tail -n 20 /var/log/axonops/axon-agent.log
```

From the control node, the same for `cass-01` is `ansible cass-01 --become -a "tail -n 20 /var/log/axonops/axon-agent.log"`.

| Message in the log | Cause |
|---|---|
| `agent waiting for connection...` | Normal until Cassandra restarts with the Java agent in the next lesson |
| `agent bootstrapped successfully` | The agent and the Java agent are connected. This line appears after the restart in the next lesson |

<!-- TODO(owner): check against a self-hosted server and add the log lines for (1) an organization name that does not match axon_server_org_name and (2) a server that cannot be reached on port 1888, with their fixes. -->

To undo everything this lesson did, see [the last lesson](../load-the-java-agent/#undo-it).

## Next

Go back to the [course page](../self-hosted.md).

Further reading: [Existing Cassandra clusters](../../../existing-clusters.md), [`agent`](../../../roles/agent.md)
