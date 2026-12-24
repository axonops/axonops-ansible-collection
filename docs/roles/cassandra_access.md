# Cassandra Access Role

## Overview

The `cassandra_access` role replaces the default Cassandra superuser, sets the replication of `system_auth`, and creates database roles and users.

The role:

- creates a new superuser and checks that it logs in
- gives `cassandra` a random password and takes away its login and superuser rights
- sets `NetworkTopologyStrategy` for `system_auth` and repairs it
- creates roles without a login and grants them permissions
- creates users with a login, sets new passwords and grants roles

The role does not use the `community.cassandra` collection. It runs `cqlsh` from the venv that the [cassandra](cassandra.md) role installs.

## Requirements

- Ansible 2.15 or higher
- Cassandra 5.0 with `PasswordAuthenticator` and `CassandraAuthorizer`. The cassandra role sets both by default.
- `cqlsh` on the first host of the group, by default `/opt/cassandra-cqlsh-venv/bin/cqlsh`
- `become: true`. The temporary login files belong to root.
- Every node of the cluster in `cassandra_access_group`, each with `cassandra_dc`
- `cassandra_jmx_password` (and `cassandra_jmx_user`) when JMX needs a password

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
      - name: orders_report
        password: "{{ vault_orders_report_password }}"
        roles: [readonly]
  roles:
    - axonops.axonops.cassandra_access
```

## How CQL runs

All CQL runs once, on the first host of `cassandra_access_group`, with `cqlsh`. Each batch of CQL runs as one login:

1. A temporary folder is created, mode `0700`, owner root.
2. The login goes into `credentials` in that folder, mode `0600`, in the format of `cqlsh --credentials`.
3. The CQL goes to `cqlsh` on stdin.
4. The folder is removed in an `always` section, also when the batch fails.

No password goes on a command line, into a task name or into a message. Every task that handles a password has `no_log: true` and `diff: false`. A batch fails when `cqlsh` returns an error code, or when stderr holds `<stdin>:`, the prefix of an error in a statement read from stdin. Reads use `SELECT JSON`, so no table output is parsed.

`nodetool` runs on each host of the group, one host at a time. With `cassandra_jmx_password`, the JMX login goes into a temporary file that only root can read, passed with `-u` and `-pwf`, and removed in an `always` section.

## Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_access_group` | `cassandra` | Inventory group of the Cassandra nodes. |
| `cassandra_access_cqlsh` | `{{ cassandra_cqlsh_venv_path \| default('/opt/cassandra-cqlsh-venv') }}/bin/cqlsh` | `cqlsh` to run. |
| `cassandra_access_address` | `{{ cassandra_rpc_address \| default(ansible_default_ipv4.address) }}` | Address that `cqlsh` connects to. |
| `cassandra_access_port` | `{{ cassandra_native_transport_port \| default(9042) }}` | CQL port. |
| `cassandra_access_ssl` | `{{ cassandra_ssl_client_encryption_enabled \| default(false) }}` | Connect with TLS. |
| `cassandra_access_ssl_ca_file` | `""` | CA chain file on the node. Required with TLS. |
| `cassandra_access_superuser_name` | `""` | New superuser. Required. Must not be `cassandra`. |
| `cassandra_access_superuser_password` | `""` | Its password. Required. Must differ from `cassandra_access_default_password`. |
| `cassandra_access_default_password` | `cassandra` | Password of `cassandra` on a new node. |
| `cassandra_access_disable_default_superuser` | `true` | Take the login and the superuser right away from `cassandra`. |
| `cassandra_access_system_auth_rf_max` | `3` | Most copies of `system_auth` in each datacenter. |
| `cassandra_access_repair` | `true` | Run `nodetool repair --full system_auth` after a change of the replication. |
| `cassandra_access_nodetool` | `{{ cassandra_home_dir }}/bin/nodetool` when the cassandra role ran in the same play, else `nodetool` | `nodetool` to run. |
| `cassandra_access_cache_wait` | `180` | Seconds to wait for a change of a login to take effect. |
| `cassandra_access_keyspaces` | `[]` | Application keyspaces. |
| `cassandra_access_roles` | see [Example roles](#example-roles-opinion) | Roles without a login. |
| `cassandra_access_users` | `[]` | Users with a login. |

Names of roles, users and keyspaces must match `^[a-z][a-z0-9_]{0,47}$`. Names in `cassandra_access_keyspaces` must not start with `system`. A password must not start or end with a space and must not hold a line break, because `cqlsh` reads it from an INI file. The role checks all settings before any CQL runs, and the error names the variable.

The `nodetool` of a tar install is in `/opt/cassandra/bin`, which is not on the path of an Ansible task. When the cassandra role runs in the same play, the role finds it from `cassandra_home_dir`. In a separate play, set `cassandra_access_nodetool: /opt/cassandra/bin/nodetool`.

## Why the default login is a risk

A new Cassandra node with `PasswordAuthenticator` creates the superuser `cassandra` with the password `cassandra`. The name and the password are in the Cassandra documentation. Any client that reaches port 9042 can log in with them, read and change every table, and create new superusers. Firewalls lower the risk but do not remove it. The default login stays until someone changes it.

## The order

Tools and agents that log in as `cassandra` stop working once the role disables it. Change the login in this order:

1. Run the role with `cassandra_access_disable_default_superuser: false`. It creates the new superuser and prints a warning that `cassandra` still logs in.
2. Switch every tool and agent that uses `cassandra` to another login. (Opinion: a user with only the rights it needs is better than the new superuser.)
3. Check that each of them still works.
4. Run the role again with `cassandra_access_disable_default_superuser: true`.

The role keeps a safe order inside one run as well. It creates the new superuser, checks that it logs in, and only then disables `cassandra`. On every run, it checks that the login as `cassandra` with `cassandra_access_default_password` is refused, and fails when it still works. A run that stops half way therefore cannot leave the default login active: the next run finds the new superuser, disables `cassandra` and checks again.

The role first tries the new superuser. When that login fails, it tries `cassandra`. When neither works, it fails with:

```text
Neither dbadmin nor cassandra can log in. If the password of dbadmin was changed, set cassandra_access_superuser_password to the current one.
```

The role does not change the password of the new superuser. To change it, run `ALTER ROLE` by hand, then set the new password in the vault.

`cassandra` keeps a random password of 40 characters that is never stored. (Opinion: disable `cassandra` instead of dropping it.)

## system_auth replication

Cassandra 5.0 keeps one copy of `system_auth` by default. When the node that holds a login is down, that login fails.

The role sets `NetworkTopologyStrategy` with one entry for each datacenter. Each datacenter gets `cassandra_access_system_auth_rf_max` copies (default 3), or its number of nodes when it has fewer. (Opinion: 3 copies in each datacenter.)

The role counts the nodes from the inventory group, not from the hosts of the play. A run with `--limit` therefore sets the same factor as a full run. The role reads the datacenters of the cluster from `system.local` and `system.peers_v2`, and the datacenters of the inventory from `cassandra_dc` of each host. It fails when the two differ, and names both.

The role reads the current replication from `system_schema.keyspaces`, and runs `ALTER KEYSPACE` only when it differs. After a change, and with `cassandra_access_repair: true`, it runs `nodetool repair --full system_auth` on each host, one at a time.

## Example roles (opinion)

The four default roles, their names and their rights are an opinion. Set `cassandra_access_roles` to replace them.

| Role | Rights |
|------|--------|
| `readonly` | `SELECT` on each keyspace in `cassandra_access_keyspaces` |
| `readwrite` | `SELECT` and `MODIFY` on each listed keyspace |
| `dba` | `CREATE` on `ALL KEYSPACES`; `ALTER`, `DROP`, `SELECT` and `MODIFY` on each listed keyspace |
| `security` | `CREATE`, `ALTER`, `DROP`, `AUTHORIZE` and `DESCRIBE` on `ALL ROLES` |

`resource: keyspaces` means each keyspace in `cassandra_access_keyspaces`. Any other resource is used as written in CQL: `ALL KEYSPACES`, `KEYSPACE <name>`, `TABLE <keyspace>.<table>`, `ALL ROLES`, `ROLE <name>`, `ALL FUNCTIONS`, `ALL FUNCTIONS IN KEYSPACE <name>` or `ALL MBEANS`. `member_of` lists other roles to grant to the role. With an empty `cassandra_access_keyspaces`, the four roles exist, but only `dba` and `security` have rights.

(Opinion: rights on listed keyspaces instead of `ALL KEYSPACES`.) A role with `SELECT ON ALL KEYSPACES` reads every application keyspace, also those created later. In the tests it could not read `system_auth.roles`, so it does not see the password hashes. See [Results of the tests](#results-of-the-tests).

`dba` keeps `CREATE ON ALL KEYSPACES`, so it can create new keyspaces. Cassandra gives the creator of a keyspace all rights on it.

`security` is in effect a superuser. With `AUTHORIZE ON ALL ROLES`, it can grant itself any role, including a superuser role. Give it only to people who may act as a superuser.

Grants are additive. The role grants each permission that is missing, and never revokes one. A permission removed from the list stays until it is revoked by hand:

```sql
REVOKE MODIFY ON KEYSPACE orders FROM readwrite;
```

A role with `state: absent` is dropped with `DROP ROLE IF EXISTS`.

## Users

Each user in `cassandra_access_users` is `{name, password, roles, state}`. Keep the passwords in Ansible Vault:

```bash
ansible-vault encrypt_string --stdin-name vault_orders_app_password
```

For a user with `state: present` (the default), the role:

1. creates the user with `CREATE ROLE IF NOT EXISTS ... WITH PASSWORD = '...' AND LOGIN = true` when it does not exist;
2. tries to log in as the user. When the login fails, it sets the password from the list with `ALTER ROLE ... WITH PASSWORD = '...' AND LOGIN = true`, clears the auth caches and waits until the new password logs in;
3. grants each role in `roles` that the user does not have yet.

The role never reads the stored password hash. A failed test login is how it finds a new password. Roles are granted, never revoked, like the permissions.

A user with `state: absent` is dropped with `DROP ROLE IF EXISTS`. It needs no password.

## Logging in by hand

`cqlsh` asks for the password when only the user name is given:

```bash
/opt/cassandra-cqlsh-venv/bin/cqlsh -u dbadmin <address>
```

Never put a password on the command line with `-p`. Other users of the host can see it in the process list, and the shell keeps it in its history. For scripts, use a credentials file that only its owner can read:

```ini
[PlainTextAuthProvider]
username = dbadmin
password = <password>
```

```bash
chmod 600 ~/.cassandra/credentials
/opt/cassandra-cqlsh-venv/bin/cqlsh --credentials ~/.cassandra/credentials <address>
```

## Auth caches

Cassandra caches logins, roles and permissions on each node. The cassandra role sets `cassandra_credentials_update_interval` and `cassandra_roles_update_interval` to 1 minute. Without help, a new password or a removed login right takes effect only when the cache entry is refreshed, so the old password can still work for a while.

After a change of a password, a login right, a role grant or a permission, the role runs these commands on each host:

```bash
nodetool invalidatecredentialscache
nodetool invalidaterolescache
nodetool invalidatepermissionscache
```

Then it repeats the login check every 10 seconds until it gives the wanted result, for up to `cassandra_access_cache_wait` seconds (default 180).

## TLS

With `cassandra_access_ssl: true`, `cqlsh` connects with TLS and checks the certificate of the node. `cassandra_access_ssl` follows `cassandra_ssl_client_encryption_enabled` by default.

`cassandra_access_ssl_ca_file` is the CA chain file on the Cassandra node that signed the node certificates, for example `/etc/cassandra/tls/client-ca-chain.pem` from the `pki` role. It is required with TLS.

The role writes `cqlshrc` with:

```ini
[connection]
ssl = true

[ssl]
certfile = /etc/cassandra/tls/client-ca-chain.pem
validate = true
```

`validate = true` checks that the CA file signed the node certificate. The `cqlsh` from PyPI does not check the host name: in the tests, a connection by a name that is not in the certificate worked. (Opinion: use a CA that signs only Cassandra nodes.)

Logins with a client certificate are not supported.

## Compatibility

| Cassandra | Status |
|-----------|--------|
| 5.0 | Tested (5.0.9) |
| 4.1 | Untested |
| 3.11 | Untested |

## Results of the tests

The Molecule scenarios settle these questions on Cassandra 5.0.9, with the `cqlsh` package from PyPI that the cassandra role installs: 6.2.2 on Debian 12 and 6.2.1 on Rocky Linux 9.

| Question | Result |
|----------|--------|
| Does `SELECT ON ALL KEYSPACES` let a role read `salted_hash` from `system_auth.roles`? | No. The read was refused with `Unauthorized`: the role has no `SELECT` permission on `system_auth.roles` or any of its parents. `ALL KEYSPACES` does not cover the tables of `system_auth`. |
| Can the role `security` grant a superuser role? | Yes. As a member of `security`, `GRANT molecule_admin TO <role>` worked. |
| Does a new password take effect at once? | No. After `ALTER ROLE ... WITH PASSWORD`, the old password still logged in. After `nodetool invalidatecredentialscache`, the first try with the old password was refused. |
| Does `LOGIN = false` take effect at once? | No. The login still worked. After `nodetool invalidaterolescache`, the first try was refused. |
| Do the invalidate commands work on 5.0? | Yes. In every run, the login check after the commands gave the wanted result on the first try, so the role did not wait. |
| Does the `cqlsh` from PyPI read the user name and the password from `--credentials`? | Yes, both, from the section `[PlainTextAuthProvider]`. Every scenario logs in this way. The source of `cqlsh` 6.2 also shows that the section name is the class name of the auth provider, that the file is read without interpolation, so `%` in a password is safe, and that spaces at the ends of a value are dropped. `cqlsh` ignores the file, with a warning, when it belongs to another user, or when the group or other users can read it. |
| Does it connect with TLS 1.3 and P-384 only? | Yes. With `TLSv1.3`, `TLS_AES_256_GCM_SHA384` and `-Djdk.tls.namedGroups=secp384r1` on the node, `cqlsh` connected. `openssl s_client` with TLS 1.2, or with TLS 1.3 and P-256, was refused. |
| Does `validate = true` check the host name? | No. It checks that the CA file signed the node certificate. A connection by a name that is not in the certificate worked. Only a trusted CA file protects the connection. |
| What does `cqlsh` return when a statement from stdin fails? | 2, and stderr holds `<stdin>:<line>:` before the error. A failed connection or login returns 1. |
| Does the audit log hide the password of `CREATE ROLE`? | Yes. With `FileAuditLogger` and the `DCL` category, `CREATE ROLE` is in the audit log, but none of the passwords that `CREATE ROLE` and `ALTER ROLE` set is. |

## Testing

```bash
cd roles/cassandra_access
molecule test -s default
```

| Scenario | What it checks |
|----------|----------------|
| `default` | New superuser, `cassandra` disabled, `system_auth` replication and repair, the rights of the four roles, a new password, a removed user, no leftover files, idempotence, the questions above |
| `interrupted` | `molecule_admin` exists and `cassandra` still logs in as a superuser. The run disables `cassandra`. |
| `tls` | Client TLS 1.3 only, PEM files, P-384 only. A connection without TLS is refused. |
| `keep-default` | `cassandra_access_disable_default_superuser: false` keeps the default login and prints the warning. |
| `rejected` | Each wrong setting fails before any CQL runs, and a failed statement fails the task. |

CI checks the output of converge, which runs with `--diff` and `-vvv`, for the test passwords and for `PRIVATE KEY`.
