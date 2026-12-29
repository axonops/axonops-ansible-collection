# cassandra_access

Replaces the default Cassandra superuser `cassandra`, sets the replication of `system_auth`, and creates database roles and users.

A new Cassandra node with `PasswordAuthenticator` has the superuser `cassandra` with the password `cassandra`. Any client that reaches port 9042 can log in with it until it is changed. The role creates a new superuser, checks that it logs in, and then takes the login and the superuser right away from `cassandra`.

Full documentation: [docs/roles/cassandra_access.md](../../docs/roles/cassandra_access.md).

## Quick start

```yaml
- name: Cassandra superuser, roles and users
  hosts: cassandra
  become: true
  vars:
    # vault_* variables come from a file encrypted with ansible-vault.
    cassandra_access_superuser_name: dbadmin
    cassandra_access_superuser_password: "{{ vault_cassandra_superuser_password }}"
    cassandra_access_keyspaces: [orders]
    cassandra_access_users:
      - name: orders_app
        password: "{{ vault_orders_app_password }}"
        roles: [readwrite]
  roles:
    - axonops.axonops.cassandra_access
```

> **Warning:** With the defaults, the run disables the login `cassandra`. Anything that still logs in as `cassandra` breaks: the CQL login of the AxonOps agent, tools and scripts. On a cluster in use, set `cassandra_access_disable_default_superuser: false` first, and follow [The order](#the-order).

The play runs on every host of the group, but the CQL runs once, with `cqlsh` on the first host, also with `--limit`. `nodetool` runs on each host, one at a time. In check mode, the role only checks the settings.

## Requirements

- Cassandra 4.1 or later with `PasswordAuthenticator` and `CassandraAuthorizer`, as the [cassandra](../../docs/roles/cassandra.md) role sets them. Only 5.0.9 is tested.
- `cqlsh` on the first host of the group. The cassandra role installs it in `/opt/cassandra-cqlsh-venv`.
- `become: true`. The login files belong to root.
- Every node of the cluster in the inventory group, each with `cassandra_dc`
- `cassandra_jmx_password` when JMX needs a password
- Passwords in Ansible Vault (`!vault`) or marked `!unsafe`. A plain password with `{{`, `{%` or `{#` is a template.

## Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_access_group` | `cassandra` | Inventory group of the Cassandra nodes. |
| `cassandra_access_cqlsh` | `bin/cqlsh` in `cassandra_cqlsh_venv_path` of the first host, else in `/opt/cassandra-cqlsh-venv` | `cqlsh` to run on the first host. |
| `cassandra_access_address` | `cassandra_rpc_address` of the first host, else its default IPv4 address | Address that `cqlsh` connects to. |
| `cassandra_access_port` | `cassandra_native_transport_port` of the first host, else `9042` | CQL port. |
| `cassandra_access_ssl` | `cassandra_ssl_client_encryption_enabled` of the first host, else `false` | Connect with TLS. Without TLS, the passwords cross the network in clear text. |
| `cassandra_access_ssl_ca_file` | `""` | CA chain file on the first host. Required with TLS. |
| `cassandra_access_superuser_name` | `""` | New superuser. Required. Not `cassandra`. |
| `cassandra_access_superuser_password` | `""` | Its password. Required. Keep it in Ansible Vault. |
| `cassandra_access_default_password` | `cassandra` | Password of `cassandra` on a new node. |
| `cassandra_access_disable_default_superuser` | `true` | Take the login and the superuser right away from `cassandra`. |
| `cassandra_access_system_auth_rf_max` | `3` | Most copies of `system_auth` in each datacenter. |
| `cassandra_access_repair` | `true` | Repair `system_auth` after a change of its replication, and while the marker exists. |
| `cassandra_access_repair_marker` | `/var/lib/cassandra-access/system_auth_repair_pending` | File on the first host that marks a repair of `system_auth` as pending. |
| `cassandra_access_nodetool` | `cassandra_home_dir` of each host plus `/bin/nodetool` when the cassandra role ran in the same play, else `nodetool` | `nodetool` to run on each host. A separate play against a tar install needs `/opt/cassandra/bin/nodetool`. |
| `cassandra_access_cache_wait` | `180` | Seconds to wait for a change of a login to take effect. |
| `cassandra_access_keyspaces` | `[]` | Application keyspaces. |
| `cassandra_access_roles` | `readonly`, `readwrite`, `dba`, `security` | Roles without a login. See [Fields of a role](../../docs/roles/cassandra_access.md#fields-of-a-role). The four roles are an opinion. Grants are additive. |
| `cassandra_access_users` | `[]` | Users with a login. See [Fields of a user](../../docs/roles/cassandra_access.md#fields-of-a-user). |

Names of roles, users and keyspaces must match `^[a-z][a-z0-9_]{0,47}\Z`. Keyspace names must not start with `system`.

## The order

1. Run the role with `cassandra_access_disable_default_superuser: false`. It creates the new superuser and prints a warning that `cassandra` still logs in.
2. Switch every tool and agent that logs in as `cassandra` to another login.
3. Check that they work.
4. Run the role again with `cassandra_access_disable_default_superuser: true`.

A run that stops half way can leave the default login active. Run the role again after any failure.

## Testing

```bash
cd roles/cassandra_access
molecule test -s default
```

The scenarios are `default`, `interrupted`, `tls`, `keep-default` and `rejected`. Each one installs Cassandra 5.0.9 on one node in `prepare.yml`, so CI does not test the paths for several nodes.
