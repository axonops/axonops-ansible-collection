Course: [new cluster on AxonOps Cloud](../cloud.md)

# JMX and nodetool

Give JMX a password, apply it with a restart of one node at a time, and install the `nodetool` role so that people can still run `nodetool` without typing the password.

> [!NOTE]
> Parts of this lesson are not verified on a running cluster. The tests of the `nodetool` role use one node, and its `auditd` rule is not tested. This lesson has not been run on three nodes. The [nodetool role docs](../../../roles/nodetool.md#changing-the-jmx-password) report that a later change of the JMX password needs no restart, measured on one node in the tests of the role. This course does not repeat that check. The output in this lesson is an example and does not come from a run of this course.

## What this lesson covers

- Why JMX needs a password
- A JMX password from the encrypted file, applied with a restart of one node at a time
- Why the `nodetool` alias of the `cassandra` role is turned off
- The `nodetool` role: a group, a wrapper, a record for each call, completion and `tailcass`
- Who can read the JMX password
- `auditd`, which is optional

## Before starting

The project from [Database logins](../database-logins/), with three nodes that show `UN` in `nodetool status`.

The checks in this lesson run on `cass-02`, as `ubuntu`, like those of lessons 9 and 10.

The collection must be the version named in [What is needed](../cloud.md#what-is-needed). Version 0.9.0 has no `nodetool` role.

## Files

| File | Purpose |
|---|---|
| [`inventory/group_vars/all/vault.yml.example`](inventory/group_vars/all/vault.yml.example) | Adds the JMX password |
| [`inventory/group_vars/cassandra.yml`](inventory/group_vars/cassandra.yml) | Adds the JMX settings, turns off the alias, and names the people who may run `nodetool` |
| [`playbooks/cassandra.yml`](playbooks/cassandra.yml) | Adds the `nodetool` role, and waits for each node with the new `nodetool` |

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
# The nodetool alias of the cassandra role would bypass the nodetool wrapper.
cassandra_bash_profile: false
# People who may run nodetool. Each user must exist on every node.
nodetool_users:
  - ubuntu
```

| Variable | Meaning |
|---|---|
| `cassandra_jmx_password` | Turns on the JMX password. The `cassandra` role writes it to the password file of Cassandra, which only `root` and the `cassandra` user and group can read. The `nodetool` role reads the same variable |
| `cassandra_bash_profile` | `false` stops the `cassandra` role from writing `/etc/profile.d/cassandra.sh`. See below |
| `nodetool_users` | People added to the `nodetool` group. `ubuntu` is the login user of this course. Replace it with the users who may run `nodetool` |

The settings go in `group_vars` and not in a playbook, because several roles read `cassandra_jmx_password`: `cassandra`, `nodetool`, and `cassandra_access` in `playbooks/database-logins.yml`.

### Why the alias is turned off

With `cassandra_bash_profile: true`, the default, and a JMX password, the `cassandra` role writes this line to `/etc/profile.d/cassandra.sh`:

```bash
alias nodetool='nodetool -u cassandra -pwf <the password file of Cassandra>'
```

The alias passes a login, so the wrapper of the `nodetool` role adds none. Members of the `nodetool` group cannot read the password file of Cassandra, so their calls fail. The alias also works only in an interactive shell, not in scripts, Ansible tasks or monitoring checks.

With `false`, the `cassandra` role leaves `/etc/profile.d/cassandra.sh` as it is. The file from lesson 5 stays, with the lines that add Cassandra to the path, and gets no alias. The setting must be in place in the same run that adds the JMX password. An alias written by an earlier run stays in the file: the `nodetool` role then prints a warning, and does not change the file.

## The nodetool role

The [`nodetool` role](../../../roles/nodetool.md) gives people and services a group instead of a password. Members run `nodetool status` with no `-u` and no `-pw`.

| Item | Path |
|---|---|
| The `nodetool` group | Members: `cassandra`, `axonops` when it exists, and the users in `nodetool_users` |
| A copy of the JMX login, readable by the group | `/etc/nodetool/jmx.credentials`, `root:nodetool`, mode `0640` |
| The client settings of `nodetool` | `/etc/nodetool` |
| The wrapper | `/usr/local/bin/nodetool`, `root:nodetool`, mode `0750` |
| Bash completion | `/etc/bash_completion.d/nodetool` |
| The `tailcass` alias | `/etc/profile.d/nodetool.sh` |

For each call, the wrapper:

1. adds `-u cassandra -pwf /etc/nodetool/jmx.credentials`, unless the call gives a login of its own;
2. writes one record to the system log, with the user, the folder and the arguments;
3. runs the real `nodetool`, `/opt/cassandra/bin/nodetool`.

`-pwf` names a file, so the password never shows on a command line or in `ps`. Users outside the group cannot run the wrapper.

The wrapper runs when `/usr/local/bin` comes before `/opt/cassandra/bin` in the path. The `cassandra` role adds its folder at the end, so `nodetool` in a login shell finds the wrapper.

`tailcass` is a short name for `tail -100f /var/log/cassandra/system.log`. `bash` completion fills in the commands of `nodetool` with the Tab key.

`axonops` is the user of the AxonOps agents, which come in lesson 13. The `cassandra` role creates that user on every run, also before any agent is installed, so the `nodetool` role adds it to the group in this lesson already. The agents start later, with the group. A running program keeps the groups it started with: a program that runs as a user before the user joins a group needs a restart to get the group.

### Who can read the JMX password

Every member of the `nodetool` group can read the JMX password in `/etc/nodetool/jmx.credentials`. That is how the wrapper works, and it is a limit of this design. A member can run any `nodetool` command, including `drain`, `decommission` and `stopdaemon`. A member can also run the real `nodetool` with that file, and then the wrapper writes no record. Add only people who may do all of that.

The records are a log, not a control. A missing record does not prove that nobody ran `nodetool`, and the user names in a record come from the environment of the caller. See [What the records prove](../../../roles/nodetool.md#what-the-records-prove).

### Why a group and a wrapper (opinion)

The group, the wrapper, the records and turning off the alias are choices of the role, not Cassandra requirements. Cassandra itself only needs the JMX login on each call, which `-u` with `-pw` or `-pwf` gives.

Why (opinion of the role): the password stays off the command line, the same `nodetool` works in scripts and checks, and each call leaves a record. The wrapper runs `nodetool` even when the record fails, because `nodetool` must work during an incident. The full list is in [Opinions](../../../roles/nodetool.md#opinions) of the `nodetool` role documentation.

### auditd (optional)

`auditd` is the audit service of Linux. With `nodetool_auditd_enabled: true`, the role installs it and adds a rule that records each run of the real `nodetool`, also the runs that do not go through the wrapper. `sudo ausearch -k nodetool` lists them.

`auditd` needs a virtual or physical machine. It does not run in a container. This lesson leaves it off, which is the default of the role (opinion of the role: it installs a package and does not work in containers). To turn it on, add `nodetool_auditd_enabled: true` to `inventory/group_vars/cassandra.yml` and run the playbook again. After a Cassandra upgrade, run the playbook again too: the rule holds the real path of `nodetool`, which changes with the version.

## The playbook

Change `playbooks/cassandra.yml` in two places. Add the `nodetool` role after the `cassandra` role:

```yaml
  roles:
    - role: axonops.axonops.java
    - role: axonops.axonops.cassandra
    - role: axonops.axonops.nodetool
```

The task that waits for each node now runs the wrapper. `/opt/cassandra/bin/nodetool` has no JMX login, and would fail once the password is on:

```yaml
    # The wrapper of the nodetool role adds the JMX login.
    - name: Wait until this node has joined the cluster
      when: not ansible_check_mode
      ansible.builtin.command: /usr/local/bin/nodetool status
```

The whole file is in [`playbooks/cassandra.yml`](playbooks/cassandra.yml).

- The task uses the full path of the wrapper. A bare `nodetool` depends on the path of the task, and on Rocky Linux and Red Hat Enterprise Linux `sudo` does not search `/usr/local/bin`. The full path works on all of them.
- The task runs as root, which can run the wrapper without being in the group. Each try writes a record, with `user=root` and the login user of Ansible after `login=`.
- `playbooks/database-logins.yml` does not change. The `cassandra_access` role reads `cassandra_jmx_password` from `group_vars`, and passes the JMX login to `/opt/cassandra/bin/nodetool` itself, from a temporary file.

## Run it

```bash
ansible-playbook playbooks/cassandra.yml
```

`serial: 1` from lesson 9 does the work one node at a time. On `cass-01`, the `cassandra` role writes the password file and the new JMX settings, and the `nodetool` role installs its files. Then the handler restarts Cassandra: turning on the JMX password needs a restart. The playbook waits until `cass-01` is `UN` again, through the wrapper, and then goes on with `cass-02` and `cass-03`.

`FAILED - RETRYING: [cass-01]: Wait until this node has joined the cluster` is normal during the restart. The recap shows `failed=0`.

> [!WARNING]
> This playbook restarts each node. Before running it on a cluster in use, check that `nodetool status` shows `UN` for every node.

## Check that it works

### Log in again

A new member of a group gets the group at the next login. A shell keeps the groups it started with, so the SSH session that was open during the run does not have `nodetool` yet. Log out of `cass-02`, and in again:

```bash
ssh ubuntu@192.0.2.22
id
```

`id` lists `nodetool` among the groups.

### nodetool works for a member

```bash
nodetool status
```

All three nodes show `UN`, without `-u` or a password. `type nodetool` shows that the command is `/usr/local/bin/nodetool`.

### Others are refused

```bash
sudo -u nobody nodetool status
```

The user `nobody` is not in the group, so the call is expected to be refused. An example of the output, not from a run of this course:

```text
sudo: unable to execute /usr/local/bin/nodetool: Permission denied
```

The real `nodetool` without a login is refused by JMX:

```bash
sudo /opt/cassandra/bin/nodetool status
```

An example of the output, not from a run of this course:

```text
nodetool: Failed to connect to '127.0.0.1:7199' - SecurityException: 'Authentication failed! Credentials required'.
```

The command uses `sudo`, because the settings in the `conf` folder of Cassandra are for the `cassandra` group only. Without `sudo`, the call can fail on those files first, before it reaches JMX.

### No password in ps

Start a command that runs for a few seconds, and list the processes while it runs:

```bash
nodetool repair --full system_auth > /dev/null &
sleep 3
ps -eo user,args | grep -i '[n]odetool'
wait
```

The lines show `-u cassandra -pwf /etc/nodetool/jmx.credentials`: the name of the file, not the password. An example of a line, shortened, not from a run of this course:

```text
ubuntu   java ... org.apache.cassandra.tools.NodeTool -p 7199 -u cassandra -pwf /etc/nodetool/jmx.credentials repair --full system_auth
```

`-p 7199` is the JMX port, not a password. The shell also prints lines about the background job, such as `[1] 12345` and `Done`, which can be ignored. The repair of `system_auth` takes a few seconds. If `ps` prints nothing, the repair finished before it. Run the four lines again with `sleep 1`.

### A record for each call

```bash
sudo journalctl -t nodetool -n 3 -o cat
```

An example of a record, not from a run of this course:

```text
user=ubuntu login=ubuntu cwd=/home/ubuntu added_login=yes args=status
```

With `rsyslog`, the same records are also in `/var/log/auth.log` on Ubuntu and Debian, and in `/var/log/secure` on Rocky Linux and Red Hat Enterprise Linux:

```bash
sudo grep 'nodetool:' /var/log/auth.log | tail -n 3
```

`added_login=yes` means that the wrapper added the JMX login. The calls of Ansible from the run show `user=root`.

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

The recap should show `changed=0` and `failed=0`.

## If something goes wrong

| Symptom | Cause |
|---|---|
| `nodetool: Permission denied` for `ubuntu` | The shell started before `ubuntu` joined the group. Log out and in again |
| `Authentication failed! Credentials required` from `nodetool` in a login shell | `nodetool` is not the wrapper. Check `type nodetool`, and that `/usr/local/bin` comes before `/opt/cassandra/bin` in `echo $PATH` |
| `nodetool` in a login shell fails, and the run printed `WARNING: /etc/profile.d/cassandra.sh has alias nodetool=` | An earlier run wrote the alias. Remove the `alias nodetool=` line from `/etc/profile.d/cassandra.sh` on each node by hand, then log in again |
| `These users in nodetool_users do not exist on cass-01: ...` | A name in `nodetool_users` is not a user on that node |
| `nodetool_jmx_password must not contain whitespace.` | The JMX password holds a space |
| A node never becomes `UN` after the restart | Run `sudo journalctl -u cassandra` and read `/var/log/cassandra/system.log` on that node |
| `sudo nodetool` reports `command not found` on Rocky Linux | `sudo` there does not search `/usr/local/bin`. Use `sudo /usr/local/bin/nodetool` |
| `nodetool version failed on ...` from `playbooks/database-logins.yml` | The JMX settings in `group_vars` differ from the password file on the node. Run `playbooks/cassandra.yml` first |

## Next

The next lessons of this course are not written yet. Go back to the [course page](../cloud.md).

Further reading: [`nodetool` role](../../../roles/nodetool.md), [`cassandra` role, JMX Authentication](../../../roles/cassandra.md#jmx-authentication)
