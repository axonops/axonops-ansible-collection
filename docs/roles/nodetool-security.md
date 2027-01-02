# nodetool role: security model and known limits

This page explains what the front door of the [nodetool role](nodetool.md) protects, how, and what it cannot
protect. For the owner and mode of the Cassandra files, see [Cassandra file ownership](cassandra-file-ownership.md).

## The problem

With `cassandra_jmx_password` set, every JMX client, `nodetool` included, needs the JMX user and password. Anyone who
can read the password can use any JMX client against Cassandra and run any operation, whatever list of commands a
wrapper allows. So the password must stay with the `cassandra` user, and the people and services that need
`nodetool` must get it without the password.

## How the front door works

1. `/usr/local/bin/nodetool` (`nodetool_wrapper_path`) is the front door. It runs as the caller, holds no secrets,
   and picks a tier. For every tier but the direct one, it first refuses the JMX login options (`-u`, `-pw`, `-pwf`
   and their long forms), because `sudo` logs the whole command line:
   - `root` and the `cassandra` user go to the direct tier.
   - Members of `nodetool_operator_group` go to the operator tier.
   - Members of `nodetool_reader_group` go to the reader tier.
   - The users in `nodetool_agent_users` go to the agent tier.
   - Everyone else is refused.
2. For the operator, reader and agent tiers, the front door runs the gatekeeper of the tier through `sudo` as the
   `cassandra` user. The sudo rule allows only those gatekeepers.
3. Each gatekeeper, for each call:
   - checks the arguments: printable characters from a small set only, no `-D` options, no arguments that start
     with `@`, at most 2000 characters, and no option that sets the JMX host, port or login, reads SSL settings from
     a file, or makes Cassandra run a program;
   - checks the command against the list of its tier (`nodetool_operator_commands`, `nodetool_reader_commands`,
     `nodetool_agent_commands`; with `nodetool_operator_allow_all: true`, operators may run every command). `sjk` is
     refused in every tier;
   - checks with `ss` that the program listening on the JMX port belongs to the `cassandra` user;
   - takes a slot, so that only `nodetool_max_concurrent` calls run at the same time (`nodetool_agent_max_concurrent`
     for the agent);
   - writes a record to the system log;
   - runs the real `nodetool` with a clean environment, the JMX login from the password file of the cassandra role,
     and the JMX host of this node only.
4. The direct tier does the same checks, except the command list. For `root`, it first becomes the `cassandra` user
   in a session of its own (`setsid` and `setpriv`), so nothing that `nodetool` loads runs as `root`.

## The files the front door runs must belong to root

The gatekeepers run `bin/nodetool` and the scripts and files it loads from the Cassandra install: `cassandra.in.sh`,
`cassandra-env.sh` on 3.11 and 4.1, the `jvm*-clients.options` files on 4.1 and 5.0, and the configuration folder,
which comes first on the class path. The owner of a file can always change it. So before it installs anything, the
role checks that `root` owns:

- the install folder, `bin`, `lib` and the folders and files in them;
- the Java folder (`nodetool_java_home`), when it is set;
- the `conf` folder, its subfolders, and the files in it that the tools run or load (`*.sh`, `*.options`, `*.xml`,
  `*.yaml`, `*.properties`).

It also checks that their group and other users cannot write them. The JMX password file, the JMX access file and
the keystores in `conf` may belong to `cassandra`.

If a check fails, the role stops with a list of the files and their owners:

```text
The nodetool wrapper would run files that anyone other than root can change.
These files of Cassandra do not belong to root: /opt/apache-cassandra-5.0.9/bin/nodetool (cassandra).
With a tar install, the cassandra role gives the program files to cassandra_binary_owner, which must stay root.
The role does not change these permissions. Fix them, or set nodetool_wrapper_enabled: false.
```

The role does not change these files itself. The cassandra role sets them: the program files come from the tar file
as `cassandra_binary_owner` (default `root`), and the config files are `root:cassandra 0640`.

## The playbooks

The `rolling_restart`, `upgrade_agents` and `inspect_cluster` playbooks call the front door when it is installed and
only `root` can change it, its direct gatekeeper and every folder above them. Otherwise they run `nodetool` as the user that runs Cassandra, never as
`root`. See [Connecting an Existing Cassandra Cluster](../existing-clusters.md).

## Known limits

### The JMX restart race

While Cassandra restarts, its JMX port is free for a moment. A local user can bind `127.0.0.1:<JMX port>` before
Cassandra does. A `nodetool` call in that window, about a second, sends the JMX login to that listener.

The gatekeeper checks the owner of the listener before each call. This makes the window much smaller, but it cannot
close it: the listener can change between the check and the connection. The fix is JMX over TLS with a truststore
that pins the certificate of Cassandra, so that `nodetool` only talks to the real Cassandra. This is tracked in #338.

To lower the risk until then:

- do not run `nodetool` in a loop while Cassandra restarts;
- limit who can log in to the Cassandra nodes;
- change the JMX password after a restart if an untrusted local user may have been on the node.

### Operators can run every command

With `nodetool_operator_allow_all: true` (the default), operators may run every command except `sjk`, including
`import`, `refresh` and `stopdaemon`. Operators need these commands for their work. Set
`nodetool_operator_allow_all: false` and `nodetool_operator_commands` to limit them.

### The records in the system log

- Any local user can write a line with the tag `nodetool` to the system log. Only records with the user id of
  `cassandra` or `root` (`_UID` in the journal) come from a gatekeeper. With `nodetool_auditd_enabled: true`, auditd
  also records each run of the front door, the gatekeepers and the real `nodetool` (key `nodetool`), and each change
  to them (key `nodetool_changes`).
- journald can drop records when a burst of messages goes over its rate limit. With `nodetool_require_log: true`
  (the default), a gatekeeper does not run the command if it cannot write the record, but it cannot tell when
  journald drops the record later.
- In the sudo tiers, `caller=` and `login=` come from `SUDO_USER`, which `sudo` sets. In the direct tier, `caller=`
  is `root` or `cassandra`, and `login=` is `SUDO_USER` when `root` came through `sudo`. `root` can set that value to
  anything, so for `root` the reliable records are those of `sudo` and auditd.

### Passwords typed on the command line

The front door refuses `-pw` and the other login options before `sudo`, so a typed password does not reach the log
of `sudo` or a record of a gatekeeper. It is still on the command line of the front door for a moment:

- with `nodetool_auditd_enabled: true`, auditd records that run of the front door with its arguments;
- the shell history of the caller keeps what they typed.

Nobody needs to type the JMX password: the gatekeeper adds the login. A password that was typed should be changed.

### Callers with their own login

In the direct tier, `root` or `cassandra` can give their own JMX login (`-u`, `-pw`, `-pwf`). The gatekeeper then
adds nothing and checks nothing: not the arguments and not the owner of the JMX listener. The login is the caller's
own, and both users can read the JMX password file anyway. The run still drops from `root` to `cassandra`. For the
other tiers, the front door refuses a login before `sudo`.
