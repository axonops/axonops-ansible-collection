# Cassandra Access Role

## Overview

The `cassandra_access` role replaces the default Cassandra superuser, sets the replication of `system_auth`, and creates database roles and users.

The role:

- creates a new superuser and checks that it logs in
- gives `cassandra` a random password and takes away its login and superuser rights
- sets `NetworkTopologyStrategy` for `system_auth` and repairs it
- creates roles without a login and grants them permissions
- creates users with a login, sets new passwords and grants roles

The role does not use the `community.cassandra` collection, so the collection needs no extra dependency. It runs `cqlsh` from the venv that the [cassandra](cassandra.md) role installs.

## Requirements

- Ansible 2.15 or higher
- Cassandra 4.1 or later with `PasswordAuthenticator` and `CassandraAuthorizer`. The cassandra role sets both by default. Only 5.0.9 is tested. See [Compatibility](#compatibility).
- `cqlsh` on the first host of the group, by default `/opt/cassandra-cqlsh-venv/bin/cqlsh`
- `become: true`. The temporary login files belong to root.
- Every node of the cluster in `cassandra_access_group`, each with `cassandra_dc`
- `cassandra_jmx_password` (and `cassandra_jmx_user`) when JMX needs a password
- Passwords in Ansible Vault (`!vault`) or marked `!unsafe`. See [Passwords](#passwords).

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

The keyspace `orders` must exist before the run. Cassandra refuses a grant on a keyspace, table or role that does not exist, so the role checks them after the login and before any change. See [Before step 2](#before-step-2).

> **Warning:** With the defaults, the run disables the login `cassandra`. Anything that still logs in as `cassandra` breaks: the CQL login of the AxonOps agent, tools and scripts. On a cluster in use, set `cassandra_access_disable_default_superuser: false` first, and follow [The order](#the-order).

## How CQL runs

All CQL runs once, on the first host of `cassandra_access_group`, with `cqlsh`. This holds with `--limit` too: the CQL still runs on the first host of the group, also when that host is not in the play. When the first host has no facts, the role reads its network facts, so that `cassandra_access_address` is still the address of the first host. Each batch of CQL runs as one login:

1. A temporary folder is created in the temp folder of the host, mode `0700`, owner root. Its name starts with `cassandra-access-`.
2. The login goes into `credentials` in that folder, mode `0600`, in the format of `cqlsh --credentials`.
3. `cqlshrc` goes into the same folder, mode `0600`. It holds the TLS settings, or none without TLS.
4. The CQL goes to `cqlsh` on stdin.
5. The folder is removed in an `always` section, also when the batch fails.

No password goes on a command line, into a task name or into a message. The tasks that write a login file, and the `cqlsh` task, have `no_log: true` and `diff: false`. A batch fails when `cqlsh` returns an error code, or when stderr holds `<stdin>:`, the prefix of an error in a statement read from stdin. Reads use `SELECT JSON`, so no table output is parsed. Each read starts with `CONSISTENCY LOCAL_QUORUM`, except the reads before step 2, which use `QUORUM`: the first read of `system_auth.roles`, and the read of the roles, keyspaces and tables that the grants name. They run before the replication is set, and on a new cluster with several datacenters the only copy can be in another datacenter.

The role counts a login as refused only when `cqlsh` reports `AuthenticationFailed` with "Provided username ... and/or password are incorrect" or "... is not permitted to log in". These are the messages of Cassandra 4.1 and 5.0 for a wrong password and for a role without the login right. Any other failure, for example a connection error or "Unable to perform authentication", is not a refusal. The role tries such a login again, then stops with the output of `cqlsh`.

`nodetool` runs on each host of the group, one host at a time, also with `--limit`. When the host has the front door of the [nodetool role](nodetool.md), the role runs `nodetool` through it. See [nodetool and the front door](#nodetool-and-the-front-door). Otherwise, with `cassandra_jmx_password`, the JMX login goes into a temporary file that only root can read, passed with `-u` and `-pwf`, and removed in an `always` section. The role reads `cassandra_access_nodetool`, `cassandra_access_nodetool_wrapper`, `cassandra_access_nodetool_wrapper_path`, `cassandra_jmx_user` and `cassandra_jmx_password` for each host. For all five, the host vars of the node come first: a value set for that host or its group in the inventory wins over the same variable set in the play. This is not the usual precedence of Ansible. The play value is used only for a host that has no value of its own. The two front door settings also read `cassandra_nodetool_wrapper` and `nodetool_wrapper_path` from the host vars of each node when they are not set themselves. Without either, the user is `cassandra` and there is no JMX password. It lets each node have its own JMX login, which the cassandra role reads from the inventory as well.

A run that is killed (Ctrl-C, a lost connection) skips the `always` sections. Its login folder then stays. The next run removes root-owned folders whose names start with `cassandra-access-` from `/tmp` and `/var/tmp` on each host of the group, before any other step. Two runs at the same time against the same cluster are not supported. The cleanup does not tell a killed run from a run in progress, so a second run, for example from another control node, removes the login folders of the first one, and the first one fails.

Before any change, and before any login, the role:

1. checks that `cassandra_access_cqlsh` exists;
2. waits up to 120 seconds for the CQL port;
3. runs `nodetool version` on each host, and stops when a host reports a Cassandra older than 4.1;
4. runs a repair of `system_auth` that an earlier run left pending, when `cassandra_access_repair` is true. With `false`, it prints a warning instead. See [Repair](#repair);
5. clears the auth caches on each host when an earlier run left `cassandra_access_caches_marker`. See [Auth caches](#auth-caches).

A wrong path, a wrong JMX login or an old node fails here, before `system_auth` changes.

### Before step 2

After it finds the login that works, and before it changes `system_auth`, the role reads `system_auth.roles`, `system_schema.keyspaces` and, for each `TABLE` resource, `system_schema.tables`. It stops, and lists what is missing, when:

- a keyspace in `cassandra_access_keyspaces`, or in a `KEYSPACE`, `TABLE` or `ALL FUNCTIONS IN KEYSPACE` resource, does not exist;
- a table in a `TABLE` resource does not exist;
- a role in `member_of` or in a `ROLE` resource neither exists nor is in `cassandra_access_roles`;
- a role in `roles` of a user neither exists nor is in `cassandra_access_roles` or `cassandra_access_users`.

Create the keyspaces and tables before the role runs. A run that stopped here changed nothing. A role or user marked `state: absent` must not be granted anywhere. The check of the settings refuses that before any CQL.

### Waits

| Wait | How long |
|------|----------|
| CQL port | 120 seconds |
| Login of the new superuser, when it fails for another reason than a refusal | 30 seconds, a try every 10 seconds |
| Default login on a new node | 30 seconds, a try every 10 seconds. A new node creates `cassandra` about 10 seconds after the start. |
| Login check of a user, when it fails for another reason than a refusal | 30 seconds, a try every 10 seconds |
| A change of a login, after the auth caches are cleared | `cassandra_access_cache_wait` (default 180 seconds), a try every 10 seconds |

Each try also takes the time of one `cqlsh` run, so a full wait lasts longer than the number in the table. The messages give the number of tries.

## Check mode

In check mode, the role only checks the settings, then prints a warning. It runs no CQL and no `nodetool`, so it does not report what a real run would change.

## Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_access_group` | `cassandra` | Inventory group of the Cassandra nodes. |
| `cassandra_access_cqlsh` | `bin/cqlsh` in `cassandra_cqlsh_venv_path` of the first host, else in `/opt/cassandra-cqlsh-venv` | `cqlsh` to run on the first host. |
| `cassandra_access_address` | `cassandra_rpc_address` of the first host, else its default IPv4 address | Address that `cqlsh` connects to. |
| `cassandra_access_port` | `cassandra_native_transport_port` of the first host, else `9042` | CQL port. |
| `cassandra_access_ssl` | `cassandra_ssl_client_encryption_enabled` of the first host, else `false` | Connect with TLS. |
| `cassandra_access_ssl_ca_file` | `""` | CA chain file on the first host. Required with TLS. |
| `cassandra_access_superuser_name` | `""` | New superuser. Required. Must not be `cassandra`. |
| `cassandra_access_superuser_password` | `""` | Its password. Required. Must differ from `cassandra_access_default_password`. |
| `cassandra_access_default_password` | `cassandra` | Password of `cassandra`. A password other than `cassandra` is a secret: keep it in Ansible Vault. |
| `cassandra_access_disable_default_superuser` | `true` | Take the login and the superuser right away from `cassandra`. |
| `cassandra_access_system_auth_rf_max` | `3` | Most copies of `system_auth` in each datacenter. 1 or more. |
| `cassandra_access_repair` | `true` | Repair `system_auth` after a change of its replication, and while the marker exists. |
| `cassandra_access_repair_marker` | `/var/lib/cassandra-access/system_auth_repair_pending` | File on the first host that marks a repair of `system_auth` as pending. A full path. |
| `cassandra_access_caches_marker` | `/var/lib/cassandra-access/auth_caches_pending` | File on the first host that marks a clear of the auth caches as pending. A full path, not the same as `cassandra_access_repair_marker`. |
| `cassandra_access_nodetool` | `cassandra_home_dir` of each host plus `/bin/nodetool` when the cassandra role ran in the same play, else `nodetool` | `nodetool` to run as root on each host that does not use the front door. |
| `cassandra_access_nodetool_wrapper` | `cassandra_nodetool_wrapper`, else `true` | Run `nodetool` through the front door of the nodetool role on each host where it works. `false` runs `cassandra_access_nodetool` as root. See [nodetool and the front door](#nodetool-and-the-front-door). |
| `cassandra_access_nodetool_wrapper_path` | `nodetool_wrapper_path`, else `/usr/local/bin/nodetool` | Path of the front door. |
| `cassandra_access_cache_wait` | `180` | Seconds to wait for a change of a login to take effect. |
| `cassandra_access_keyspaces` | `[]` | Application keyspaces. |
| `cassandra_access_roles` | see [Example roles](#example-roles) | Roles without a login. See [Fields of a role](#fields-of-a-role). |
| `cassandra_access_users` | `[]` | Users with a login. See [Fields of a user](#fields-of-a-user). |

Names of roles, users and keyspaces must match `^[a-z][a-z0-9_]{0,47}\Z`. Names in `cassandra_access_keyspaces` must not start with `system`. The role puts each name in double quotes in CQL, so a name such as `select` works. The role checks all settings before any CQL runs, and the error names the variable.

The `nodetool` of a tar install is in `/opt/cassandra/bin`, which is not on the path of an Ansible task. When the cassandra role runs in the same play, the role finds it from `cassandra_home_dir`. In a separate play, set `cassandra_access_nodetool: /opt/cassandra/bin/nodetool`.

### nodetool and the front door

In short: when the [nodetool role](nodetool.md) has put its front door on a host, this role runs `nodetool` through it. Otherwise it runs `nodetool` as root, as it always did. When a command fails through the front door, the role stops. It does not try again as root. Setting `cassandra_access_nodetool_wrapper: false` in a play, in the inventory or with `-e` makes it run `nodetool` as root.

The scripts of `nodetool` read files that the Cassandra user can change, such as `cassandra.in.sh` and `jvm*-clients.options`. When root runs them, whoever can change those files can run code as root. The front door runs `nodetool` as the Cassandra user, adds the JMX login itself, and writes a record of each call to syslog. The role then writes no JMX login file. See [nodetool role: security model](nodetool-security.md#the-problem).

The role uses the front door on a host when all of these hold. It checks them once for each host in each run:

1. `cassandra_access_nodetool_wrapper` is `true`.
2. `cassandra_access_nodetool_wrapper_path` is the front door of the nodetool role.
3. The front door and its direct gatekeeper are regular files, not links. root owns them and every folder above them, up to `/`, and neither group nor others can write any of them.

Once the role uses the front door on a host, that choice holds for the whole run. When a command fails through it, the role stops with an error that names the front door. It never runs `nodetool` as root on that host instead. A fall back to root would let anyone who can make the front door fail get the weaker path: the Cassandra user can change the files that `nodetool` reads, and any local user can listen on the JMX port while Cassandra is down.

When the front door is there but check 3 fails, the role prints a warning that names the host, and runs `cassandra_access_nodetool` as root with the JMX login of `cassandra_jmx_user` and `cassandra_jmx_password`. A host without a front door uses them too, with no warning. In both cases the role first checks where `cassandra_access_nodetool` leads. When the path, the `PATH` or a link such as `/usr/bin/nodetool` leads to the front door, the role stops: that is not the real `nodetool`, and a front door that the role does not trust does not run as root. Set `cassandra_access_nodetool` to the full path of the real `nodetool`, for example `/opt/cassandra/bin/nodetool`.

`cassandra_access_nodetool_wrapper` defaults to `cassandra_nodetool_wrapper`, the switch that the `rolling_restart`, `upgrade_agents` and `inspect_cluster` playbooks read, so `cassandra_nodetool_wrapper: false` turns the front door off for both. Set `cassandra_access_nodetool_wrapper: false`, with the full path of the real `nodetool` in `cassandra_access_nodetool`, when the role must run the real `nodetool` as root, for example when the JMX login of the front door is being changed:

```yaml
- name: Cassandra logins and roles, with the real nodetool
  hosts: cassandra
  vars:
    cassandra_access_nodetool_wrapper: false
    cassandra_access_nodetool: /opt/cassandra/bin/nodetool
  roles:
    - axonops.axonops.cassandra_access
```

### Fields of a role

| Field | Required | Default | Description |
|-------|----------|---------|-------------|
| `name` | yes | | Role name. Not `cassandra`, not the new superuser, not a user name. |
| `state` | no | `present` | `absent` drops the role with `DROP ROLE IF EXISTS`. |
| `permissions` | no | `[]` | List of `{permission, resource}` to grant. |
| `member_of` | no | `[]` | Other roles to grant to this role. They may come later in the list. |

`permission` is one of `ALTER`, `AUTHORIZE`, `CREATE`, `DESCRIBE`, `DROP`, `EXECUTE`, `MODIFY`, `SELECT`, `SELECT_MASKED` or `UNMASK`. `SELECT_MASKED` and `UNMASK` exist from Cassandra 5.0.

`resource` is `keyspaces`, which means each keyspace in `cassandra_access_keyspaces`, or one of `ALL KEYSPACES`, `KEYSPACE <name>`, `TABLE <keyspace>.<table>`, `ALL ROLES`, `ROLE <name>`, `ALL FUNCTIONS`, `ALL FUNCTIONS IN KEYSPACE <name>` or `ALL MBEANS`. The role refuses `ROLE cassandra`, `ROLE <new superuser>` and any resource in `system_auth`. Such a grant would let a role change a superuser or read the password hashes.

### Fields of a user

| Field | Required | Default | Description |
|-------|----------|---------|-------------|
| `name` | yes | | User name. Not `cassandra`, not the new superuser, not a role name. |
| `password` | with `state: present` | | Password. Keep it in Ansible Vault. |
| `roles` | no | `[]` | Roles to grant to the user. |
| `state` | no | `present` | `absent` drops the user with `DROP ROLE IF EXISTS`. It needs no password. |

## Passwords

A password must not start or end with a space and must not hold a line break, because `cqlsh` reads it from an INI file.

Keep every password in Ansible Vault:

```bash
ansible-vault encrypt_string --stdin-name vault_orders_app_password
```

A password in plain YAML is a template. With `{{`, `{%` or `{#` in it, Ansible changes the password or fails on the first task that reads it. On ansible-core 2.22.1, the error then shows the line of the vars file, password included, also for a task with `no_log: true`. A value from Ansible Vault, or a value marked `!unsafe`, is not a template:

```yaml
cassandra_access_superuser_password: !unsafe "a{{password"
```

## Why the default login is a risk

A new Cassandra node with `PasswordAuthenticator` creates the superuser `cassandra` with the password `cassandra`. The name and the password are in the [Apache Cassandra documentation](https://cassandra.apache.org/doc/latest/cassandra/managing/operating/security.html#password-authentication). Any client that reaches port 9042 can log in with them, read and change every table, and create new superusers. Firewalls lower the risk but do not remove it. The default login stays until someone changes it.

## The order

Tools and agents that log in as `cassandra` stop working once the role disables it. Change the login in this order:

1. Run the role with `cassandra_access_disable_default_superuser: false`. It creates the new superuser and prints a warning that `cassandra` still logs in.
2. Give each tool and agent that uses `cassandra` a login of its own, with only the rights it needs. Keep the new superuser for administration.
3. Check that each of them still works.
4. Run the role again with `cassandra_access_disable_default_superuser: true`.

The role keeps a safe order inside one run as well. It creates the new superuser, checks that it logs in, and only then disables `cassandra`. On every run, it checks that the login as `cassandra` with `cassandra_access_default_password` is refused, and fails when it still works.

A run that stops half way can leave the default login active until the next run. Run the role again after any failure. The next run finds the new superuser, disables `cassandra` and checks again.

The role first tries the new superuser. When Cassandra refuses that login, it tries `cassandra`. See [Troubleshooting](#troubleshooting) for the messages when neither works.

The role does not change the password of the new superuser. To change it, run `ALTER ROLE` by hand, then set the new password in the vault.

`cassandra` keeps a random password of 40 characters that is never stored. The role disables `cassandra` instead of dropping it. The Apache Cassandra documentation disables it with `ALTER ROLE cassandra WITH SUPERUSER = false AND LOGIN = false`, and a disabled role can be enabled again by a superuser.

## system_auth replication

Cassandra 4.1 and 5.0 keep one copy of `system_auth` by default. When the node that holds a login is down, that login fails.

The role sets `NetworkTopologyStrategy` with one entry for each datacenter. Each datacenter gets `cassandra_access_system_auth_rf_max` copies (default 3), or its number of nodes when it has fewer.

The role counts the nodes from the inventory group, not from the hosts of the play. A run with `--limit` therefore sets the same factor as a full run. The role reads the datacenters of the cluster from `system.local` and `system.peers_v2`, and the datacenters of the inventory from `cassandra_dc` of each host. It fails when the two differ, and names both.

The role reads the current replication from `system_schema.keyspaces`, and runs `ALTER KEYSPACE` only when it differs.

### Repair

With `cassandra_access_repair: true` (the default), the role:

1. writes the marker file `cassandra_access_repair_marker` on the first host, mode `0600`, before it changes the replication. When its folder does not exist, the role creates it with owner root and mode `0700`. A folder that exists keeps its owner and mode;
2. changes the replication;
3. runs `nodetool repair --full system_auth` on each host of the group, one at a time;
4. removes the marker once every host is repaired.

A run that finds the marker repairs every host first, before any login, and then removes the marker. A repair that failed or was interrupted therefore runs again on the next run. It runs before the logins because, after a change of the replication on several nodes, a login can be read from a node that has no copy of it yet, and Cassandra then refuses it as a wrong password.

The marker is on the first host of the group, the host that `groups[cassandra_access_group][0]` names. After a change of the inventory order, the role does not see a marker on the old first host, and the pending repair is lost.

With `cassandra_access_repair: false`, the role writes no marker and runs no repair. When it finds a marker, it prints a warning that a repair is pending. The repair is then left to the operator, on each node, one at a time:

```bash
nodetool repair --full system_auth
```

## Example roles

The four default roles are `readonly`, `readwrite`, `dba` and `security`. Set `cassandra_access_roles` to replace them.

| Role | Rights |
|------|--------|
| `readonly` | `SELECT` on each keyspace in `cassandra_access_keyspaces` |
| `readwrite` | `SELECT` and `MODIFY` on each listed keyspace |
| `dba` | `CREATE` on `ALL KEYSPACES`; `ALTER`, `DROP`, `SELECT` and `MODIFY` on each listed keyspace |
| `security` | `CREATE`, `ALTER`, `DROP`, `AUTHORIZE` and `DESCRIBE` on `ALL ROLES` |

With an empty `cassandra_access_keyspaces`, the four roles exist, but only `dba` and `security` have rights.

A role with `SELECT ON ALL KEYSPACES` reads every application keyspace, also those created later. On Cassandra 5.0.9 in the tests, it could not read `system_auth.roles`, so it did not see the password hashes. See [Results of the tests](#results-of-the-tests).

`dba` keeps `CREATE ON ALL KEYSPACES`, so it can create new keyspaces. Cassandra gives the creator of a keyspace all rights on it.

`security` is in effect a superuser. With `AUTHORIZE ON ALL ROLES`, it can grant itself any role, including a superuser role. On Cassandra 5.0.9 in the tests, a member of `security` granted the new superuser to another role. Give it only to people who may act as a superuser.

Grants are additive. The role grants each permission that is missing, and never revokes one. A permission removed from the list stays until it is revoked by hand:

```sql
REVOKE MODIFY ON KEYSPACE orders FROM readwrite;
```

## Users

For a user with `state: present` (the default), the role:

1. creates the user with `CREATE ROLE IF NOT EXISTS ... WITH PASSWORD = '...' AND LOGIN = true` when it does not exist;
2. tries to log in as the user. When Cassandra refuses the login, it sets the password from the list with `ALTER ROLE ... WITH PASSWORD = '...' AND LOGIN = true`, clears the auth caches and waits until the new password logs in;
3. grants each role in `roles` that the user does not have yet.

The role never reads the stored password hash. A refused test login is how it finds a new password. So any refused login resets the user to the password in the inventory and gives it the login right again, and the run reports a change. A password changed by hand, or a `LOGIN = false` set by hand, is undone on the next run. The inventory must be the only source of these passwords.

The role does not manage superusers as users. It stops before any change when a user in `cassandra_access_users` exists as a superuser role.

Roles are granted, never revoked, like the permissions.

## Logging in by hand

`cqlsh` asks for the password when only the user name is given:

```bash
/opt/cassandra-cqlsh-venv/bin/cqlsh -u dbadmin <address>
```

With client TLS on, add `--ssl`, and point `SSL_CERTFILE` at the CA chain file:

```bash
SSL_CERTFILE=/path/to/ca-chain.pem /opt/cassandra-cqlsh-venv/bin/cqlsh --ssl -u dbadmin <address>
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

After a change of a password, a login right, a role grant or a permission, and after it drops a role or a user, the role runs these commands on each host:

```bash
nodetool invalidatecredentialscache
nodetool invalidaterolescache
nodetool invalidatepermissionscache
```

Then it repeats the login check every 10 seconds until it gives the wanted result, for up to `cassandra_access_cache_wait` seconds (default 180). These `nodetool` commands exist from Cassandra 4.1 (CASSANDRA-16404).

Before each such change, the role writes the marker file `cassandra_access_caches_marker` on the first host, in the same way as the marker of a repair. It removes the marker once the caches of every host are cleared. A run that stops between the change and the end of the clear, for example because `nodetool` fails on one node, leaves the marker. The next run then clears the caches on every host first, before any login. Without it, another node could keep accepting an old password, or the login of `cassandra`, until its cache entry is refreshed. The check that `cassandra` is refused asks only the first host. The marker covers the other nodes.

## TLS

With `cassandra_access_ssl: true`, `cqlsh` connects with TLS and checks the certificate of the node. `cassandra_access_ssl` follows `cassandra_ssl_client_encryption_enabled` by default.

`cassandra_access_ssl_ca_file` is the CA chain file on the first host that signed the node certificates. It is required with TLS. Any CA chain file on the node works. The `pki` role, once it is in the collection, will write one to `/etc/cassandra/tls/client-ca-chain.pem`.

The role writes `cqlshrc` with:

```ini
[connection]
ssl = true

[ssl]
certfile = /etc/cassandra/tls/client-ca-chain.pem
validate = true
```

`cqlsh` reads `SSL_VALIDATE` and `SSL_CERTFILE` from the environment before `cqlshrc`, so the role sets both on the `cqlsh` task.

`validate = true` checks that the CA file signed the node certificate. On Cassandra 5.0.9 with `cqlsh` 6.2.x in the tests, `cqlsh` did not check the host name: a connection by a name that is not in the certificate worked.

## Security notes

- With `cassandra_access_ssl: false`, the passwords of `CREATE ROLE` and `ALTER ROLE` cross the network in clear text, from `cqlsh` to `cassandra_access_address`. The default address is the RPC address of the first host, not `localhost`. Use TLS in production.
- The audit log does not hold the passwords. On Cassandra 5.0.9 in the tests, the audit log was written by `FileAuditLogger` with the categories `DDL`, `DCL`, `AUTH` and `ERROR`.
- With `cassandra_access_disable_default_superuser: true`, every run checks that the login as `cassandra` is refused. So each run writes a failed `AUTH` event for `cassandra` to the audit log.
- The role does not hide a password that Ansible prints in its own error output. See [Passwords](#passwords).

## Troubleshooting

| Message | Cause |
|---------|-------|
| `Neither <superuser> nor cassandra can log in.` | Cassandra refused both logins. The password of the new superuser in the inventory is wrong, and `cassandra` is disabled or has another password. See the next row when `system_auth` replication changed. |
| `Neither <superuser> nor cassandra can log in.` right after a change of the replication of `system_auth` on several nodes | A node without a copy of the login also refuses it. Each run repairs a pending `system_auth` repair before the logins, so run the role again. With `cassandra_access_repair: false`, repair `system_auth` on each node by hand first. |
| `Cassandra refused the login of <superuser>. The login as cassandra failed ...` | The new superuser was refused, and the login as `cassandra` failed for another reason. The message ends with the output of `cqlsh`. |
| `The login of <superuser> failed ... Cassandra refused the login as cassandra.` | The login of the new superuser failed for another reason than a refusal, and `cassandra` was refused. The message ends with the output of `cqlsh`. |
| `<superuser> logs in, but is not a superuser by itself` | The new superuser exists and logs in, but its own row in `system_auth.roles` does not have `is_superuser` true. Its superuser right comes from a granted role, such as `cassandra`, or it has none. Disabling `cassandra` would leave no superuser login, so the role stops before any change. |
| `<superuser> exists, but its login with cassandra_access_superuser_password failed.` | The new superuser exists, with another password, or without the login right. The role stops before any change. |
| `cqlsh on <host> could log in to <address>:<port> neither as <superuser> nor as cassandra ... Cassandra refused neither login.` | No login was refused: the node is down, the address, the port or the TLS settings are wrong, or the cluster could not read `system_auth`. The message ends with the output of `cqlsh`. |
| `Cassandra neither accepted nor refused the login of <user> ...` | The same causes, for the login check of a user. The role stops before it resets the password. |
| `The login as cassandra with cassandra_access_default_password still works after <n> tries` | The auth caches did not clear in time. Check that `nodetool` works on each host, or raise `cassandra_access_cache_wait`. |
| `nodetool <command> failed on <host>` | Wrong `cassandra_access_nodetool`, or a wrong JMX login in `cassandra_jmx_user` and `cassandra_jmx_password`. When the message says that it ran through the front door, the role stopped and did not run `nodetool` as root. Check the system log (tag `nodetool`) and the settings of the nodetool role. To run the real `nodetool` for one run, see [nodetool and the front door](#nodetool-and-the-front-door). |
| `WARNING: <path> on <host> is the nodetool front door, but ...` | The front door is there, but it, its direct gatekeeper or a folder above them is missing, is a link, is not owned by root, or can be changed by the group or by others. The role runs `cassandra_access_nodetool` as root on that host. Run the nodetool role again, or see its troubleshooting. |
| `... leads to <path>, the nodetool front door, and the role does not use the front door on this host` | `cassandra_access_nodetool` is `nodetool` or a link, and it leads to the front door, which the role does not use on that host. Set `cassandra_access_nodetool` to the full path of the real `nodetool`, for example `/opt/cassandra/bin/nodetool`. |
| `Keyspaces that do not exist: ...`, `Tables that do not exist: ...` | Create them before the run, or remove them from the settings. See [Before step 2](#before-step-2). |
| `Roles that neither exist nor are in cassandra_access_roles: ...` | A typo in `roles` of a user, in `member_of` or in a `ROLE` resource. |
| `cassandra_access needs Cassandra 4.1 or later ... nodetool version on <host> reports <version>` | That node runs an older Cassandra. See [Compatibility](#compatibility). |

In the source of Cassandra 4.1.9 and 5.0.6 (`CassandraRoleManager`), Cassandra reads the role `cassandra` at `QUORUM`, and every other role at `auth_read_consistency_level` in `cassandra.yaml`, which defaults to `LOCAL_QUORUM` (CASSANDRA-12988, 4.1). From 4.1, writes use `QUORUM` for `cassandra` and `auth_write_consistency_level`, default `EACH_QUORUM`, for the others. With too many nodes of a datacenter down, a login can fail for that reason alone. The [Apache Cassandra documentation](https://cassandra.apache.org/doc/latest/cassandra/managing/operating/security.html#password-authentication) still names `LOCAL_ONE` for the other roles. That was the read level before 4.1.

When no superuser can log in, the role cannot help. The Apache Cassandra documentation describes the authenticator and authorizer settings in [Security](https://cassandra.apache.org/doc/latest/cassandra/managing/operating/security.html), but it gives no procedure to regain a lost superuser login. This role does not describe one either.

## Limitations

- The role does not change the password of the new superuser.
- The role never revokes a permission or a role.
- Logins with a client certificate are not supported.
- Every Molecule scenario but `two-nodes` has one node, and none has two datacenters. Several datacenters were tested by hand, on Cassandra 5.0.9 with three nodes in two datacenters. CI does not test them.
- CQL runs on the first host of the group, also with `--limit`.
- Check mode only checks the settings.
- One run at a time against a cluster. A second run at the same time removes the login folders of the first.
- The markers of a pending repair and of a pending clear of the caches are on the first host of the group, so a change of the inventory order loses them.
- Cassandra 4.1 or later. Only 5.0.9 is tested.

## Opinions

These choices are opinions of the role, not rules of Cassandra:

- 3 copies of `system_auth` in each datacenter by default.
- The four example roles, their names and their rights.
- Rights on listed keyspaces instead of `ALL KEYSPACES`.
- Disable `cassandra` instead of dropping it.
- Tools and agents get a user with only the rights they need, not the new superuser.
- A CA that signs only Cassandra nodes, because `cqlsh` does not check the host name.

## Compatibility

| Cassandra | Status |
|-----------|--------|
| 5.0 | Tested (5.0.9) |
| 4.1 | Supported, not tested |
| 4.0 | Not supported: no `nodetool invalidatecredentialscache`, `invalidaterolescache` or `invalidatepermissionscache` |
| 3.11 | Not supported: no `system.peers_v2` and none of those `nodetool` commands |

The role runs `nodetool version` on each host before any change, and stops when a host reports a version older than 4.1. A mixed cluster with an older node therefore stops too.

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
| Does the audit log hide the password of `CREATE ROLE`? | Yes. With `FileAuditLogger` and the categories `DDL`, `DCL`, `AUTH` and `ERROR`, `CREATE ROLE` is in the audit log, but none of the passwords that `CREATE ROLE` and `ALTER ROLE` set is. |

## Testing

```bash
cd roles/cassandra_access
molecule test -s default
```

| Scenario | What it checks |
|----------|----------------|
| `default` | New superuser, `cassandra` disabled, `system_auth` replication and repair, the rights of the four roles, a new password, a removed user that is refused at once, no leftover files, idempotence, the questions above |
| `interrupted` | `molecule_admin` exists, `cassandra` still logs in as a superuser, a repair of `system_auth` is pending, and a killed run left its login folder. The run disables `cassandra`, repairs `system_auth`, removes the marker and removes the folder. |
| `tls` | Client TLS 1.3 only, PEM files, P-384 only. A connection without TLS is refused. |
| `keep-default` | `cassandra_access_disable_default_superuser: false` keeps the default login and prints the warning. A role is a member of a role later in the list, and a role is named `select`. |
| `rejected` | Each wrong setting fails before any change, with an error that names it: wrong names, passwords, grants, paths of `cqlsh` and `nodetool`, `cassandra_access_system_auth_rf_max: 0`, wrong marker paths, a granted role that is marked absent, a keyspace, table or role that does not exist, a Cassandra that is too old, a new superuser with another password, a new superuser without its own superuser right (a plain login role, and a role that is a superuser only through `cassandra`), and a user that is a superuser role. A pending repair runs before a run that fails at the logins. A connection error does not count as a refused login, and a failed statement fails the task. |
| `frontdoor` | The host has the front door of the nodetool role. The role runs `version`, the repair and the cache clears through it, with no JMX login file. `cassandra_access_nodetool_wrapper: false` and `cassandra_nodetool_wrapper: false` each make it run the real `nodetool`. So do a direct gatekeeper that the group can change, a folder above it that others can change, and a front door path on a file without the marker of the nodetool role. With `cassandra_access_nodetool: nodetool`, which leads to a front door that the role does not trust, the role stops. When the system log is stopped, `nodetool` fails through the trusted front door, and the role stops without running `nodetool` as root. The front door is used again once it works. |
| `two-nodes` | Two nodes, with long auth caches. A run stopped after it disabled `cassandra` and before it cleared the caches, so the second node still accepts `cassandra`. The next run clears the caches on both nodes first, and the second node refuses `cassandra`. Also: a `cassandra_access_nodetool` that differs per host, `cassandra_dc` set only in play vars, a repair on two nodes, markers in `/var/lib/cassandra`, which keeps its owner and mode, and the front door on the second node only, at a path set in the host vars of that node. CI runs it on `rockylinux9` and `debian12` only. |

Each scenario installs Cassandra 5.0.9 in `prepare.yml`, on one node, or on two for `two-nodes`.

CI checks the output of converge, idempotence, side_effect and verify for every test password and for `PRIVATE KEY`. It sets `COLUMNS` to 10000, so that Molecule does not wrap a line, and with it a password, at the width of the terminal. The `default` scenario runs with `--diff` and `-vvv`.
