Course: [existing cluster on AxonOps Cloud](../cloud.md)

# Connect to AxonOps Cloud

Install the AxonOps agents on the Cassandra servers, one server at a time. Cassandra keeps running and is not restarted.

## What this lesson covers

- A playbook that checks the settings against the running server before it changes anything
- Trying a change on one server first with `--limit`

## Files

| File | Purpose |
|---|---|
| [`inventory/group_vars/cassandra.yml`](inventory/group_vars/cassandra.yml) | The settings from the last lesson and the AxonOps Cloud settings |

## Add the AxonOps Cloud settings

`inventory/group_vars/cassandra.yml` holds the settings from [Get to know the cluster](../get-to-know-the-cluster/). Add these lines below them:

```yaml
# AxonOps Cloud
axon_agent_customer_name: "{{ vault_axonops_org_name }}"
axon_agent_key: "{{ vault_axonops_agent_key }}"
axon_agent_tls_mode: TLS
```

The agent connects to AxonOps Cloud unless another server is set, so no address is needed. AxonOps Cloud accepts TLS connections only, hence `axon_agent_tls_mode: TLS`. The finished file is in the lesson folder.

## What the playbook does

The playbook `axonops.axonops.connect_existing_cluster` works on one server at a time and stops at the first error. Before it changes a server, it checks:

- that `axon_java_agent` is the right package for the Cassandra and Java versions that run on the server;
- that Cassandra runs under systemd, as the user, group and service in the settings, and reads `cassandra-env.sh` from the folder in the settings;
- that the server can reach AxonOps Cloud.

Then it installs the agents and adds the line that loads the Java agent to `cassandra-env.sh`. Last, it checks the group memberships and that the line is there once. It does not restart Cassandra, so the Java agent is not loaded yet.

## Run it on one server

```bash
ansible-playbook axonops.axonops.connect_existing_cluster --limit cass-01
```

`--limit` runs a playbook on some of the servers in the inventory. Check the result on that server:

```bash
systemctl is-active axon-agent
grep -n axonops /etc/cassandra/cassandra-env.sh
```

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
| `Timeout when waiting for agents.axonops.cloud:443` | The server cannot reach AxonOps Cloud. See the [last lesson](../cloud-account/#check-the-connection) |
| `'vault_axonops_agent_key' is undefined` | The encrypted file is missing a value, or is not in `inventory/group_vars/all/` |

The playbook can finish without errors while AxonOps Cloud still refuses the agent. To see whether the agent is connected, read its log on a Cassandra server:

```bash
sudo tail -n 20 /var/log/axonops/axon-agent.log
```

| Message in the log | Cause |
|---|---|
| `websocket: bad handshake` | AxonOps Cloud does not accept the agent key. Check that the key comes from **Agent setup**, then **Agent keys**, and is not an API token. Put the right key in the encrypted file and run the playbook again |
| `agent waiting for connection...` | Normal until Cassandra restarts with the Java agent in the next lesson |
| `agent bootstrapped successfully` | The agent and the Java agent are connected. This line appears after the restart in the next lesson |

### Behind a proxy

The connection check fails when the servers reach the internet only through a proxy. Add `axon_agent_check_connection: false` to the settings and run the playbook. Then, on each Cassandra server, give `axon-agent` the proxy, as described in [Proxy](https://axonops.com/docs/get_started/proxy/) in the AxonOps documentation:

```bash
sudo systemctl edit axon-agent.service
```

```ini
[Service]
Environment="https_proxy=http://proxy.example.com:3128"
Environment="no_proxy=localhost,127.0.0.1"
```

```bash
sudo systemctl restart axon-agent
```

To undo everything this lesson did, see [the last lesson](../load-the-java-agent/#undo-it).

## Next

Go back to the [course page](../cloud.md).

Further reading: [Existing Cassandra clusters](../../../existing-clusters.md), [`agent`](../../../roles/agent.md)
