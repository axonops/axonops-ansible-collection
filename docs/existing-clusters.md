# Connecting an Existing Cassandra Cluster

Four playbooks connect a running Apache Cassandra cluster to AxonOps, Cloud or self-hosted,
when this collection did not install that cluster. They install the AxonOps agent and the
AxonOps Java agent, and make only the changes listed in
[What changes on each server](#what-changes-on-each-server). They do not install, tune or
reconfigure Cassandra.

| Playbook | What it does | Changes the servers |
|----------|--------------|---------------------|
| `axonops.axonops.inspect_cluster` | Reads each server and prints the settings the other playbooks need | No |
| `axonops.axonops.connect_existing_cluster` | Installs and configures the agents, one server at a time. Does not restart Cassandra | Yes |
| `axonops.axonops.rolling_restart` | Restarts Cassandra one node at a time, so that it loads the Java agent | Restarts Cassandra |
| `axonops.axonops.disconnect_existing_cluster` | Removes what `connect_existing_cluster` added | Yes |

For anything beyond connecting the agents, such as tuning, upgrades, security settings or a
cluster that the playbooks reject, contact [AxonOps support](https://axonops.com/contact/).

## What changes on each server

`connect_existing_cluster` makes these changes and no others:

- The AxonOps package source: `/etc/apt/sources.list.d/packages_axonops_com_apt.list` and
  `/usr/share/keyrings/axonops-archive-keyring.gpg` on Debian and Ubuntu (the downloaded key
  also stays in `/tmp/axonops-repo-signing-key.gpg` until removal),
  `/etc/yum.repos.d/axonops-yum-noarch.repo` on Rocky Linux. Rocky Linux 9 is tested; RHEL uses
  the same steps but is not tested.
- The packages `axon-agent` and the Java agent for the Cassandra and Java versions, for example
  `axon-cassandra5.0-agent-jdk17`. On Debian and Ubuntu, `gnupg`, `apt-transport-https` and
  `debian-archive-keyring` are also installed when they are missing.
- The `axonops` user and group, created by the package.
- Group memberships: `axonops` joins the Cassandra group, so that the agent can read the
  Cassandra files, and the Cassandra user joins the `axonops` group, so that Cassandra can read
  the agent files. The Cassandra user is added with `gpasswd`, which writes only `/etc/group`
  and so also works for a Cassandra user from LDAP or SSSD. The `axonops` user is added with
  `usermod`, so the Cassandra group itself must be in `/etc/group`.
- `/etc/axonops/axon-agent.yml`, the agent settings, including the agent key for AxonOps Cloud.
- `/etc/sudoers.d/axonops`, which lets the agent run `systemctl start`, `stop`, `restart` and
  `status` for the Cassandra service only, so that AxonOps can restart Cassandra when asked.
- One line at the end of `cassandra-env.sh`, which loads the Java agent the next time Cassandra
  starts:

  ```bash
  . /usr/share/axonops/axonops-jvm.options
  ```

  The Java agent for Cassandra 3.0 has no `axonops-jvm.options`, so on Cassandra 3.0 the line
  loads the agent directly:

  ```bash
  JVM_OPTS="$JVM_OPTS -javaagent:/usr/share/axonops/axon-cassandra3.0-agent.jar=/etc/axonops/axon-agent.yml"
  ```

- The `axon-agent` service, enabled and started.
- Only when `axon_agent_needrestart_exclude` is set, on Debian and Ubuntu:
  `/etc/needrestart/conf.d/axonops.conf`, which keeps `needrestart` from restarting the services
  listed there. By default the agent role deletes this file if it exists.

On Debian and Ubuntu, Ansible rewrites comment lines in `/etc/apt/sources.list` when it adds the
package source (for example `## text` becomes `# # text`). The package sources in that file do
not change.

Cassandra keeps running. The Java agent loads at the next restart, which `rolling_restart` does
one node at a time. During package installation the playbook sets `NEEDRESTART_MODE=l`, so that
`needrestart` on Debian and Ubuntu lists services instead of restarting them.

`cassandra.yaml`, the JVM settings, kernel settings and the data are not touched. The package
lists are refreshed, and no other installed package is upgraded or removed.

The playbook sets two agent role variables itself, so values for them in the inventory have no
effect: `axon_agent_cassandra_config` (the line above) and `axon_agent_sudoers` (the rule above,
built from `cassandra_service`).

## Supported versions

The Java agent package depends on the Cassandra version and the Java version that Cassandra runs
on. `inspect_cluster` reads both from the running process and picks the package.

| Cassandra | Java | Java agent package | Tested with these playbooks |
|-----------|------|--------------------|-----------------------------|
| 3.0 | 8 | `axon-cassandra3.0-agent` | No |
| 3.11 | 8 | `axon-cassandra3.11-agent` | By hand |
| 4.0 | 8 | `axon-cassandra4.0-agent-jdk8` | No |
| 4.0 | 11 | `axon-cassandra4.0-agent` | In CI |
| 4.1 | 8 | `axon-cassandra4.1-agent-jdk8` | No |
| 4.1 | 11 | `axon-cassandra4.1-agent` | By hand, two nodes |
| 5.0 | 11 | `axon-cassandra5.0-agent-jdk11` | No |
| 5.0 | 17 | `axon-cassandra5.0-agent-jdk17` | In CI |

`inspect_cluster` stops on DataStax Enterprise, and reports a problem when Cassandra does not
run as a systemd service. Neither is covered by these playbooks.

## Before starting

- Ansible on a control machine, with SSH and `sudo` access to every Cassandra server, and this
  collection installed:

  ```bash
  ansible-galaxy collection install axonops.axonops
  ```

- Cassandra running on every server, and every node up and normal (`UN` in `nodetool status`).
- An inventory group with the Cassandra servers. The playbooks use the group `cassandra`. For
  another group, add `-e cassandra_hosts=<group>` to every command. This setting does not work
  from the inventory, because Ansible picks the hosts before it reads inventory variables.
  A minimal inventory:

  ```ini
  [cassandra]
  cass1.example.com
  cass2.example.com
  cass3.example.com
  ```

- Each server can reach the AxonOps server:
  - AxonOps Cloud: `agents.axonops.cloud` on port 443. The organization name and the agent key
    come from AxonOps Cloud.
  - Self-hosted AxonOps: the server address, port 1888 unless set otherwise.

## Step 1: Inspect the cluster

```bash
ansible-playbook -i inventory axonops.axonops.inspect_cluster
```

For self-hosted AxonOps, add `-e axon_agent_server_host=<server address>` so that the
connection check uses the right server.

The playbook prints, for each server, the Cassandra and Java versions, any problems, and the
settings to put in the inventory:

```text
ok: [cass1] => {
    "msg": [
        "Cassandra 5.0.9 on Java 17",
        "Settings for the inventory:",
        "axon_java_agent: axon-cassandra5.0-agent-jdk17",
        "axon_agent_cassandra_config_directory: /etc/cassandra",
        "cassandra_user: cassandra",
        "cassandra_group: cassandra",
        "cassandra_service: cassandra",
        "cassandra_nodetool: /usr/bin/nodetool"
    ]
}
```

Lines that start with `PROBLEM` must be fixed before going on:

| Problem | What to do |
|---------|------------|
| No AxonOps agent for this combination of Cassandra and Java | Contact AxonOps support |
| Cannot connect to the AxonOps server | Open the firewall from the server to the host and port shown |
| The folder with `cassandra-env.sh` was not found | Find it by hand and set `axon_agent_cassandra_config_directory` |
| Cassandra does not run as a systemd service | Not covered by these playbooks; contact AxonOps support |
| Nodes are not up and normal | Repair the cluster first |

`inspect_cluster` runs `nodetool status` as the user that runs Cassandra, without a JMX login,
or through the nodetool front door when it is installed (see
[How the playbooks run nodetool](#how-the-playbooks-run-nodetool)). On a cluster where JMX needs
a login and the front door is not installed, the `NOTE` that `nodetool status` failed is
therefore expected. `rolling_restart` takes the login as described below.

## Step 2: Put the settings in the inventory

The values printed in step 1 go in `group_vars` or `host_vars`, together with the AxonOps
settings:

```yaml
# group_vars/cassandra.yml
axon_agent_customer_name: my-org            # the AxonOps organization name

# AxonOps Cloud
axon_agent_key: "{{ vault_axon_agent_key }}"

# Self-hosted AxonOps, instead of the key
# axon_agent_server_host: axonops.example.com
# axon_agent_server_port: 1888

# From inspect_cluster
axon_java_agent: axon-cassandra5.0-agent-jdk17
axon_agent_cassandra_config_directory: /etc/cassandra
cassandra_user: cassandra
cassandra_group: cassandra
cassandra_service: cassandra
cassandra_nodetool: /usr/bin/nodetool

# Only when JMX needs a login
# cassandra_jmx_user: monitor
# cassandra_jmx_password: "{{ vault_cassandra_jmx_password }}"
```

Keep the agent key and the JMX password encrypted. For example, create
`group_vars/cassandra/vault.yml` with `ansible-vault create group_vars/cassandra/vault.yml`,
put `vault_axon_agent_key: <key>` in it, and add `--ask-vault-pass` to each `ansible-playbook`
command. With a `vault.yml` file, the settings above go in `group_vars/cassandra/main.yml`
next to it instead of `group_vars/cassandra.yml`.

## Step 3: Connect one server, then the rest

```bash
ansible-playbook -i inventory axonops.axonops.connect_existing_cluster --limit <one server>
ansible-playbook -i inventory axonops.axonops.connect_existing_cluster
```

The playbook works on one server at a time and stops at the first error. Before it changes a
server it checks:

- that `axon_java_agent` is the right package for the Cassandra and Java versions that run on
  the server, so a missing or copied value cannot install the wrong agent;
- that `cassandra_service`, `cassandra_user` and `cassandra_group` are plain names (letters,
  digits, `_`, `.` and `-`, and also `@` in the service name), because the service name goes
  into the sudo rule, and that `visudo` accepts the rule before it is written;
- that the Cassandra group is in `/etc/group`. A group from LDAP or SSSD cannot get the
  `axonops` user as a member, so the playbook stops and points to AxonOps support;
- that the Cassandra user and `cassandra-env.sh` exist;
- that the settings match the running Cassandra process: it must run as `cassandra_user` and
  `cassandra_group`, under the systemd service `cassandra_service`, and read `cassandra-env.sh`
  from `axon_agent_cassandra_config_directory` (a symbolic link to the same folder is fine).
  The group memberships and the Java agent line only work when they go to the user, group and
  file that Cassandra really uses, so a wrong value stops the playbook before it changes
  anything;
- the connection to the AxonOps server. Set `axon_agent_check_connection: false` to skip this
  check, for example when a proxy is in the way.

Cassandra must run under systemd, because the AxonOps agent restarts it with `systemctl`. A
Cassandra started another way is refused.

After the agent is installed, the playbook checks that the `axonops` user is in
`cassandra_group`, that `cassandra_user` is in the `axonops` group, and that the
`cassandra-env.sh` Cassandra reads loads the Java agent exactly once. It also checks that the
file the line loads exists (`/usr/share/axonops/axonops-jvm.options`, or the agent jar on
Cassandra 3.0), because Cassandra does not start when `cassandra-env.sh` loads a missing file.
If the check fails, do not restart Cassandra: run `disconnect_existing_cluster` to take the line
out, and contact AxonOps support. Group changes only reach a process when it starts, so the
playbook also restarts `axon-agent` when the running agent does not have the Cassandra group
yet, for example after an earlier run stopped halfway.

A second run changes nothing.

## Step 4: Restart Cassandra one node at a time

```bash
ansible-playbook -i inventory axonops.axonops.rolling_restart
```

For each node, the playbook:

1. Stops, without touching the node, if `axon_agent_cassandra_config_directory` is set and
   has no `cassandra-env.sh`.
2. Checks that Cassandra runs on the node as the systemd service `cassandra_service` (default
   `cassandra`, also when the value is empty). Otherwise it stops before the drain, because a
   restart of another service would leave a drained Cassandra running.
3. Runs `nodetool status` and stops, without touching the node, if `nodetool` fails or if any
   node in the cluster is not up and normal.
4. Runs `nodetool drain`, which writes memory to disk and stops accepting requests.
5. Restarts the Cassandra service.
6. Waits until the node accepts client connections (`nodetool statusbinary`), then until a
   socket listens on its client port, then until every node is up and normal again. The port is
   `-Dcassandra.native_transport_port` on the command line of the running Cassandra, or else
   `native_transport_port` in the `cassandra.yaml` that it reads, or else 9042.
   A node that did not accept client connections before the restart
   (`start_native_transport: false`) is only waited for until every node is up.
7. When `axon_agent_cassandra_config_directory` is set, as in the inventory from Step 2, checks
   the restarted process: it must run the AxonOps Java agent exactly when the
   `cassandra-env.sh` that it reads loads it (comment lines do not count). With the agent
   loaded, Cassandra must have the `axonops` group and the running `axon-agent` must have the
   Cassandra group. Group changes only reach a process when
   it starts, so a failure here usually means `axon-agent` or Cassandra has not been restarted
   since the playbook `connect_existing_cluster` ran. Then the playbook goes on to the next
   node.

Without `cassandra_nodetool`, the playbook uses the `nodetool` that belongs to the running
Cassandra, so it also works where `nodetool` is not in the `PATH` of `sudo`, for example on a
cluster built with the `axonops.axonops.cassandra` role.

### How the playbooks run nodetool

`rolling_restart`, `upgrade_agents` and `inspect_cluster` run with `become`, but they never run
the `nodetool` of Cassandra as `root`. The `nodetool` script reads and runs files from the
Cassandra folders, such as `cassandra.in.sh`, `cassandra-env.sh` on 3.11 and 4.1 and the
`jvm*-clients.options` files on 4.1 and 5.0. Whoever can change those files would run code as
`root` if `root` ran `nodetool`. See [Cassandra file ownership](roles/cassandra-file-ownership.md).

- When the [nodetool role](roles/nodetool.md) has installed its front door
  (`nodetool_wrapper_path`, default `/usr/local/bin/nodetool`), and `root` owns the front
  door, its direct gatekeeper and every folder above them and nobody else can write them,
  the playbooks call the front door. It
  runs `nodetool` as the Cassandra user and adds the JMX login from the password file of the
  cassandra role. `cassandra_jmx_password` is then not used. See
  [nodetool security](roles/nodetool-security.md).
- Otherwise they run the `nodetool` of the running Cassandra as the user and group that run
  Cassandra, with a clean environment: only `PATH`, `HOME`, `LANG` and the `JAVA_HOME` of the
  running Cassandra.
- `cassandra_nodetool_wrapper: false`, for a play or with `-e` for a run, skips the front door.
  `nodetool` still runs as the Cassandra user.
- When the front door exists but its owner or mode is wrong, the playbook says so and runs
  `nodetool` as the Cassandra user.

If JMX needs a login and the front door is not used, set `cassandra_jmx_user` and
`cassandra_jmx_password`. The playbook writes the login to a temporary file in `/tmp` that
belongs to the Cassandra user with mode `0600`, so only that user and `root` can read it. It
passes the file to `nodetool` with `-pwf`, and deletes it at the end, also when a task fails.
If the run is interrupted, for example with Ctrl-C or a lost connection, the file stays until
it is deleted by hand. The password does not appear in the output.

Each of the three waits, for client connections, for the client port and then for every node
up, gets 600 seconds.
A node that replays a large commit log may need longer: set `cassandra_restart_timeout` in
seconds. When the time runs out the run stops, and the node keeps starting on its own.

`--check` shows which nodes would restart and restarts none.

A second run restarts every node again. To restart only the nodes that do not load the agent
yet, for example after a run stopped halfway, run `inspect_cluster`: it prints
`NOTE: an AxonOps Java agent is already loaded.` for each server that is done. Pass the others
with `--limit`. A run that stops after the drain, for example with Ctrl-C or a lost
connection, leaves that node drained: it accepts no requests until Cassandra is restarted with
`sudo systemctl restart cassandra` (or the name in `cassandra_service`).

### When a node does not start

If Cassandra does not come back after the restart, the run stops and the other nodes are not
touched. Read `system.log` and `journalctl -u cassandra` on that node. If the Java agent is the
cause, run `disconnect_existing_cluster --limit <that node>`: with Cassandra stopped it takes
the line out of `cassandra-env.sh` and leaves the agent installed. Then start Cassandra, wait
until `nodetool status` shows every node as `UN`, and contact AxonOps support before going on
with the other nodes.

After the restart the nodes appear in AxonOps. Running `inspect_cluster` again shows
`NOTE: an AxonOps Java agent is already loaded.` for each server.

## Upgrading the agents

The playbook `axonops.axonops.upgrade_agents` upgrades the Go agent and the Java agent with the
same inventory, one node at a time, and only where a newer version is the target. It restarts
Cassandra for a new Java agent only with `upgrade_restart_cassandra: true`. See
[AxonOps agents](upgrading.md#axonops-agents).

## Removing AxonOps

Cassandra does not start when `cassandra-env.sh` loads the Java agent and the agent files are
gone. The playbook therefore removes the agent only when Cassandra does not run it and no line in
`cassandra-env.sh` mentions `/usr/share/axonops/` (comment lines do not count).

Before it changes anything, the playbook checks that a running Cassandra reads
`cassandra-env.sh` from `axon_agent_cassandra_config_directory`, and stops and changes nothing
when it reads another folder. Only the running process shows which file Cassandra uses, so with
Cassandra stopped the playbook takes the line out of the configured `cassandra-env.sh` and
keeps the agent installed. Start Cassandra and run the playbook again to remove the agent.
During package removal it sets `NEEDRESTART_MODE=l`, so that `needrestart` does not restart
Cassandra.

If Cassandra was restarted after connecting, removal takes three runs:

```bash
# 1. Remove the line from cassandra-env.sh. The agent stays while Cassandra still runs it.
ansible-playbook -i inventory axonops.axonops.disconnect_existing_cluster
# 2. Restart Cassandra without the Java agent.
ansible-playbook -i inventory axonops.axonops.rolling_restart
# 3. Remove the packages, the settings, the package source, the sudo rule, and the axonops user
#    and group, which also ends the group memberships.
ansible-playbook -i inventory axonops.axonops.disconnect_existing_cluster
```

What stays:

- The data and logs of the agent in `/var/lib/axonops` and `/var/log/axonops`. Delete them by
  hand when they are not needed: `sudo rm -r /var/lib/axonops /var/log/axonops`.
- On Debian and Ubuntu, `gnupg`, `apt-transport-https` and `debian-archive-keyring` if the
  connect step installed them, and the rewritten comment lines in `/etc/apt/sources.list`.

If Cassandra was never restarted after connecting, the first run removes everything.

When `axon-server` or `axon-dash` is installed on the same server, the playbook removes only the
agent packages, `/etc/axonops/axon-agent.yml`, the sudo rule and the group memberships. The
`axonops` user and group, the rest of `/etc/axonops` and the AxonOps package source stay,
because those packages use them.

The playbook only removes lines that start with `. /usr/share/axonops/axonops-jvm.options` or
with `JVM_OPTS=` and load `-javaagent:/usr/share/axonops/`. Indented lines are left alone,
because removing them can break the file, for example the `if`/`else` block that the
`axonops.axonops.cassandra` role writes. The playbook prints those lines and keeps the agent.
Remove the whole block by hand, restart Cassandra, and run the playbook again.

## How the playbooks are tested

The `existing-cluster` Molecule scenario in `extensions/molecule/` installs Cassandra without
this collection and records the state of the server. It then connects the server and compares
the state with the list above, checks that Cassandra was not restarted, and checks the sudo
rule, the group memberships and the one added line. It runs each playbook with unsafe settings
(a wrong Java agent, bad service names, a node down or unknown, a missing `cassandra-env.sh`, a
Cassandra group from outside `/etc/group`, a wrong service for the restart, a wrong folder for
the removal) and checks that each run stops and changes nothing. It also checks a missing
`axonops-jvm.options`, a dry run of the removal, removal while Cassandra is stopped (the line
goes, the agent stays), a restart with `start_native_transport: false`, without
`cassandra_nodetool` and with an empty `cassandra_service`, and a commented-out agent line. On
Debian and Ubuntu it also checks the group membership of a user from outside `/etc/passwd` and
removal next to an `axon-dash` package. Last, it restarts, removes AxonOps, and compares the
state with the state before:

| Platform | Cassandra |
|----------|-----------|
| Debian 12, Ubuntu 24.04, Ubuntu 26.04 | Apache Debian package 5.0, Java 17 |
| Rocky Linux 9 | Apache RPM 5.0, Java 17 |
| Ubuntu 22.04 | Apache tar file 4.0 with its own user, service name and folder, Java 11, JMX password |

Cassandra 3.11 on Java 8 and a two-node 4.1 cluster on Java 11 were also tested by hand.
