Course: [new cluster on AxonOps Cloud](../cloud.md)

# JMX and nodetool

Give JMX a password, apply it with a restart of one node at a time, and install the `nodetool` role so that people and the AxonOps agent can run `nodetool` without knowing the password.

> [!NOTE]
> Parts of this lesson are not verified on a running cluster. The tests of the `nodetool` role use one node, and its `auditd` rule is not tested. This lesson has not been run on three nodes. The [nodetool role docs](../../../roles/nodetool.md#changing-the-jmx-password) report that a later change of the JMX password needs no restart, measured on one node in the tests of the role. This course does not repeat that check. The output in this lesson is an example and does not come from a run of this course.

## What this lesson covers

- Why JMX needs a password
- A JMX password from the encrypted file, applied with a restart of one node at a time
- Why the `nodetool` alias of the `cassandra` role is turned off
- The `nodetool` role: a front door, tiers for operators, readers and the agent, a record for each call, completion and `tailcass`
- Who can read the JMX password, and what the tiers allow
- `auditd`, which is optional

## Before starting

The project from [Database logins](../database-logins/), with three nodes that show `UN` in `nodetool status`.

The checks in this lesson run on `cass-02`, as `ubuntu`, like those of lessons 9 and 10.

The collection must be the version named in [What is needed](../cloud.md#what-is-needed). Version 0.9.0 has no `nodetool` role.

## Files

| File | Purpose |
|---|---|
| [`inventory/group_vars/all/vault.yml.example`](inventory/group_vars/all/vault.yml.example) | Adds the JMX password |
| [`inventory/group_vars/cassandra.yml`](inventory/group_vars/cassandra.yml) | Adds the JMX settings, turns off the alias, turns on the front door, and names the people who may run `nodetool` |
| [`playbooks/cassandra.yml`](playbooks/cassandra.yml) | Adds the `nodetool` role, and waits for each node with the front door |

## Why JMX needs a password

`nodetool` talks to Cassandra over JMX, on port 7199. By default JMX listens only on the node itself and needs no password, so every user and every program on the server can run `nodetool`. That includes `nodetool drain`, `nodetool decommission` and `nodetool stopdaemon`, which stop client traffic, stop the Cassandra process, or remove the node from the cluster.

`cassandra_jmx_password` turns on a JMX password. From then on, `nodetool` and every other tool that connects to JMX need a user and that password. The password does not change where JMX listens: the `cassandra-env.sh` that the `cassandra` role writes keeps it on the node itself. The firewall rules of the course stay as they are.

The JMX login has nothing to do with the database logins of lesson 10. JMX reads its own password file, and its user is named `cassandra` by default. The database login `cassandra` stays disabled.

## Add the password

Open the encrypted file:

```bash
ansible-vault edit inventory/group_vars/all/vault.yml
```

Keep the seven lines that are there, and add one line at the end:

```yaml
vault_cassandra_jmx_password: "ReplaceWithALongRandomPassword8"
```

The whole file is in [`vault.yml.example`](inventory/group_vars/all/vault.yml.example). Save and close the editor. Use 32 letters and digits from a password manager, and store a copy there. The password must not hold a space: the `nodetool` role writes the user and the password to one line, separated by a space, and stops when either holds one.

## The settings

Add these lines to the end of `inventory/group_vars/cassandra.yml`:

```yaml
# A password for JMX, which nodetool uses. From now on nodetool needs a login.
cassandra_jmx_password: "{{ vault_cassandra_jmx_password }}"
# Only cassandra and root can read the JMX password file.
cassandra_jmx_password_file_mode: "0600"
# The nodetool alias of the cassandra role would pass the JMX login itself.
cassandra_bash_profile: false
# The nodetool front door, and the people who may run nodetool.
# Each user must exist on every node, or the role stops.
nodetool_wrapper_enabled: true
nodetool_operator_users:
  # The login user of the Ubuntu hosts of this course. Replace it with the
  # users who may run nodetool, for example rocky on Rocky Linux.
  - ubuntu
```

| Variable | Meaning |
|---|---|
| `cassandra_jmx_password` | Turns on the JMX password. The `cassandra` role writes it to the password file of Cassandra, `/etc/cassandra/jmxremote.password` |
| `cassandra_jmx_password_file_mode` | `0600`: only the `cassandra` user, the owner of the file, and `root` can read it. The default `0640` also lets the `cassandra` group read it |
| `cassandra_bash_profile` | `false` stops the `cassandra` role from writing the `nodetool` alias. See below |
| `nodetool_wrapper_enabled` | Turns on the front door of the `nodetool` role. It is off by default |
| `nodetool_operator_users` | People added to the `nodetool-operators` group. `ubuntu` is the login user of this course. Replace it with the users who may run `nodetool` |

The settings go in `group_vars` and not in a playbook, because several roles read them: `cassandra`, `nodetool`, and `cassandra_access` in `playbooks/database-logins.yml`.

### Why the alias is turned off

With `cassandra_bash_profile: true`, the default, and a JMX password, the `cassandra` role writes this line to `/etc/profile.d/cassandra.sh`:

```bash
alias nodetool='nodetool -u cassandra -pwf <the password file of Cassandra>'
```

The alias passes a JMX login. The operator, reader and agent tiers refuse a call that brings its own login, and only `cassandra` and `root` can read the password file. The alias also works only in an interactive shell, not in scripts, Ansible tasks or monitoring checks.

With `false`, the `cassandra` role leaves `/etc/profile.d/cassandra.sh` as it is. The file from lesson 5 stays, with the lines that add Cassandra to the path, and gets no alias: lesson 5 had no JMX password, so it wrote none. The `nodetool` role stops before any change when `cassandra_bash_profile` is `true`, or when `/etc/profile.d/cassandra.sh` holds an alias.

## The nodetool role

The [`nodetool` role](../../../roles/nodetool.md) lets people and the AxonOps agent run `nodetool` without knowing the JMX password. `ubuntu` runs `nodetool status` with no `-u` and no `-pw`.

| Item | Path |
|---|---|
| The front door | `/usr/local/bin/nodetool`, `root:root`, mode `0755` |
| The gatekeepers, one for each tier | `/usr/local/libexec/nodetool`: `operator`, `reader`, `agent` and `direct` |
| The `sudo` rules for the gatekeepers | `/etc/sudoers.d/nodetool` |
| The groups | `nodetool-operators`, with the users in `nodetool_operator_users`, and `nodetool-readers`, empty in this course |
| Bash completion | `/etc/bash_completion.d/nodetool` |
| The `tailcass` alias | `/etc/profile.d/nodetool.sh` |

The front door holds no password. It picks a tier for the caller:

| Caller | Tier |
|---|---|
| `root` and `cassandra` | direct |
| Members of `nodetool-operators` | operator: every command but `sjk` |
| Members of `nodetool-readers` | reader: only commands that look at the node, such as `status`, `info` and `tpstats` |
| `axonops`, the user of the AxonOps agents | agent: the short list of commands that the agents run |
| Everyone else | refused |

For the operator, reader and agent tiers, the front door first refuses the options that give a JMX login, such as `-u` and `-pw`, because `sudo` writes the whole command line to the system log. Then it runs the gatekeeper of the tier as `cassandra` through `sudo`. The `sudo` rules allow only the gatekeepers. For each call, the gatekeeper:

1. checks the arguments, and refuses the options that set the JMX host, port or login;
2. checks the command against the list of the tier;
3. checks that the program on the JMX port belongs to `cassandra`;
4. writes a record to the system log, and does not run the call when it cannot (`nodetool_require_log`, on by default);
5. runs the real `nodetool`, `/opt/cassandra/bin/nodetool`, with `-u cassandra -pwf /etc/cassandra/jmxremote.password`.

For `root`, the direct tier first becomes `cassandra`, so nothing that `nodetool` loads runs as `root`.

`-pwf` names a file, so the password never shows on a command line or in `ps`. `ubuntu` does not read the password file: only `cassandra` and `root` can, so anyone with `sudo` can.

The front door runs when `/usr/local/bin` comes before `/opt/cassandra/bin` in the path. The `cassandra` role adds its folder at the end, so `nodetool` in a login shell finds the front door.

`tailcass` is a short name for `tail -100f /var/log/cassandra/system.log`. `bash` completion fills in the commands of `nodetool` with the Tab key. It offers every command, also those that the tier of the caller may not run: the gatekeeper refuses those when they run.

The front door refuses some calls in every tier, for example arguments that start with `@`, options before the command, and `--ssl` for JMX over TLS. For those, the real `nodetool` stays at `/opt/cassandra/bin/nodetool`, and `sudo -u cassandra /opt/cassandra/bin/nodetool -u cassandra -pwf /etc/cassandra/jmxremote.password status` runs it with the login. See [Limitations](../../../roles/nodetool.md#limitations) of the `nodetool` role.

`axonops` is the user of the AxonOps agents, which come in lesson 13. The `cassandra` role creates that user on every run, also before any agent is installed, so the `nodetool` role already writes the `sudo` rule for it in this lesson.

### What the tiers allow

An operator can run any `nodetool` command but `sjk`, including `drain`, `decommission` and `stopdaemon`. Advice of the role: add to `nodetool_operator_users` only people who may do all of that. People who only need to look at the cluster go in `nodetool_reader_users`, and get the `nodetool-readers` group. `nodetool_operator_allow_all: false` limits operators to the list in `nodetool_operator_commands`.

While Cassandra restarts, another local user can listen on the JMX port before Cassandra does and catch the login of a `nodetool` call in that moment. The check of the program on the JMX port makes the moment shorter but does not close it. See [nodetool security](../../../roles/nodetool-security.md).

The records are a log, not a control. Any local user can write a line with the tag `nodetool`. Only the records of the `cassandra` and `root` users come from a gatekeeper, and the commands below read only those. See [Where the records go](../../../roles/nodetool.md#where-the-records-go).

### Why a front door and tiers (opinion)

The front door, the tiers, the records and turning off the alias are choices of the role, not Cassandra requirements. Cassandra itself only needs the JMX login on each call, which `-u` with `-pw` or `-pwf` gives.

Why (opinion of the role): the password stays with the `cassandra` user, the same `nodetool` works in scripts and checks, each person gets only the commands of their tier, and each call leaves a record. The full list is in [Opinions](../../../roles/nodetool.md#opinions) of the `nodetool` role documentation.

### auditd (optional)

`auditd` is the audit service of Linux. With `nodetool_auditd_enabled: true`, the role installs it and adds a rule that records each run of the real `nodetool`, also the runs that do not go through the front door. `sudo ausearch -k nodetool` lists them.

`auditd` needs a virtual or physical machine. It does not run in a container. This lesson leaves it off, which is the default of the role (opinion of the role: it installs a package and does not work in containers). To turn it on, add `nodetool_auditd_enabled: true` to `inventory/group_vars/cassandra.yml` and run the playbook again. After a Cassandra upgrade, run the playbook again too: the rule holds the real path of `nodetool`, which changes with the version.

## The playbook

Change `playbooks/cassandra.yml` in two places. Add the `nodetool` role after the `cassandra` role:

```yaml
  roles:
    - role: axonops.axonops.java
    - role: axonops.axonops.cassandra
    - role: axonops.axonops.nodetool
```

The task that waits for each node now runs the front door. `/opt/cassandra/bin/nodetool` has no JMX login, and would fail once the password is on:

```yaml
    # The front door of the nodetool role adds the JMX login.
    - name: Wait until this node has joined the cluster
      when: not ansible_check_mode
      ansible.builtin.command: /usr/local/bin/nodetool status
```

The whole file is in [`playbooks/cassandra.yml`](playbooks/cassandra.yml).

- The task uses the full path of the front door. A bare `nodetool` depends on the path of the task. The full path works on every distribution.
- The task runs as `root`, so it uses the direct tier. Each try writes a record with `caller=root` and `tier=direct`.
- `playbooks/database-logins.yml` does not change. From now on the `cassandra_access` role finds the front door on each node and runs `nodetool` through it, so it writes no JMX login file. When a call through the front door fails, the role stops. It does not go back to running `/opt/cassandra/bin/nodetool` as `root`.

## Run it

```bash
ansible-playbook playbooks/cassandra.yml
```

`serial: 1` from lesson 9 does the work one node at a time. On `cass-01`, the `cassandra` role writes the password file and the new JMX settings, and the `nodetool` role installs its files. Then the handler restarts Cassandra: turning on the JMX password needs a restart. The playbook waits until `cass-01` is `UN` again, through the front door, and then goes on with `cass-02` and `cass-03`.

`FAILED - RETRYING: [cass-01]: Wait until this node has joined the cluster` is normal during the restart. The recap shows `failed=0`.

> [!WARNING]
> This playbook restarts each node. Before running it on a cluster in use, check that `nodetool status` shows `UN` for every node.

## Check that it works

### Log in again

A new member of a group gets the group at the next login. A shell keeps the groups it started with, so the SSH session that was open during the run does not have `nodetool-operators` yet. Log out of `cass-02`, and in again:

```bash
ssh ubuntu@192.0.2.22
id
```

`id` lists `nodetool-operators` among the groups.

### nodetool works for an operator

```bash
nodetool status
```

All three nodes show `UN`, without `-u` or a password. `type nodetool` shows that the command is `/usr/local/bin/nodetool`.

### Others are refused

```bash
sudo -u nobody nodetool status
```

The user `nobody` has no tier, so the call is expected to be refused. An example of the output, not from a run of this course:

```text
nodetool: nobody is not in the nodetool-operators or nodetool-readers group. A user added to a group must log in again.
```

The real `nodetool` without a login is refused by JMX:

```bash
sudo -u cassandra /opt/cassandra/bin/nodetool status
```

An example of the output, not from a run of this course:

```text
nodetool: Failed to connect to '127.0.0.1:7199' - SecurityException: 'Authentication failed! Credentials required'.
```

The command runs as `cassandra`, because the settings in the `conf` folder of Cassandra are for the `cassandra` group only. As `ubuntu`, the call can fail on those files first, before it reaches JMX.

`ubuntu` cannot read the password file:

```bash
cat /etc/cassandra/jmxremote.password
```

It prints `Permission denied`.

### No password in ps

Start a command that runs for a few seconds, and list the processes while it runs:

```bash
nodetool repair --full system_auth > /dev/null &
sleep 3
ps -eo user,args | grep -i '[n]odetool'
wait
```

The lines show `-u cassandra -pwf /etc/cassandra/jmxremote.password`: the name of the file, not the password. The Java process runs as `cassandra`. An example of a line, shortened, not from a run of this course:

```text
cassandra java ... org.apache.cassandra.tools.NodeTool -h 127.0.0.1 -p 7199 -u cassandra -pwf /etc/cassandra/jmxremote.password repair --full system_auth
```

`-p 7199` is the JMX port, not a password. The shell also prints lines about the background job, such as `[1] 12345` and `Done`, which can be ignored. The repair of `system_auth` takes a few seconds. If `ps` prints nothing, the repair finished before it. Run the four lines again with `sleep 1`.

### A record for each call

```bash
sudo journalctl -t nodetool _UID="$(id -u cassandra)" _UID=0 -n 3 -o cat
```

An example of a record, not from a run of this course:

```text
caller=ubuntu login=ubuntu tier=operator result=allowed reason=status argc=1 args="status"
```

With `rsyslog`, the same records are also in `/var/log/auth.log` on Ubuntu and Debian, and in `/var/log/secure` on Rocky Linux and Red Hat Enterprise Linux. Those files do not show which user wrote a line, so the command above reads the journal.

The calls of Ansible from the run show `caller=root` and `tier=direct`.

### Completion and tailcass

In the new shell, type `nodetool statusg` and press Tab. The line is expected to become `nodetool statusgossip`. Two presses of Tab after `nodetool ` list the commands.

Then:

```bash
alias tailcass
```

It prints `alias tailcass='tail -100f /var/log/cassandra/system.log'`. The alias changes no permissions. `/var/log/cassandra` belongs to the `cassandra` user and group, mode `0750`, so for `ubuntu` the command fails with `Permission denied`. In a root login shell it works:

```bash
sudo -i
tailcass
```

Ctrl-C stops it, and `exit` leaves the root shell.

## Run it again

Back on the control node:

```bash
ansible-playbook playbooks/cassandra.yml
```

The recap should show `changed=0` for each node, and no handler should restart Cassandra.

Then check that the playbook of lesson 10 still works with the JMX password:

```bash
ansible-playbook playbooks/database-logins.yml
```

The recap should show `changed=0` and `failed=0`. Its `nodetool` calls now go through the front door, so each writes a record with `tier=direct`.

## If something goes wrong

| Symptom | Cause |
|---|---|
| `nodetool: ubuntu is not in the nodetool-operators or nodetool-readers group` | The shell started before `ubuntu` joined the group. Log out and in again |
| `nodetool: ubuntu may not run ...` | The command is not in the list of the tier of `ubuntu`. The message names the list |
| `Authentication failed! Credentials required` from `nodetool` in a login shell | `nodetool` is not the front door. Check `type nodetool`, and that `/usr/local/bin` comes before `/opt/cassandra/bin` in `echo $PATH` |
| The run stops with `The nodetool wrapper needs cassandra_bash_profile: false` | `cassandra_bash_profile: false` is missing from `inventory/group_vars/cassandra.yml` |
| The run stops with `... still has the nodetool alias of the cassandra role in /etc/profile.d/cassandra.sh` | An earlier run wrote the alias. Remove only that line on the node, `sudo sed -i '/^[[:space:]]*alias nodetool=/d' /etc/profile.d/cassandra.sh`, then run again. The file also adds Cassandra to the path, so it stays |
| The run stops and names users of `nodetool_operator_users` | A name in `nodetool_operator_users` is not a user on that node |
| A node never becomes `UN` after the restart | Run `sudo journalctl -u cassandra` and read `/var/log/cassandra/system.log` on that node |
| `playbooks/database-logins.yml` stops with `It ran through the nodetool front door` | A call through the front door failed. The message gives the error. `sudo journalctl -t nodetool -n 5 -o cat` on that node shows the record of the call |

## Next

Next: [AxonOps Cloud account](../../existing-cluster/cloud-account/), then [Connect to AxonOps Cloud](../connect-to-cloud/).

Further reading: [`nodetool` role](../../../roles/nodetool.md), [nodetool security](../../../roles/nodetool-security.md), [`cassandra` role, JMX Authentication](../../../roles/cassandra.md#jmx-authentication)
