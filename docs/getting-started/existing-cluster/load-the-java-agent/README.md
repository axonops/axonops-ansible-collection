Course: [existing cluster on AxonOps Cloud](../cloud.md) | [existing cluster on a self-hosted AxonOps server](../self-hosted.md)

# Load the Java agent

Restart Cassandra one node at a time, so that it loads the Java agent, and see the cluster in AxonOps.

## What this lesson covers

- Restarting a running cluster safely
- Checking the result from the running processes
- Undoing the connection

## Before starting

Cassandra loads the Java agent only when it starts. Until the restart, AxonOps has no metrics from Cassandra.

Plan the restart like any other restart of the cluster: in a maintenance window, when every node is up and normal. Teams that already have a procedure for restarts can use it instead of the playbook below. Restart one node at a time, and wait until it is back and every node is `UN` before the next.

## Restart one node at a time

The playbook restarts every server in the `cassandra` group, one at a time. Preview it, then restart one node and check it before the rest:

```bash
ansible-playbook axonops.axonops.rolling_restart --check
ansible-playbook axonops.axonops.rolling_restart --limit cass-01
ansible-playbook axonops.axonops.rolling_restart --limit '!cass-01'
```

`--check` shows which nodes would restart and restarts none. `'!cass-01'` means every server except `cass-01`.

For each node, the playbook:

1. Runs `nodetool status` and stops, without touching the node, if `nodetool` fails, if any node in the cluster is not up and normal, or if the folder in `axon_agent_cassandra_config_directory` has no `cassandra-env.sh`.
2. Runs `nodetool drain`, which writes memory to disk and stops accepting requests.
3. Restarts the Cassandra service named in `cassandra_service`.
4. Waits until the node accepts client connections and every node is up and normal again.
5. Checks that the restarted Cassandra runs the Java agent exactly when `cassandra-env.sh` loads it, and that Cassandra and `axon-agent` have each other's groups.

Then it goes on to the next node, and stops at the first failure. Each of the two waits gets 600 seconds. A node that replays a large commit log may need longer: set `cassandra_restart_timeout` in seconds.

### When JMX needs a login

`nodetool` talks to Cassandra over JMX. If JMX needs a login, add the user to `inventory/group_vars/cassandra.yml`, and the password to the encrypted file as `vault_cassandra_jmx_password` with `ansible-vault edit inventory/group_vars/all/vault.yml`:

```yaml
cassandra_jmx_user: monitor
cassandra_jmx_password: "{{ vault_cassandra_jmx_password }}"
```

The playbook passes the password to `nodetool` in a file that only root can read, and deletes the file at the end. The password does not appear in the output.

## Check that it works

Run the playbook from [Get to know the cluster](../get-to-know-the-cluster/) again:

```bash
ansible-playbook axonops.axonops.inspect_cluster
```

Each server now shows `NOTE: an AxonOps Java agent is already loaded.`

Then open AxonOps: the Cloud console at <https://console.axonops.cloud>, or the dashboard of the self-hosted server. The cluster is listed under its `cluster_name` from `cassandra.yaml`, with all its nodes. New metrics can take a few minutes to appear.

## If something goes wrong

| Message | Cause |
|---|---|
| `nodetool status failed on ..., so nothing was restarted` | JMX needs a login, or `cassandra_nodetool` is wrong. Nothing was changed |
| `Not every node is up and normal, so this node was not restarted` | A node is down or joining. Repair the cluster, then run the playbook again |
| `runs 0 AxonOps Java agent(s), but ... loads the agent` | Cassandra started without the agent. Read the end of its `system.log`, in Cassandra's log folder, for example `/var/log/cassandra` |
| `must have the axonops group and the running axon-agent must have the ... group` | The group memberships are missing. Run `connect_existing_cluster`, then restart the node with this playbook and `--limit` |
| The cluster does not appear in AxonOps after a few minutes | On a Cassandra server, `sudo grep bootstrapped /var/log/axonops/axon-agent.log` should show `agent bootstrapped successfully`. If not, read the rest of that log |

When a run stops halfway, the nodes that were already restarted stay restarted. Running the playbook again restarts every node again, so use `--limit` to restart only the nodes that are left.

## Undo it

The Java agent cannot be removed from a running Cassandra, and Cassandra does not start when `cassandra-env.sh` loads an agent that is no longer installed. Removal therefore takes three runs:

```bash
# 1. Remove the line from cassandra-env.sh. The agent stays while Cassandra still runs it.
ansible-playbook axonops.axonops.disconnect_existing_cluster
# 2. Restart Cassandra without the Java agent.
ansible-playbook axonops.axonops.rolling_restart
# 3. Remove the packages, the settings, the package source, the sudo rule, and the axonops user
#    and group.
ansible-playbook axonops.axonops.disconnect_existing_cluster
```

Before the restart in this lesson, the first run removes everything. The agent's data and logs in `/var/lib/axonops` and `/var/log/axonops` stay; [Existing Cassandra clusters](../../../existing-clusters.md#removing-axonops) lists everything that stays.

## Where to go next

The cluster is monitored, and nothing else on it has changed.

Turning on TLS, database logins or a JMX password in a cluster that already serves applications needs planning, to avoid downtime and locked-out applications. Contact AxonOps support to discuss the approach before changing a running cluster.

Further reading: [Existing Cassandra clusters](../../../existing-clusters.md), [`configurations`](../../../roles/configurations.md) for alerts and notifications as code
