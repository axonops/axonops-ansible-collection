# nodetool

Gives people and the AxonOps agent `nodetool` on Cassandra nodes with JMX authentication, without giving them the
JMX password. With `nodetool_wrapper_enabled: true`, the role installs a front door at `/usr/local/bin/nodetool`, one
gatekeeper for each tier (operators, readers, the agent, and `root` and `cassandra`), and `sudo` rules. Each
gatekeeper checks the call against the list of its tier, adds the JMX login of the cassandra role, runs the real
`nodetool` as `cassandra` and writes a record to the system log. Optionally adds auditd rules, bash completion and the
`tailcass` alias.

Full documentation: [docs/roles/nodetool.md](../../docs/roles/nodetool.md).

## Example playbook

```yaml
- name: Cassandra with JMX authentication and the nodetool front door
  hosts: cassandra
  become: true
  vars:
    # vault_* variables come from an ansible-vault encrypted vars file.
    cassandra_jmx_password: "{{ vault_cassandra_jmx_password }}"
    cassandra_jmx_password_file_mode: "0600"
    # The alias of the cassandra role adds a JMX login to each call. The nodetool role stops when it exists.
    cassandra_bash_profile: false
  roles:
    - axonops.axonops.java
    - axonops.axonops.cassandra
    - role: axonops.axonops.nodetool
      vars:
        nodetool_wrapper_enabled: true
        nodetool_operator_users:
          - dba1
        nodetool_reader_users:
          - support1
```

After their next login, `dba1` and `support1` run `nodetool status` with no `-u` and no `-pw`. Only `dba1` may run
operations such as `repair`.

## Requirements

- Cassandra installed from the tar archive in `nodetool_cassandra_home` (default `/opt/cassandra`), for example with
  the `cassandra` role. Package installs are not supported.
- With the wrapper on: the `cassandra` user, `sudo` and `visudo`, an `includedir` line for `/etc/sudoers.d` in
  `/etc/sudoers`, and Cassandra files that belong to `root`.
- Rocky Linux / RHEL 9 or 10, Ubuntu 22.04 / 24.04 / 26.04, Debian 12 / 13.

## Main variables

| Variable | Default | Description |
|----------|---------|-------------|
| `nodetool_wrapper_enabled` | `false` | Install the front door, the gatekeepers and the `sudo` rules. When `false`, the role removes them |
| `nodetool_operator_users` | `[]` | People added to `nodetool_operator_group` (`nodetool-operators`). Each user must exist |
| `nodetool_operator_allow_all` | `true` | Operators may run every command except `sjk` |
| `nodetool_reader_users` | `[]` | People added to `nodetool_reader_group` (`nodetool-readers`). Each user must exist |
| `nodetool_reader_commands` | `[]` | Commands of the readers. Empty: the whole read-only set |
| `nodetool_agent_users` | `[axonops]` | Service users of the agent tier. Missing users are skipped |
| `nodetool_agent_commands` | read-only list | Commands of the agent tier |
| `nodetool_require_log` | `true` | Refuse a call whose record cannot be written |
| `nodetool_auditd_enabled` | `false` | Install `auditd` and the audit rules |
| `nodetool_completion_enabled` | `true` | Install the bash completion |
| `nodetool_tailcass_enabled` | `true` | Add the `tailcass` alias |

Every variable is listed in [docs/roles/nodetool.md](../../docs/roles/nodetool.md#role-variables).

## Security

Only `root` and `cassandra` can read the JMX password, so `cassandra_jmx_password_file_mode: "0600"` is the right
mode with the front door. Before it installs anything, the role checks that `root` owns the Cassandra install folder,
`bin`, `lib`, the `conf` folder and the files in `conf` that the tools run or load, and that nobody else can write
them. See [nodetool security](../../docs/roles/nodetool-security.md) for the checks and the known limits, such as the
JMX restart race (#338), and [Cassandra file ownership](../../docs/roles/cassandra-file-ownership.md).

## Testing

```sh
cd roles/nodetool
MOLECULE_DISTRO=rockylinux9 molecule test -s default   # also: rejected, alias-refused, bare-host
```

## License

Apache-2.0. `files/nodetool-completion` comes from the Apache Cassandra source tree (Apache-2.0) with the changes
listed at its top.

## Contact

Maintained by [AxonOps](https://axonops.com). Support at [axonops.com/contact](https://axonops.com/contact).
