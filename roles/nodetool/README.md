# nodetool

Installs a `nodetool` wrapper for Cassandra nodes with JMX authentication. The wrapper adds the JMX login from a password file, writes one syslog record for each call and then runs the real `nodetool`. Only members of the `nodetool` group can run the wrapper and read the password file. They do not need the `cassandra` group.

Full documentation: [docs/roles/nodetool.md](../../docs/roles/nodetool.md).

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
```

After the next login, `dba1` runs `nodetool status` with no `-u` and no `-pw`.

## Requirements

- Cassandra installed from the tar archive in `nodetool_cassandra_home` (default `/opt/cassandra`), for example with the `cassandra` role. Package installs are not supported.
- `logger`, `timeout`, `tr`, `id` and `logname` on the host, and syslog or the systemd journal for the records
- Rocky Linux / RHEL 9 or 10, Ubuntu 22.04 / 24.04 / 26.04, Debian 12 / 13

## Notes

Under `sudo` on Rocky Linux and RHEL 9 and 10 (measured in the Rocky Linux 9 and 10 test images), `secure_path` does not hold `/usr/local/bin`, so `sudo nodetool` fails with `command not found`. Use the full path of the wrapper there:

```sh
sudo -u dba1 /usr/local/bin/nodetool status
```

The records of the wrapper are a log, not a control. See [What the records prove](../../docs/roles/nodetool.md#what-the-records-prove) and [Limitations](../../docs/roles/nodetool.md#limitations) in the full documentation.

## Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `nodetool_group` | `nodetool` | Group of the people and services that may run `nodetool`. Members can read the JMX password. |
| `nodetool_system_users` | `[axonops, cassandra]` | Service users added to the group when they exist. Missing users are skipped and listed. |
| `nodetool_users` | `[]` | People added to the group. Each user must exist, or the role fails. |
| `nodetool_jmx_user` | `cassandra_jmx_user`, else `cassandra` | JMX user that the wrapper adds. |
| `nodetool_jmx_password` | `cassandra_jmx_password`, else `""` | JMX password written to `nodetool_credentials_file`. When empty, the file is removed. |
| `nodetool_jmx_port` | `cassandra_jmx_port`, else `7199` | JMX port. |
| `nodetool_cassandra_home` | `/opt/cassandra` | Cassandra home with `bin/nodetool` and `conf/`. |
| `nodetool_cassandra_log_dir` | `cassandra_log_dir`, else `/var/log/cassandra` | Folder of `system.log`, for `tailcass`. |
| `nodetool_conf_dir` | `/etc/nodetool` | Configuration folder of the client, set as `CASSANDRA_CONF` by the wrapper. |
| `nodetool_credentials_file` | `/etc/nodetool/jmx.credentials` | JMX user and password, passed with `-pwf`. Its folder must exist; the role does not check this before the run. |
| `nodetool_wrapper_path` | `/usr/local/bin/nodetool` | Path of the wrapper. |
| `nodetool_log_facility` | `authpriv` | Syslog facility of the records. |
| `nodetool_log_tag` | `nodetool` | Syslog tag of the records. |
| `nodetool_auditd_enabled` | `false` | Install `auditd` and a rule that records each run of the real `nodetool`. |
| `nodetool_completion_enabled` | `true` | Install `bash-completion` and the `nodetool` completion. |
| `nodetool_completion_keyspaces` | `false` | Complete keyspace and table names with `cqlsh`. |
| `nodetool_tailcass_enabled` | `true` | Add the alias `tailcass` for `tail -100f` on `system.log`. |

## Security

The front door runs `nodetool` as the `cassandra` user through `sudo`, and only the gatekeepers can read the JMX password. Before it installs anything, the role checks that `root` owns the Cassandra install folder, `bin`, `lib`, the `conf` folder and the files in `conf` that the tools run or load, and that nobody else can write them. The JMX password file, the JMX access file and the keystores in `conf` may belong to `cassandra`. The owner of a file can always change it, so a file that another user owns could make the front door run that user's code. See [nodetool security](../../docs/roles/nodetool-security.md) for the checks and the known limits, such as the JMX restart race (#338), and [Cassandra file ownership](../../docs/roles/cassandra-file-ownership.md).

## Testing

```sh
cd roles/nodetool
MOLECULE_DISTRO=rockylinux9 molecule test -s default   # also: alias-warning, rejected, bare-host
```

## License

Apache-2.0. `files/nodetool-completion` comes from the Apache Cassandra source tree (Apache-2.0) with the changes listed at its top.

## Contact

Maintained by [AxonOps](https://axonops.com). Support at [axonops.com/contact](https://axonops.com/contact).
