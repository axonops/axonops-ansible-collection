Course: [existing cluster on AxonOps Cloud](../cloud.md) | [existing cluster on a self-hosted AxonOps server](../self-hosted.md)

# Load the Java agent

Restart Cassandra one node at a time, so that it loads the Java agent, and see the cluster in AxonOps.

## What this lesson covers

- Restarting a running cluster safely
- Checking the first node before the rest
- Checking the result from the running processes
- Undoing the connection

## Before starting

Cassandra loads the Java agent only when it starts. Until the restart, AxonOps has no metrics from Cassandra.

Plan the restart like any other restart of the cluster: in a maintenance window, when every node is up and normal. Teams that already have a procedure for restarts can use it instead of the playbook below. Restart one node at a time, and wait until it is back and every node is `UN` before the next.

## Before the restart

Check these on the day of the restart. The `nodetool` commands run on a Cassandra server, after logging in with `ssh`, or from the control node as, for example, `ansible cassandra -a "nodetool netstats"`.

- [ ] No repair, streaming, bootstrap or decommission is running. On every node, `nodetool netstats` shows `Not sending any streams.`, and `nodetool compactionstats` shows no `Validation` compactions, which belong to a repair.
- [ ] Scheduled repairs and backups are paused for the window.
- [ ] Every keyspace can lose one node. With the consistency levels that the applications use, the replication factor must allow one replica to be down: for example `QUORUM` with a replication factor of 3. A replication factor of 1 cannot. `cqlsh -e "SELECT keyspace_name, replication FROM system_schema.keyspaces;"`, run on a Cassandra server with a login if the cluster needs one, shows the replication of every keyspace. With logins, this includes `system_auth`.
- [ ] `nodetool describecluster` shows one schema version.
- [ ] Each node is down for less than the hint window, 3 hours by default (`max_hint_window` in `cassandra.yaml`, or `max_hint_window_in_ms` before Cassandra 4.1). Within it, the other nodes keep the writes that the node missed and send them when it is back. A longer stop needs a repair afterwards.

## Restart one node at a time

The playbook restarts every server in the `cassandra` group, one at a time. Preview it, then restart one node and check it before the rest:

```bash
ansible-playbook axonops.axonops.rolling_restart --check
ansible-playbook axonops.axonops.rolling_restart --limit cass-01
```

`--check` shows which nodes would restart and restarts none. In these commands, `cass-01` stands for the first node. Recommended: a node that is not a seed (the seeds are listed under `seed_provider` in `cassandra.yaml`), because the other nodes use the seeds to find each other.

For each node, the playbook:

1. Checks that Cassandra runs as the systemd service in `cassandra_service` (`cassandra` when it is empty), that the folder in `axon_agent_cassandra_config_directory` has a `cassandra-env.sh`, and that `nodetool status` works and shows every node as `UN`. Otherwise it stops before it touches the node.
2. Runs `nodetool drain`, which writes memory to disk and stops accepting requests.
3. Restarts the Cassandra service.
4. Waits until the node accepts client connections and every node is up and normal again. A node that did not accept client connections before the restart (`start_native_transport: false`) is only waited for until every node is up.
5. Checks that the restarted Cassandra runs the Java agent exactly when its `cassandra-env.sh` loads it (comment lines do not count), and that Cassandra and `axon-agent` have each other's groups.

Then it goes on to the next node, and stops at the first failure. Each of the two waits gets 600 seconds. A node that replays a large commit log may need longer: set `cassandra_restart_timeout` in seconds. When the time runs out the run stops, and the node keeps starting on its own.

Without `cassandra_nodetool`, the playbook uses the `nodetool` of the running Cassandra. The details are in [Step 4](../../../existing-clusters.md#step-4-restart-cassandra-one-node-at-a-time) of the reference.

### Check the first node

Before the rest, check the first node:

- The playbook ended with `failed=0`. It has already checked that the restarted Cassandra runs the Java agent.
- `nodetool status` shows every node as `UN`.
- `ansible cass-01 --become -a "grep bootstrapped /var/log/axonops/axon-agent.log"` shows `agent bootstrapped successfully`.
- The node appears in AxonOps, as in [Check that it works](#check-that-it-works).

Then wait, and compare the heap use, the garbage collection pauses and the read and write latency of that node with the other nodes, in the monitoring that the cluster already has. Recommended: wait at least through one busy period of the applications, because changes in memory use or latency show under load. Then restart the rest:

```bash
ansible-playbook axonops.axonops.rolling_restart --limit '!cass-01'
```

`'!cass-01'` means every server except `cass-01`.

### When JMX needs a login

`nodetool` talks to Cassandra over JMX. If JMX needs a login, add the user to `inventory/group_vars/cassandra.yml`, and the password to the encrypted file as `vault_cassandra_jmx_password` with `ansible-vault edit inventory/group_vars/all/vault.yml`:

```yaml
cassandra_jmx_user: monitor
cassandra_jmx_password: "{{ vault_cassandra_jmx_password }}"
```

The playbook passes the password to `nodetool` in a file in `/tmp` that only root can read, and deletes the file at the end, also when a task fails. The password does not appear in the output. If the run is interrupted, for example with Ctrl-C or a lost connection, the file stays: delete `/tmp/nodetool-*` on that node by hand.

The lessons keep every secret in `inventory/group_vars/all/vault.yml`. [Step 2](../../../existing-clusters.md#step-2-put-the-settings-in-the-inventory) of the reference uses `group_vars/cassandra/vault.yml` instead. Both work.

## If a run stops halfway

The nodes that were already restarted stay restarted. A second run restarts every node again. To restart only the nodes that are left, run `inspect_cluster`: it prints `NOTE: an AxonOps Java agent is already loaded.` for each node that is done. Pass the others with `--limit`, for example `--limit cass-02,cass-03`.

A run that stops after the drain, for example with Ctrl-C or a lost connection, leaves that node drained: it accepts no requests until Cassandra restarts. On that node, run `sudo systemctl restart cassandra`, or the name in `cassandra_service`, and wait until `nodetool status` shows every node as `UN`.

## When a node does not start

If Cassandra does not come back after the restart, the run stops and the other nodes are not touched. Then:

1. On that node, read the end of `system.log`, in Cassandra's log folder such as `/var/log/cassandra`, and the output of `sudo journalctl -u cassandra`.
2. If the messages point to the Java agent, for example lines that mention `axonops` or `-javaagent`, take its line out from the control node: `ansible-playbook axonops.axonops.disconnect_existing_cluster --limit cass-02`, with the name of that node. With Cassandra stopped, the playbook takes the line out of `cassandra-env.sh` and leaves the agent installed. Otherwise, treat it like any other failed start.
3. Start Cassandra on that node: `sudo systemctl start cassandra`, or the name in `cassandra_service`.
4. Wait until `nodetool status` shows every node as `UN`.
5. Contact AxonOps support before going on with the other nodes.

The reference has the same steps in [When a node does not start](../../../existing-clusters.md#when-a-node-does-not-start).

## Check that it works

Run the playbook from [Get to know the cluster](../get-to-know-the-cluster/) again:

```bash
ansible-playbook axonops.axonops.inspect_cluster
```

Each server now shows `NOTE: an AxonOps Java agent is already loaded.`

Then open AxonOps:

- AxonOps Cloud: the console at <https://console.axonops.cloud>.
- Self-hosted: the dashboard at `http://192.0.2.10:3000`, with the address of the AxonOps server that the browser can reach, as in the [AxonOps server](../../08-axonops-server/#check-that-it-works) lesson. Allow only trusted addresses to reach port 3000, because the dashboard has no login.

The cluster is listed under its `cluster_name` from `cassandra.yaml`, with all its nodes. New metrics can take a few minutes to appear.

## If something goes wrong

| Message | Cause |
|---|---|
| `cassandra-env.sh was not found on ..., so nothing was restarted` | `axon_agent_cassandra_config_directory` is wrong for this node. Nothing was changed |
| `No running Cassandra was found on ..., so nothing was restarted` | Cassandra is stopped on this node. Start it, wait until every node is `UN`, and run the playbook again with `--limit` for the nodes that are left |
| `runs as the systemd service "...", but cassandra_service is "..."` | `cassandra_service` is wrong. Set it to the name that `inspect_cluster` prints. Nothing was changed |
| `nodetool status failed on ..., so nothing was restarted` | JMX needs a login, or `cassandra_nodetool` is wrong. Nothing was changed |
| `Not every node is up and normal, so this node was not restarted` | A node is down or joining. Bring every node back to `UN`, then run the playbook again with `--limit` for the nodes that are left |
| The task `Wait until Cassandra accepts client connections` or `Wait until every node is up` fails | The node did not come back within `cassandra_restart_timeout`. It keeps starting on its own. Watch `nodetool status`; if the node does not come back, see [When a node does not start](#when-a-node-does-not-start) |
| `runs 0 AxonOps Java agent(s), but ... loads the agent` | Cassandra started without the agent. Read the end of its `system.log`, in Cassandra's log folder, for example `/var/log/cassandra` |
| `must have the axonops group and the running axon-agent must have the ... group` | The group memberships are missing. Run `connect_existing_cluster`, then restart the node with this playbook and `--limit` |
| The cluster does not appear in AxonOps after a few minutes | On a Cassandra server, `sudo grep bootstrapped /var/log/axonops/axon-agent.log` should show `agent bootstrapped successfully`. If not, read the rest of that log. On the self-hosted course, also check that port 1888 is open |

## Keeping it connected

The Java agent loads at every start of Cassandra, as long as the line stays in `cassandra-env.sh`.

- A configuration management tool, or a package upgrade, that writes its own `cassandra-env.sh` drops the line. Cassandra then starts without the Java agent at its next restart, and AxonOps gets no more metrics from it. Add the line to the copy that the tool manages, or run `connect_existing_cluster` again after each such change.
- A Cassandra upgrade or a Java upgrade needs the Java agent package for the new versions. Run `inspect_cluster` again after the upgrade: it prints the package for the versions that run. Put it in `axon_java_agent` and run `connect_existing_cluster`.
- New releases of the agents come from the AxonOps repository. `axonops.axonops.upgrade_agents` installs them one node at a time with the same inventory. A new Java agent loads only at the next restart of Cassandra. See [AxonOps agents](../../../upgrading.md#axonops-agents) in the upgrade guide.

<!-- TODO(owner): check and add the order of the steps for a Cassandra or Java upgrade on a connected cluster (when to install the new Java agent package, and whether Cassandra starts with the old one). -->

## Undo it

The Java agent cannot be removed from a running Cassandra, and Cassandra does not start when `cassandra-env.sh` loads an agent that is no longer installed. After the restart in this lesson, removal therefore takes three runs:

```bash
# 1. Remove the line from cassandra-env.sh. The agent stays while Cassandra still runs it.
ansible-playbook axonops.axonops.disconnect_existing_cluster
# 2. Restart Cassandra without the Java agent.
ansible-playbook axonops.axonops.rolling_restart
# 3. Remove the packages, the settings, the package source, the sudo rule, and the axonops user
#    and group.
ansible-playbook axonops.axonops.disconnect_existing_cluster
```

If Cassandra was never restarted after `connect_existing_cluster`, one run removes everything.

The second run is a rolling restart like the one in this lesson, so the same checklist and the section [If a run stops halfway](#if-a-run-stops-halfway) apply. On a node where Cassandra still runs the Java agent, the third run removes nothing more and prints that Cassandra still runs with the Java agent.

The playbook also:

- stops and changes nothing when the running Cassandra reads `cassandra-env.sh` from another folder than `axon_agent_cassandra_config_directory`;
- takes the line out and keeps the agent installed when Cassandra is stopped. Start Cassandra and run the playbook again to remove the agent;
- leaves indented lines alone, for example the `if`/`else` block that the `axonops.axonops.cassandra` role writes. It prints them and keeps the agent. Remove the block by hand, restart Cassandra, and run the playbook again;
- removes only the agent on a server that also runs `axon-server` or `axon-dash`;
- holds `needrestart` in list mode, so that removing the packages does not restart Cassandra.

The agent's data and logs in `/var/lib/axonops` and `/var/log/axonops` stay. [Removing AxonOps](../../../existing-clusters.md#removing-axonops) lists everything that stays.

<!-- TODO(owner): add how to remove the disconnected cluster from the AxonOps Cloud console and from the self-hosted dashboard; the menu names could not be checked in this repo. -->

## Where to go next

The cluster is monitored, and nothing else on it has changed.

Turning on TLS, database logins or a JMX password in a cluster that already serves applications needs planning, to avoid downtime and locked-out applications. Contact AxonOps support to discuss the approach before changing a running cluster.

Further reading: [Existing Cassandra clusters](../../../existing-clusters.md), [`configurations`](../../../roles/configurations.md) for alerts and notifications as code
