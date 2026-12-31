# nodetool Role

## Overview

The `nodetool` role installs a wrapper for `nodetool` on Cassandra nodes with JMX authentication. The wrapper adds the JMX login from a password file, writes one syslog record for each call and then runs the real `nodetool`.

With `cassandra_jmx_password` set, `nodetool` on Cassandra 5.0 needs a JMX user and password. Without this role there are two ways to give them:

- `-pw` on the command line. The password then shows in `ps` and in the shell history.
- `-pwf` with the password file of Cassandra. Only the `cassandra` group can read that file, and the same group can read the data files.

The `cassandra` role can add a shell alias for `nodetool` (`cassandra_bash_profile`). Aliases do not work in scripts, in Ansible tasks or in monitoring checks, and they record nothing.

This role gives people and services a `nodetool` group instead. Members run `nodetool status` with no `-u` and no `-pw`, and each call leaves a record.

## Requirements

- Ansible 2.15 or higher
- Cassandra installed from the tar archive in `nodetool_cassandra_home` (default `/opt/cassandra`), for example with the [cassandra](cassandra.md) role. The role needs `<nodetool_cassandra_home>/bin/nodetool` and `<nodetool_cassandra_home>/conf`. Before any change it checks only that `bin/nodetool` exists. It does not check `conf`, and it skips client files that are missing there. Package installs (`/usr/bin/nodetool`, `/etc/cassandra`) are not supported.
- On the host: `logger` (`util-linux` or `bsdutils`), `timeout` (`coreutils`), `tr`, `id` and `logname`, and syslog or the systemd journal for the records. The role installs none of them. Without `timeout`, every call prints the logger warning and writes no record. `nodetool` still runs.
- No other role is needed. The role does not depend on the `cassandra` role, but reads its variables when they are set.
- Supported platforms: Rocky Linux / RHEL 9 and 10, Ubuntu 22.04 / 24.04 / 26.04, Debian 12 / 13

## Example playbook

```yaml
- name: Cassandra with JMX authentication and the nodetool wrapper
  hosts: cassandra
  become: true
  vars:
    # vault_* variables come from an ansible-vault encrypted vars file.
    cassandra_jmx_password: "{{ vault_cassandra_jmx_password }}"
    # The alias of the cassandra role bypasses the login of the wrapper.
    cassandra_bash_profile: false
  roles:
    - axonops.axonops.java
    - axonops.axonops.cassandra
    - role: axonops.axonops.nodetool
      vars:
        nodetool_users:
          - dba1
          - dba2
```

After the next login, `dba1` and `dba2` run `nodetool` like this:

```sh
nodetool status
sudo journalctl -t nodetool -n 1 -o cat
# user=dba1 login=dba1 cwd=/home/dba1 added_login=yes args=status
```

In the Debian 12 test, a member read its own record without `sudo`. Reading the records of other users needs root, or membership of the `adm` or `systemd-journal` group (not measured).

## What the role installs

| Item | Path | Owner and mode |
|------|------|----------------|
| Group | `nodetool_group` (`nodetool`) | Members: the users in `nodetool_system_users` that exist, and `nodetool_users` |
| JMX credentials file | `nodetool_credentials_file` (`/etc/nodetool/jmx.credentials`) | `root:nodetool` `0640` |
| Configuration folder of the client | `nodetool_conf_dir` (`/etc/nodetool`) | `root:nodetool` `0750` |
| Wrapper | `nodetool_wrapper_path` (`/usr/local/bin/nodetool`) | `root:nodetool` `0750` |
| Bash completion | `/etc/bash_completion.d/nodetool` | `root:root` `0644` |
| `tailcass` alias | `/etc/profile.d/nodetool.sh` | `root:root` `0644` |
| Client files | `cassandra-env.sh`, `jvm*-clients.options` and `logback-tools.xml` in `nodetool_conf_dir` | `root:nodetool` `0640` |
| `auditd` rule (optional) | `/etc/audit/rules.d/nodetool.rules` | `root:root` `0640` |

### Group

- The role creates `nodetool_group`.
- It adds each user of `nodetool_system_users` (default `axonops` and `cassandra`) that exists. Missing system users are skipped, and the role lists them.
- Each user in `nodetool_users` must exist. Otherwise the role fails before it changes anything, and the message names the user and the variable.

The role adds users with `append: true`. It never removes a user from a group.

### JMX credentials file

When `nodetool_jmx_password` is set, the role writes `<nodetool_jmx_user> <nodetool_jmx_password>` to `nodetool_credentials_file`. The task hides the content from `--diff` and verbose output. When `nodetool_jmx_password` is empty, the role removes the file. Without the file, the wrapper adds no login and `nodetool` runs as the caller gave it.

This file is separate from the password file that Cassandra reads. Members of the group get read access to this file only. They get no write access to the file of Cassandra and no read access to the `conf` folder of Cassandra.

### Configuration folder of the client

The real `nodetool` script reads its client settings from `CASSANDRA_CONF`. The `cassandra` role makes several of those files readable only by the `cassandra` group. The role therefore fills `nodetool_conf_dir` with:

- `cassandra-env.sh`, with only `JMX_PORT="<nodetool_jmx_port>"`
- copies of `jvm-clients.options`, `jvm11-clients.options`, `jvm17-clients.options` and `logback-tools.xml` from `<nodetool_cassandra_home>/conf`. Missing files are skipped.

The wrapper sets `CASSANDRA_CONF` to this folder.

Measured on Cassandra 5.0.9 with Java 17: with these files, a member outside the `cassandra` group runs `nodetool status`. No other file was needed. Without `jvm17-clients.options`, `nodetool` fails with `Cassandra is unable to access required classes`. Without `logback-tools.xml`, it prints debug lines. Without `jvm-clients.options`, it prints a `grep` error and still works.

### Wrapper

The wrapper is a POSIX `sh` script. For each call it:

1. looks for `-u`, `--username`, `-pw`, `--password`, `-pwf` or `--password-file` in the arguments, alone or in the `=` form;
2. adds `-u <nodetool_jmx_user> -pwf <nodetool_credentials_file>` before the other arguments when none of them is present and the credentials file exists. A login given by the caller passes through unchanged;
3. writes one record with `logger`, and gives `logger` at most 5 seconds;
4. runs `<nodetool_cassandra_home>/bin/nodetool` with `exec`, so the exit status is the status of `nodetool`.

When `logger` fails or takes longer than 5 seconds, for example with a stuck journal, the wrapper prints a warning on stderr and still runs `nodetool`.

The login options are found anywhere in the arguments, also after the command name. A value such as a snapshot tag that is spelled like one of these options also stops the wrapper from adding its login. The call then fails with a JMX login error. It does not run with a wrong login.

Users outside the group get `Permission denied`.

### PATH and sudo

`nodetool` runs the wrapper when `/usr/local/bin` comes before the Cassandra `bin` folder in `PATH`. This is true for login shells on the supported distributions. The `cassandra` role adds its `bin` folder at the end of `PATH`.

It is not true under `sudo` on Rocky Linux and RHEL 9 and 10. There, `secure_path` in `/etc/sudoers` does not hold `/usr/local/bin` (measured in the Rocky Linux 9 and 10 test images; on Debian and Ubuntu it does). So `sudo nodetool` and Ansible tasks with `become` fail with `command not found`. Use the full path of the wrapper in these cases:

```sh
sudo -u dba1 /usr/local/bin/nodetool status
```

```yaml
- name: Read the ring
  ansible.builtin.command: "{{ nodetool_wrapper_path }} status"
  become: true
  become_user: dba1
  changed_when: false
```

### Bash completion

With `nodetool_completion_enabled: true` (default), the role installs `bash-completion` and the completion script of Apache Cassandra (`debian/nodetool-completion`, tag `cassandra-5.0.9`). The changes to the script are listed at its top.

Keyspace and table completion runs `cqlsh`, which can be slow or ask for a login. It runs only with `NODETOOL_COMPLETE_KEYSPACES=1`. `nodetool_completion_keyspaces: true` sets this variable in `/etc/profile.d/nodetool.sh`.

### tailcass

With `nodetool_tailcass_enabled: true` (default), `/etc/profile.d/nodetool.sh` holds `alias tailcass='tail -100f <nodetool_cassandra_log_dir>/system.log'`. It changes no permissions, so reading the log still needs access to the log folder.

Login shells read `/etc/profile.d`. On Debian and Ubuntu, interactive shells that are not login shells do not read it, so the alias is missing there.

### auditd (optional)

With `nodetool_auditd_enabled: true`, the role installs `audit` (`auditd` on Debian and Ubuntu), starts `auditd` and writes `/etc/audit/rules.d/nodetool.rules`:

```text
-w <real path of nodetool_cassandra_home/bin/nodetool> -p x -k nodetool
```

A handler loads the rule with `augenrules --load`. The rule uses the real path because `/opt/cassandra` is a link to the folder of the installed version. `auditd` does not run in containers.

## Who can read the JMX password

Every member of the `nodetool` group can read the JMX password. Add only people who may run any `nodetool` command, including `drain`, `decommission` and `stopdaemon`.

## Group membership

A new member of the group gets access at the next login. A running process keeps the groups it started with, so a service such as the AxonOps agent needs a restart.

The example service checks in `examples/configurations` pick `nodetool` with `if type nodetool` or `if command -v nodetool`. In `bash`, both also find the wrapper for a user outside the group, although that user cannot run it (measured on Debian 12 and Rocky Linux 9). Such a check, or an agent that was not restarted after it joined the group, then fails with `Permission denied` and does not fall back to `/opt/cassandra/bin/nodetool`. In `dash`, the `sh` of Debian and Ubuntu, neither finds the wrapper for that user, so the check falls back (measured on Debian 12). Checks run by members write one record for each run.

## The cassandra role's alias

- With `cassandra_bash_profile: true` and a JMX password, the `cassandra` role writes `alias nodetool='nodetool -u cassandra -pwf <Cassandra password file>'` to `/etc/profile.d/cassandra.sh`.
- `nodetool` in the alias still runs the wrapper in a login shell, where `/usr/local/bin` comes before the Cassandra `bin` folder in `PATH`.
- The alias passes a login, so the wrapper adds none.
- Members of the `nodetool` group cannot read the password file of Cassandra, so their calls fail.

Measured on Cassandra 5.0.9 in the `alias-warning` test scenario.

Set `cassandra_bash_profile: false` for the `cassandra` role. When the role finds the alias, it prints a warning. It does not change the file of the `cassandra` role.

## Where the records go

Each call through the wrapper writes one record with the facility `nodetool_log_facility` (`authpriv`) and the tag `nodetool_log_tag` (`nodetool`):

```text
user=<id -un> login=<SUDO_USER, else logname, else id -un> cwd=<folder> added_login=<yes|no> args=<arguments>
```

The values after `-pw`, `--password`, `-pw=` and `--password=` show as `***`. So do the values of `-D` options whose name ends in `password` or `Password`, such as `-Djavax.net.ssl.keyStorePassword=`. Control characters show as `?` in every field of the record, including `cwd=`, `user=` and `login=`, so a newline cannot start a second record.

### What the records prove

The wrapper is a log, not a control:

- `user=` and `login=` come from `SUDO_USER` and from `id` and `logname`, which the wrapper finds through the `PATH` of the caller. The caller can change all three, so these fields are not proof of who ran the command.
- A missing record does not prove that no call happened. When `logger` fails, the wrapper writes no record and still runs `nodetool`. `logger` and `timeout` are also found through the `PATH` of the caller.
- Members can read the JMX password, so they can run the real `nodetool` with `-pwf` and leave no record from the wrapper.

Only two sources are trustworthy. The journal stores the real sender of each record in `_UID`, and `auditd` records each run of the real `nodetool`:

```sh
sudo journalctl -t nodetool -o verbose
sudo ausearch -k nodetool
```

| Place | Distributions |
|-------|---------------|
| `/var/log/auth.log` | Debian and Ubuntu, with `rsyslog` |
| `/var/log/secure` | Rocky Linux and RHEL, with `rsyslog` |
| `journalctl -t nodetool` | All, with the systemd journal |

The wrapper records only the calls through the wrapper. A user who can run `<nodetool_cassandra_home>/bin/nodetool` directly leaves no record from the wrapper. `auditd` also records these direct calls.

## After a Cassandra upgrade

Run the role again after a Cassandra upgrade:

- the `auditd` rule holds the real path of `nodetool`, which changes with the version;
- the client options in `nodetool_conf_dir` are copies, made from the `conf` folder of the version in use.

## Changing the JMX password

Change `cassandra_jmx_password` and run the `cassandra` role and this role in the same play. The `cassandra` role writes the new password file and does not restart Cassandra. This role then writes the new password to `nodetool_credentials_file`.

No restart is needed. Measured on Cassandra 5.0.9 in the `default` test scenario: after both roles ran, `nodetool status` through the wrapper worked with the new password, and a call with the old password was refused, with the same Cassandra process. Cassandra reads its JMX password file at each login.

Between the run of the `cassandra` role and the run of this role, calls through the wrapper still send the old password and fail.

## Limitations

See [nodetool security](nodetool-security.md) for the security model and its known limits, including the JMX restart race (#338). The role also refuses to install its front door when `root` does not own the Cassandra install folder, `bin`, `lib`, the `conf` folder, or the files in `conf` that the tools run or load (`*.sh`, `*.options`, `*.xml`, `*.yaml`, `*.properties`), or when their group or other users can write them. See [The files the front door runs must belong to root](nodetool-security.md#the-files-the-front-door-runs-must-belong-to-root).

- The role finds users by listing all users with `getent passwd`. Directory users from LDAP or SSSD are not listed when the directory does not allow enumeration, which is the SSSD default (`enumerate = false`). A directory user in `nodetool_users` then fails the check as a user that does not exist, and one in `nodetool_system_users` is skipped. With enumeration on, the check passes, but `usermod` cannot add a directory user to a local group. Add directory users to `nodetool_group` through the directory.
- Completion of `removenode` runs `nodetool status`, so it writes a record for each completion.
- The role does not remove old files or groups. After a change of `nodetool_wrapper_path`, `nodetool_conf_dir`, `nodetool_credentials_file` or `nodetool_group`, the old wrapper, folder, file or group stays. An old credentials file still holds the JMX password, and members of its group can still read it. Delete it by hand. A client options file that Cassandra no longer ships also stays in `nodetool_conf_dir`.
- The role does not check up front that the folder of `nodetool_credentials_file` exists. With a wrong value it fails in the middle of the run, after it created the group and the configuration folder.
- The JMX user and password must not contain whitespace, because the credentials file separates them with a space. The role fails otherwise.

## Compatibility

| Cassandra | Status |
|-----------|--------|
| 5.0 | Tested (5.0.9) |
| 4.1 | Untested |
| 3.11 | Untested |

## Role Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `nodetool_group` | `nodetool` | Group of the people and services that may run `nodetool`. |
| `nodetool_system_users` | `[axonops, cassandra]` | Service users added to the group when they exist. |
| `nodetool_users` | `[]` | People added to the group. Each user must exist. |
| `nodetool_jmx_user` | `cassandra_jmx_user`, else `cassandra` | JMX user that the wrapper adds. |
| `nodetool_jmx_password` | `cassandra_jmx_password`, else `""` | JMX password in `nodetool_credentials_file`. When empty, the file is removed. |
| `nodetool_jmx_port` | `cassandra_jmx_port`, else `7199` | JMX port in `cassandra-env.sh` of the client. |
| `nodetool_cassandra_home` | `/opt/cassandra` | Cassandra home with `bin/nodetool` and `conf/`. |
| `nodetool_cassandra_log_dir` | `cassandra_log_dir`, else `/var/log/cassandra` | Folder of `system.log`. |
| `nodetool_conf_dir` | `/etc/nodetool` | Configuration folder of the client. |
| `nodetool_credentials_file` | `/etc/nodetool/jmx.credentials` | JMX credentials file. Its folder must exist; the role does not check this before the run. |
| `nodetool_wrapper_path` | `/usr/local/bin/nodetool` | Path of the wrapper. |
| `nodetool_log_facility` | `authpriv` | Syslog facility of the records. |
| `nodetool_log_tag` | `nodetool` | Syslog tag of the records. |
| `nodetool_auditd_enabled` | `false` | Add the `auditd` rule. |
| `nodetool_completion_enabled` | `true` | Install the bash completion. |
| `nodetool_completion_keyspaces` | `false` | Complete keyspace and table names with `cqlsh`. |
| `nodetool_tailcass_enabled` | `true` | Add the `tailcass` alias. |

## Tags

| Tag | Runs |
|-----|------|
| `nodetool` | All tasks |
| `nodetool_users` | Group and members |
| `nodetool_config` | Configuration folder and credentials file |
| `nodetool_wrapper` | Wrapper |
| `nodetool_shell` | Completion, profile and alias warning |
| `nodetool_auditd` | `auditd` rule |

## Opinions

These choices are opinions of the role, not rules of Cassandra:

- A `nodetool` group, a wrapper and a JMX password file, instead of an alias or `-pw`: they keep the password off the command line, work in scripts and leave a record.
- `auditd` is off by default, because it installs a package and does not work in containers.
- The wrapper runs `nodetool` even when the log record fails. Availability of `nodetool` during an incident comes before the record.
- The examples set `cassandra_bash_profile: false`.

## Testing

```sh
cd roles/nodetool
MOLECULE_DISTRO=rockylinux9 molecule test -s default
MOLECULE_DISTRO=rockylinux9 molecule test -s alias-warning
MOLECULE_DISTRO=rockylinux9 molecule test -s rejected
MOLECULE_DISTRO=rockylinux9 molecule test -s bare-host
```

- `default` installs Cassandra 5.0.9 with a JMX password, runs the role and checks the wrapper, the files, the group, the records, the completion and the alias. It also changes the JMX password and checks whether `nodetool` works before a restart.
- `alias-warning` checks the warning about the alias of the `cassandra` role and that the role leaves `/etc/profile.d/cassandra.sh` unchanged.
- `rejected` checks that a missing user in `nodetool_users`, a missing `nodetool`, and whitespace in the JMX user or password each stop the role before it changes anything.
- `bare-host` runs the role on a fresh host with a fake `nodetool` and no `cassandra` role, and checks that the packages install and that a second run changes nothing.

The `auditd` rule is not tested in CI, because `auditd` does not run in containers.

## License

See the main collection LICENSE file.

## Author

AxonOps Limited
