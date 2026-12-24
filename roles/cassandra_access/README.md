# cassandra_access

Replaces the default Cassandra superuser `cassandra`, sets the replication of `system_auth`, and creates database roles and users.

A new Cassandra 5.0 node with `PasswordAuthenticator` has the superuser `cassandra` with the password `cassandra`. Any client that reaches port 9042 can log in with it until it is changed. The role creates a new superuser, checks that it logs in, and then takes the login and the superuser right away from `cassandra`.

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

The play runs on every host of the group, but the CQL runs once, with `cqlsh` on the first host. `nodetool` runs on each host, one at a time.

## Requirements

- Cassandra 5.0 with `PasswordAuthenticator` and `CassandraAuthorizer`, as the [cassandra](../../docs/roles/cassandra.md) role sets them
- `cqlsh` on the first host of the group. The cassandra role installs it in `/opt/cassandra-cqlsh-venv`.
- `become: true`. The login files belong to root.
- Every node of the cluster in the inventory group, each with `cassandra_dc`
- `cassandra_jmx_password` when JMX needs a password

## Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_access_group` | `cassandra` | Inventory group of the Cassandra nodes. |
| `cassandra_access_cqlsh` | `{{ cassandra_cqlsh_venv_path \| default('/opt/cassandra-cqlsh-venv') }}/bin/cqlsh` | `cqlsh` to run. |
| `cassandra_access_address` | `{{ cassandra_rpc_address \| default(ansible_default_ipv4.address) }}` | Address that `cqlsh` connects to. |
| `cassandra_access_port` | `{{ cassandra_native_transport_port \| default(9042) }}` | CQL port. |
| `cassandra_access_ssl` | `{{ cassandra_ssl_client_encryption_enabled \| default(false) }}` | Connect with TLS. |
| `cassandra_access_ssl_ca_file` | `""` | CA chain file on the node. Required with TLS. |
| `cassandra_access_superuser_name` | `""` | New superuser. Required. Not `cassandra`. |
| `cassandra_access_superuser_password` | `""` | Its password. Required. Keep it in Ansible Vault. |
| `cassandra_access_default_password` | `cassandra` | Password of `cassandra` on a new node. |
| `cassandra_access_disable_default_superuser` | `true` | Take the login and the superuser right away from `cassandra`. |
| `cassandra_access_system_auth_rf_max` | `3` | Most copies of `system_auth` in each datacenter. |
| `cassandra_access_repair` | `true` | Repair `system_auth` after a change of its replication. |
| `cassandra_access_nodetool` | `{{ cassandra_home_dir }}/bin/nodetool` when the cassandra role ran in the same play, else `nodetool` | `nodetool` to run. A separate play against a tar install needs `/opt/cassandra/bin/nodetool`. |
| `cassandra_access_cache_wait` | `180` | Seconds to wait for a change of a login to take effect. |
| `cassandra_access_keyspaces` | `[]` | Application keyspaces. |
| `cassandra_access_roles` | `readonly`, `readwrite`, `dba`, `security` | Roles without a login: `{name, state, permissions, member_of}`. The four roles are an opinion. Grants are additive. |
| `cassandra_access_users` | `[]` | Users with a login: `{name, password, roles, state}`. |

Names of roles, users and keyspaces must match `^[a-z][a-z0-9_]{0,47}$`. Keyspace names must not start with `system`.

## The order

1. Run the role with `cassandra_access_disable_default_superuser: false`. It creates the new superuser and prints a warning that `cassandra` still logs in.
2. Switch every tool and agent that logs in as `cassandra` to another login. (Opinion: a user with only the rights it needs is better than the new superuser.)
3. Check that they work.
4. Run the role again with `cassandra_access_disable_default_superuser: true`.

## Testing

```bash
cd roles/cassandra_access
molecule test -s default
```

The scenarios are `default`, `interrupted`, `tls`, `keep-default` and `rejected`. Each one installs Cassandra 5.0.9 in `prepare.yml`.
