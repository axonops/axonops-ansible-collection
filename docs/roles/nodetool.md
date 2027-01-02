# nodetool Role

## Overview

The `nodetool` role gives people and the AxonOps agent `nodetool` on Cassandra nodes with JMX authentication, without
giving them the JMX password.

With `cassandra_jmx_password` set, `nodetool` needs the JMX user and password. Anyone who can read the password can
use any JMX client and run any JMX operation. So the role keeps the password with the `cassandra` user and installs:

- a front door at `/usr/local/bin/nodetool`, which picks a tier for the caller;
- one gatekeeper for each tier, which checks the call and runs the real `nodetool` as `cassandra` with the JMX login;
- `sudo` rules that let each tier start only its own gatekeeper, as `cassandra`.

The tiers:

| Tier | Who | Commands |
|------|-----|----------|
| `direct` | `root` and the `cassandra` user | Every command except `sjk` |
| `operator` | Members of `nodetool_operator_group` (`nodetool-operators`) | Every command except `sjk` with `nodetool_operator_allow_all: true` (default). Otherwise `nodetool_operator_commands` and the reader commands |
| `reader` | Members of `nodetool_reader_group` (`nodetool-readers`) | `nodetool_reader_commands`, or the whole read-only set when that list is empty |
| `agent` | The users in `nodetool_agent_users` (`axonops`) | `nodetool_agent_commands` |

Everyone else is refused. Each call writes one record to the system log.

The front door, the gatekeepers and the `sudo` rules are off by default (`nodetool_wrapper_enabled: false`). With the
defaults, the role installs only the bash completion and the `tailcass` alias.

How the front door protects the password, and what it cannot protect, is in [nodetool security](nodetool-security.md).
Why the Cassandra files must belong to `root` is in [Cassandra file ownership](cassandra-file-ownership.md).

## Requirements

- Ansible 2.15 or higher.
- Cassandra installed from the tar archive, for example with the [cassandra](cassandra.md) role. The role needs
  `<nodetool_cassandra_home>/bin/nodetool` and fails before any change when it is missing. Package installs
  (`/usr/bin/nodetool`, `/etc/cassandra`) are not supported.
- With `nodetool_wrapper_enabled: true`:
  - the `cassandra` user (`nodetool_cassandra_user`) must exist;
  - `sudo` and `visudo` must be installed, and `/etc/sudoers` must have an `includedir` line for `/etc/sudoers.d`;
  - `root` must own the Cassandra program and config files, and nobody else may be able to write them (see
    [Checks before any change](#checks-before-any-change));
  - `cassandra_bash_profile: false` for the cassandra role, and no `alias nodetool=` line in
    `/etc/profile.d/cassandra.sh`. Remove only that line: the file also adds Cassandra to the `PATH`;
  - `cassandra_jmx_password` set for the cassandra role. Without a JMX password the role still installs the front
    door, and prints a warning: anyone on the host can then reach JMX with any client.
- The role installs `iproute2` (`iproute` on Rocky Linux and RHEL) and `util-linux` for the gatekeepers, and then
  checks that `ss`, `setpriv`, `setsid`, `flock`, `logger`, `timeout`, `runuser`, `env` and `awk` are found.
- Syslog or the systemd journal for the records.
- No other role is needed. The role reads the variables of the cassandra role when they are set
  (`cassandra_install_root`, `cassandra_log_dir`, `cassandra_jmx_user`, `cassandra_jmx_password_file`,
  `cassandra_jmx_port`, `cassandra_bash_profile`, `cassandra_jmx_password`).
- Supported platforms: Rocky Linux / RHEL 9 and 10, Ubuntu 22.04 / 24.04 / 26.04, Debian 12 / 13.

## Quick start

```yaml
- name: Cassandra with JMX authentication and the nodetool front door
  hosts: cassandra
  become: true
  vars:
    # vault_* variables come from an ansible-vault encrypted vars file.
    cassandra_jmx_password: "{{ vault_cassandra_jmx_password }}"
    # Only root and cassandra can read the JMX password. The gatekeepers run as cassandra.
    cassandra_jmx_password_file_mode: "0600"
    # The alias of the cassandra role adds a JMX login to each call. The nodetool role stops when it exists.
    cassandra_bash_profile: false
  roles:
    - axonops.axonops.java
    - axonops.axonops.cassandra
    - role: axonops.axonops.nodetool
      vars:
        nodetool_wrapper_enabled: true
        # Each user must exist on every node.
        nodetool_operator_users:
          - dba1
        nodetool_reader_users:
          - support1
```

After their next login, `dba1` and `support1` run `nodetool` with no `-u` and no `-pw`:

```sh
nodetool status          # support1 and dba1
nodetool repair -pr ks1  # dba1 only
sudo nodetool status     # root, through the direct tier
```

A refused call prints the reason on stderr, for example:

```text
nodetool: support1 may not run repair (nodetool_reader_commands)
```

## What the role installs

With `nodetool_wrapper_enabled: true`:

| Item | Path | Owner, group and mode |
|------|------|-----------------------|
| Front door | `nodetool_wrapper_path` (`/usr/local/bin/nodetool`) | `root:root` `0755` |
| Link to the front door | `nodetool_usr_bin_link` (`/usr/bin/nodetool`) | link |
| Folder of the gatekeepers | `nodetool_libexec_dir` (`/usr/local/libexec/nodetool`) | `root:root` `0755` |
| Gatekeepers | `agent`, `reader`, `operator` and `direct` in `nodetool_libexec_dir` | `root:root` `0755` |
| `sudo` rules | `nodetool_sudoers_file` (`/etc/sudoers.d/nodetool`) | `root:root` `0440`, checked with `visudo -c` |
| Slot folder | `nodetool_slots_dir` (`/run/nodetool`) | `cassandra:<group of cassandra>` `0700` |
| tmpfiles entry of the slot folder | `/etc/tmpfiles.d/nodetool.conf` | `root:root` `0644` |
| Reader and operator groups | `nodetool_reader_group`, `nodetool_operator_group` | Members: `nodetool_reader_users`, `nodetool_operator_users` |

With the defaults, and with the wrapper on or off:

| Item | Path | Owner, group and mode | Variable |
|------|------|-----------------------|----------|
| Bash completion | `/etc/bash_completion.d/nodetool` | `root:root` `0644` | `nodetool_completion_enabled` |
| Profile with the `tailcass` alias | `/etc/profile.d/nodetool.sh` | `root:root` `0644` | `nodetool_tailcass_enabled`, `nodetool_completion_keyspaces` |
| auditd rules (optional) | `/etc/audit/rules.d/60-nodetool.rules` | `root:root` `0640` | `nodetool_auditd_enabled` |

The front door, the gatekeepers, the `sudo` rules and the tmpfiles entry carry the marker
`nodetool front door (axonops.axonops.nodetool)`. With `nodetool_wrapper_enabled: false`, the role removes the files
that carry the marker, the link when it points to the front door, the folder of the gatekeepers and the slot folder.
It removes the `sudo` rules first. A file of the same name without the marker stays. The reader and operator groups
stay.

The role does not write a JMX password file of its own. The gatekeepers read the password file of the cassandra role
(`nodetool_jmx_password_file`) as `cassandra`.

### Groups and users

- The role creates `nodetool_reader_group` and `nodetool_operator_group`. The two names must differ.
- Each user in `nodetool_reader_users` and `nodetool_operator_users` must exist. Otherwise the role fails before it
  changes anything, and the message names the users.
- The role adds users with `append: true` and never creates a home folder. It never removes a user from a group.
- The agent tier is given by user name, not by group. Users in `nodetool_agent_users` that do not exist are skipped
  and listed, and get no `sudo` rule.
- A member of both groups gets the operator tier.

A new member of a group gets access at the next login. A running process keeps the groups it started with.

### Checks before any change

All checks run before the role changes anything. Nothing in them changes the host.

- The settings: full paths without spaces, plain user, group and tag names, whole numbers for the port and the
  concurrency values, and a `nodetool_sudoers_file` in `/etc/sudoers.d` without a dot in its name (`sudo` skips files
  with a dot).
- `nodetool_jmx_host` must be a loopback address or an address of the host.
- The command lists: names of lower case letters, `_` and `-`; no `sjk`; `nodetool_agent_commands` and
  `nodetool_reader_commands` hold read-only commands only (the set in `vars/main.yml`).
- `nodetool_wrapper_path` and `nodetool_usr_bin_link` must not be the real `nodetool` or each other.
- With the wrapper on:
  - the alias of the cassandra role is refused, as above;
  - the folders that hold the front door, the gatekeepers, the `sudo` rules and the tmpfiles entry, and the front
    door itself, must belong to `root` and must not be writable by their group or by others;
  - the Cassandra install folder, `bin`, `lib` and `conf`, and `bin` and `lib` of `nodetool_java_home` when it is set,
    must not be writable by their group or by others;
  - `root` must own the install folder, every file in `bin` and `lib`, and in `conf` the folders and the `*.sh`,
    `*.options`, `*.xml`, `*.yaml` and `*.properties` files. The JMX password file, the JMX access file and the
    keystores in `conf` may belong to `cassandra`;
  - the JMX password file must have a line for `nodetool_jmx_user`.

When a file check fails, the role lists the files and their owners:

```text
The nodetool wrapper would run files that anyone other than root can change.
These files of Cassandra do not belong to root: /opt/apache-cassandra-5.0.9/bin/nodetool (cassandra).
With a tar install, the cassandra role gives the program files to cassandra_binary_owner, which must stay root.
The role does not change these permissions. Fix them, or set nodetool_wrapper_enabled: false.
```

The role only prints a warning, and goes on, when the JMX password file does not exist, or when its group or others
can read it. In the second case it suggests `cassandra_jmx_password_file_mode: "0600"`.

After the install, the role starts the agent gatekeeper once through `sudo` for each agent user
(`--nodetool-selftest`). It fails when `sudo` asks for a password, needs a terminal or is refused by policy, when the
gatekeeper cannot read the password file, or when it cannot write its record and `nodetool_require_log` is `true`.

### What each call does

The front door runs as the caller and holds no secrets. `root` and `cassandra` go to the direct tier. Everyone else
goes through `sudo -n -u cassandra` to the gatekeeper of their tier. Before it calls `sudo`, the front door refuses
the login options `-u`, `-pw`, `-pwf`, `--username`, `--password` and `--password-file`, also with the value attached:
`sudo` writes the whole command line to the system log, so a typed password would end up there. The gatekeeper:

1. refuses arguments with characters other than letters, digits and `. _ , : = / + -`, arguments that start with `@`,
   `-D` options, and arguments longer than 2000 characters in total;
2. refuses the options that set the JMX host, port or login (`-h`, `-p`, `-u`, `-pw`, `-pwf` and the long forms, also
   abbreviated or grouped), `--ssl` and `--archive-command`. Readers and the agent may not use `--clear-history`.
   A short option with `h`, `p` or `u` in it is allowed only with the command that has it, for example `-pr` and
   `-hosts` with `repair` and `-hf` with `getsstables`: the `bin/nodetool` script reads `-p` and `--port` from any
   position, so no other short option may carry one;
3. checks the command against the list of the tier. `sjk` is refused in every tier. Readers and the agent may run
   `repair_admin` only as `repair_admin list`, `repair_admin summarize-pending` or `repair_admin summarize-repaired`:
   `cancel` and `cleanup` change state (`_nodetool_read_only_subcommands` in `vars/main.yml`);
4. checks with `ss` that the program on the JMX port belongs to `cassandra`;
5. takes a slot. Readers, operators and the agent each have their own slots: `nodetool_max_concurrent` for readers,
   the same number for operators, and `nodetool_agent_max_concurrent` for the agent. A call waits up to
   `nodetool_max_concurrent_wait` seconds. A slot file that the gatekeeper cannot open stops the call at once, with an
   error that names the file;
6. writes the record;
7. runs the real `nodetool` with a clean environment, `-h <nodetool_jmx_host> -p <nodetool_jmx_port>`, and
   `-u <nodetool_jmx_user> -pwf <nodetool_jmx_password_file>` when the password file is readable.

For `root`, the direct tier first becomes `cassandra` in a session of its own, so nothing that `nodetool` loads runs
as `root`. In the direct tier, `root` and `cassandra` may give their own login with `-u`, `-pw` or `-pwf`. The
gatekeeper then adds nothing and checks nothing else. For the other tiers, the front door refuses any login before
`sudo`.

### PATH and sudo

`nodetool` finds the front door when `/usr/local/bin` comes before the Cassandra `bin` folder in `PATH`. This is true
for login shells on the supported distributions. The cassandra role adds its `bin` folder at the end of `PATH`.

On Rocky Linux and RHEL 9 and 10, `secure_path` in `/etc/sudoers` does not hold `/usr/local/bin`. The link
`nodetool_usr_bin_link` (`/usr/bin/nodetool`) makes `sudo nodetool` reach the front door there too. When another file
is at that path, the role leaves it alone and prints a warning. Set `nodetool_usr_bin_link: ""` for no link.

In an Ansible task, use the full path of the front door:

```yaml
- name: Read the ring
  ansible.builtin.command: "{{ nodetool_wrapper_path }} status"
  become: true
  changed_when: false
```

The playbooks of the collection find the front door by themselves. See
[nodetool security](nodetool-security.md#the-playbooks).

### Bash completion

With `nodetool_completion_enabled: true` (default), the role installs `bash-completion` and the completion script of
Apache Cassandra (`debian/nodetool-completion`, tag `cassandra-5.0.9`). The changes to the script are listed at its
top.

The completion is for the command name `nodetool`, so it also works with the front door. It offers every command to
everyone, also the commands that the tier of that person may not run: the gatekeeper refuses those when they run, and
the list shows what exists. Completing `removenode` runs `nodetool status`, so it writes a record.

Keyspace and table completion runs `cqlsh`, which can be slow or ask for a login. It runs only with
`NODETOOL_COMPLETE_KEYSPACES=1`. `nodetool_completion_keyspaces: true` sets this variable in
`/etc/profile.d/nodetool.sh`.

### tailcass

With `nodetool_tailcass_enabled: true` (default), `/etc/profile.d/nodetool.sh` holds
`alias tailcass='tail -100f <nodetool_cassandra_log_dir>/system.log'`. It changes no permissions, so reading the log
still needs access to the log folder.

Login shells read `/etc/profile.d`. On Debian and Ubuntu, interactive shells that are not login shells do not read
it, so the alias is missing there.

### auditd (optional)

With `nodetool_auditd_enabled: true`, the role installs `audit` (`auditd` on Debian and Ubuntu), starts `auditd`,
writes `/etc/audit/rules.d/60-nodetool.rules` and loads it with `augenrules --load`. The keys:

| Key | Records |
|-----|---------|
| `nodetool` | Each run of the real `nodetool`, and with the wrapper on, of the front door and the gatekeepers |
| `nodetool_changes` | Changes to the front door, the gatekeepers, the `sudo` rules, the link, the profile, the completion and the JMX password file |
| `nodetool_secret_reads` | Reads of the JMX password file by anyone other than `cassandra`, and by logged-in people whatever user they became |

```sh
sudo ausearch -k nodetool
```

- The rule on `nodetool` holds its real path, because `/opt/cassandra` is a link to the folder of the installed
  version. Run the role again after a Cassandra upgrade.
- The file is named `60-nodetool.rules`, so it loads before a `99-finalize.rules` that locks the rules with `-e 2`.
  When the rules are locked already, the role prints a warning: the new rules take effect at the next reboot.
- The role removes `/etc/audit/rules.d/nodetool.rules`, the file name of earlier versions.
- `auditd` is never restarted. On RHEL its unit refuses a manual stop.
- In a container (`nodetool_running_in_container`, from `nodetool_container_virt_types`), the role writes the rules
  but does not start `auditd` and does not load them: a container shares the kernel of the host.

## Where the records go

Each call through a gatekeeper writes one record with the facility `nodetool_log_facility` (`authpriv`) and the tag
`nodetool_log_tag` (`nodetool`):

```text
caller=dba1 login=dba1 tier=operator result=allowed reason=repair argc=3 args="repair -pr ks1"
caller=support1 login=support1 tier=reader result=refused reason=support1_may_not_run_repair_(nodetool_reader_commands) argc=2 args="repair ks1"
```

- `result` is `allowed`, `refused` or `selftest`. For an allowed call, `reason` is the command, or `own_login` when
  `root` or `cassandra` gave their own login.
- In the direct tier, a password after `-pw`, `--password` or a shortened `--password`, such as `--pass`, shows as
  `****`. In the other tiers, the front door refuses these options before `sudo`, so the call writes no record.
  Characters that are not printable, and `"`, show as `?`, so an argument cannot start a second record.
- With `nodetool_require_log: true` (default), a call whose record cannot be written does not run. With `false`, the
  gatekeeper prints a warning and runs the call.

| Place | Distributions |
|-------|---------------|
| `/var/log/auth.log` | Debian and Ubuntu, with `rsyslog` |
| `/var/log/secure` | Rocky Linux and RHEL, with `rsyslog` |
| `journalctl -t nodetool` | All, with the systemd journal |

Any local user can write a line with the tag `nodetool`. Only records with the user id of `cassandra` or `root` come
from a gatekeeper:

```sh
sudo journalctl -t nodetool _UID="$(id -u cassandra)" _UID=0 -o cat
```

More on what the records prove is in [nodetool security](nodetool-security.md#the-records-in-the-system-log).

## Changing the JMX password

Change `cassandra_jmx_password` and run the cassandra role. The gatekeepers read the password file of the cassandra
role at each call, so this role needs no new run.

## After a Cassandra upgrade

Run the role again after a Cassandra upgrade. The gatekeepers and the auditd rules hold paths of the install, and the
checks run again against the files of the new version.

## Limitations

See [nodetool security](nodetool-security.md#known-limits) for the known limits of the security model, including the
JMX restart race (#338) and operators who may run every command.

- Only tar installs are supported.
- The role finds users with `getent passwd`, which lists all users. Directory users from LDAP or SSSD are not listed
  when the directory does not allow enumeration, which is the SSSD default (`enumerate = false`). A directory user in
  `nodetool_reader_users` or `nodetool_operator_users` then fails the check as a user that does not exist, and one in
  `nodetool_agent_users` is skipped. With enumeration on, the check passes, but a directory user cannot be added to a
  local group. Add directory users to the groups through the directory.
- The role does not remove old groups or files after a change of `nodetool_reader_group`, `nodetool_operator_group`,
  `nodetool_wrapper_path`, `nodetool_libexec_dir`, `nodetool_sudoers_file` or `nodetool_slots_dir`.
- The read-only set and the safe short options of each command in `vars/main.yml` were checked in the source of Cassandra 3.11.19,
  4.0.21, 4.1.12 and 5.0.9. Not every version has every command: `cfstats` and `cfhistograms` are gone in 5.0, and many
  `get*` commands exist only in 4.0 or later. A command that a version does not have fails in nodetool itself.
  `repair_admin` is not in 3.11.
- `gcstats` is in the read-only set, but it resets the GC counters that it reports, so the next call shows only the time
  since the last one. It changes no data.
- Some calls work with the real `nodetool` but are refused by the front door, in every tier, operators included:
  - arguments with characters other than letters, digits and `. _ , : = / + -`, for example a partition key such as
    `alice@example.com` or `o'brien` for `getendpoints`, a role name with `@` for `invalidatecredentialscache`, a logger
    name with `$` for `setlogginglevel`, `setguardrailsconfig <setter> []`, or an IPv6 address in brackets;
  - arguments longer than 2000 characters in total, for example `repair -hosts` with many addresses;
  - options before the command, such as `nodetool -pp status`; `-pp` and `--print-port` are refused in any position;
  - an argument value that starts with `-` and holds `h`, `p` or `u`, such as a partition key `-phone`;
  - JMX over TLS (`--ssl`, `-Dssl.enable=true`), so the front door does not work on a node whose JMX needs TLS (#338);
  - `sjk`, and `--archive-command`, which Cassandra also refuses unless `allow_nodetool_archive_command` is on;
  - `nodetool help` while Cassandra is down, because the front door checks the JMX listener first.

  The real `nodetool` stays at `$CASSANDRA_HOME/bin/nodetool` for these cases.
- Completion of `removenode` runs `nodetool status`, so it writes a record for each completion.
- SELinux: a user confined as `user_u` cannot run `sudo`, so the front door refuses them in every tier but the
  direct one. A user confined as `staff_u` can run `sudo`, but the gatekeeper stays in the `staff_t` domain and cannot
  open its slot files, so the call stops with `cassandra cannot open the slot file ...`. Unconfined users and the agent
  are not affected. A policy for the role is tracked in #337.

## Compatibility

| Cassandra | Status |
|-----------|--------|
| 5.0 | Tested (5.0.9) |
| 4.1 | Untested |
| 3.11 | Untested |

## Role Variables

### Cassandra and JMX

| Variable | Default | Description |
|----------|---------|-------------|
| `nodetool_cassandra_home` | `<cassandra_install_root>/cassandra`, else `/opt/cassandra` | Cassandra home with `bin/nodetool` and `conf/` |
| `nodetool_cassandra_log_dir` | `cassandra_log_dir`, else `/var/log/cassandra` | Folder of `system.log`, for `tailcass` |
| `nodetool_cassandra_user` | `cassandra` | User that runs Cassandra. The gatekeepers run `nodetool` as this user |
| `nodetool_jmx_user` | `cassandra_jmx_user`, else `cassandra` | JMX user that the gatekeepers add |
| `nodetool_jmx_password_file` | `cassandra_jmx_password_file`, else `<nodetool_cassandra_home>/conf/jmxremote.password` | Password file of the cassandra role, passed with `-pwf` |
| `nodetool_jmx_host` | `127.0.0.1` | JMX host. Must be a loopback address or an address of the host |
| `nodetool_jmx_port` | `cassandra_jmx_port`, else `7199` | JMX port |
| `nodetool_java_home` | `""` | `JAVA_HOME` for `nodetool`. Empty: `java` from `/usr/bin`. When set, its `bin` and `lib` are checked like the Cassandra files |

### Front door and tiers

| Variable | Default | Description |
|----------|---------|-------------|
| `nodetool_wrapper_enabled` | `false` | Install the front door, the gatekeepers and the `sudo` rules. When `false`, the role removes them |
| `nodetool_wrapper_path` | `/usr/local/bin/nodetool` | Path of the front door |
| `nodetool_usr_bin_link` | `/usr/bin/nodetool` | Link to the front door, for `sudo nodetool`. Empty: no link |
| `nodetool_libexec_dir` | `/usr/local/libexec/nodetool` | Folder of the gatekeepers |
| `nodetool_sudoers_file` | `/etc/sudoers.d/nodetool` | File of the `sudo` rules. Must be in `/etc/sudoers.d` and have no dot in its name |
| `nodetool_slots_dir` | `/run/nodetool` | Folder of the slots |
| `nodetool_agent_users` | `[axonops]` | Service users of the agent tier. Missing users are skipped |
| `nodetool_agent_commands` | `compactionstats`, `describecluster`, `gossipinfo`, `info`, `netstats`, `ring`, `status`, `statusbinary`, `statusgossip`, `tablestats`, `tpstats`, `version` | Commands of the agent tier. Read-only commands only |
| `nodetool_reader_group` | `nodetool-readers` | Group of the reader tier |
| `nodetool_reader_users` | `[]` | People added to the reader group. Each user must exist |
| `nodetool_reader_commands` | `[]` | Commands of the reader tier. Read-only commands only. Empty: the whole read-only set |
| `nodetool_operator_group` | `nodetool-operators` | Group of the operator tier. Must differ from `nodetool_reader_group` |
| `nodetool_operator_users` | `[]` | People added to the operator group. Each user must exist |
| `nodetool_operator_allow_all` | `true` | Operators may run every command except `sjk`. When `false`: `nodetool_operator_commands` and the reader commands |
| `nodetool_operator_commands` | `cleanup`, `clearsnapshot`, `compact`, `drain`, `flush`, `repair`, `snapshot` and others, see `defaults/main.yml` | Commands of the operator tier when `nodetool_operator_allow_all` is `false` |
| `nodetool_max_concurrent` | `4` | Calls that may run at once for readers, and the same number for operators |
| `nodetool_agent_max_concurrent` | `6` | Calls that may run at once for the agent |
| `nodetool_max_concurrent_wait` | `10` | Seconds a call waits for a free slot |

### Records, audit and shell

| Variable | Default | Description |
|----------|---------|-------------|
| `nodetool_require_log` | `true` | Refuse a call whose record cannot be written |
| `nodetool_log_facility` | `authpriv` | Syslog facility of the records |
| `nodetool_log_tag` | `nodetool` | Syslog tag of the records |
| `nodetool_auditd_enabled` | `false` | Install `auditd` and write the audit rules |
| `nodetool_completion_enabled` | `true` | Install `bash-completion` and the `nodetool` completion |
| `nodetool_completion_keyspaces` | `false` | Complete keyspace and table names with `cqlsh` |
| `nodetool_tailcass_enabled` | `true` | Add the `tailcass` alias |
| `nodetool_container_virt_types` | `docker`, `container`, `containerd`, `podman`, `lxc`, `systemd-nspawn` | Virtualisation types where the audit rules are written but not loaded |
| `nodetool_running_in_container` | from the facts | Whether the host is a container |

## Tags

| Tag | Runs |
|-----|------|
| `nodetool` | All tasks |
| `nodetool_wrapper` | Checks, front door, gatekeepers and `sudo` rules |
| `nodetool_shell` | Checks, completion and profile |
| `nodetool_auditd` | Checks and audit rules |

The checks carry every tag, so a run limited to one part still checks first.

## Opinions

These choices are opinions of the role, not rules of Cassandra:

- A front door with tiers and `sudo`, instead of an alias, `-pw` or a password file for a group: nobody but
  `cassandra` and `root` can read the password, and each call leaves a record.
- The front door is off by default, because it adds `sudo` rules and refuses installs whose files are not owned by
  `root`.
- Operators may run every command by default. Operators need commands such as `import`, `refresh` and `stopdaemon`.
- A call whose record cannot be written does not run, by default.
- `auditd` is off by default, because it installs a package and does not work in containers.

## Testing

```sh
cd roles/nodetool
MOLECULE_DISTRO=rockylinux9 molecule test -s default
MOLECULE_DISTRO=rockylinux9 molecule test -s rejected
MOLECULE_DISTRO=rockylinux9 molecule test -s alias-refused
MOLECULE_DISTRO=rockylinux9 molecule test -s bare-host
```

CI runs the four scenarios on Rocky Linux 9 and 10, Ubuntu 22.04, 24.04 and 26.04, and Debian 12 and 13.

- `default` installs Cassandra 5.0.9 with a JMX password in a `0600` file. It first runs the role with `--check` on a
  host where the groups do not exist yet, then runs it with the wrapper and the audit rules on. It checks the owners
  and modes of the files, the audit rules, the `sudo` rules, the calls each tier may and may not make, every form of
  the refused options, the owner check of the JMX port (also with a fake listener of another user), the slots, the
  records, a call without a system log, `stopdaemon` as an operator, and that the role with the wrapper off removes
  the wrapper and keeps the groups.
- `rejected` gives the role one wrong value at a time and checks that it stops before it changes anything: missing
  users, a missing `nodetool`, a JMX host of another machine, a write command for the agent or the readers, `sjk`, a
  command name with a space, a space in the JMX user, a wrong `sudo` rules file, the same group for both tiers, the
  wrapper on the real `nodetool`, no `cassandra` user, a password file without the JMX user, a `bin` folder the group
  can change, and a `nodetool` and a client options file that `cassandra` owns.
- `alias-refused` runs the role after the cassandra role wrote the `nodetool` alias, and checks that the role stops,
  leaves `/etc/profile.d/cassandra.sh` unchanged and installs nothing.
- `bare-host` runs the role with the defaults on a fresh host with a fake `nodetool`, and checks that the packages
  install and that no wrapper and no audit rules are installed.

The audit rules are written in CI but not loaded, because `auditd` does not run in containers.

## License

See the main collection LICENSE file.

## Author

AxonOps Limited
