Course: [new cluster on AxonOps Cloud](../cloud.md)

# Database logins

Replace the default login `cassandra`, store a copy of the login data on every node, and create example roles and users.

> [!NOTE]
> Parts of this lesson are not verified on a running cluster. The tests of the `cassandra_access` role use one node, so its steps for three nodes are not tested. This lesson has not been run from start to end. The output in this lesson is an example and does not come from a run of this course.

## What this lesson covers

- Why the default login `cassandra` is a risk
- The order in which to replace it
- A copy of the login data on each node: the replication of `system_auth`
- Example roles, and users that get them
- Logging in by hand without a password on the command line

## Before starting

The project from [Three-node cluster with TLS](../cluster-with-tls/), with three nodes that show `UN` in `nodetool status`.

The checks of lesson 9 left a CA file and `~/.cassandra/cqlshrc` in the home folder of `ubuntu` on `cass-02`. The commands in this lesson that run on a node run there.

The collection must be the version named in [What is needed](../cloud.md#what-is-needed). Version 0.9.0 has no `cassandra_access` role.

## Files

| File | Purpose |
|---|---|
| [`playbooks/database-logins.yml`](playbooks/database-logins.yml) | Replaces the default login, sets the replication of `system_auth`, and creates the roles and users |
| [`inventory/group_vars/all/vault.yml.example`](inventory/group_vars/all/vault.yml.example) | Adds the passwords of the new superuser and of three users |

## Why the default login is a risk

A new Cassandra node with password logins creates the superuser `cassandra`, with the password `cassandra`. The name and the password are in the Apache Cassandra documentation. Any client that reaches port 9042 can log in with them, read and change every table, and create new superusers. TLS from lesson 9 encrypts that login. It does not stop it. Firewalls lower the risk but do not remove it. The default login stays until someone changes it.

## The order

A login that is disabled breaks everything that still uses it: the CQL login of an agent, tools and scripts. The [`cassandra_access` role](../../../roles/cassandra_access.md#the-order) therefore replaces it in this order:

1. Create a new superuser, and check that it logs in.
2. Switch every tool and agent that uses `cassandra` to another login.
3. Check that each of them still works.
4. Disable `cassandra`.

On a cluster in use, steps 1 and 4 are two runs of the role. The first run sets `cassandra_access_disable_default_superuser: false`, which keeps `cassandra` and prints a warning. The second run, after steps 2 and 3, uses the default `true`.

In this course nothing logs in as `cassandra` yet. No application exists, and the agents come in lesson 13. So one run does all four steps. Within one run the role keeps the same order: it creates the new superuser, checks that it logs in, and only then disables `cassandra`.

> [!WARNING]
> Turning on database logins, or replacing the default login, on a cluster that is in use needs a conversation with AxonOps support first.

The role disables `cassandra` and does not drop it. It gives `cassandra` a random password of 40 characters that is never stored, and takes away its login and superuser rights. On every later run it checks that the login as `cassandra` with the password `cassandra` is refused, and fails when it still works.

## A copy of the login data on each node

A keyspace is a group of tables that share one rule for how many copies are stored. Cassandra keeps logins, roles and rights in a keyspace named `system_auth`. Cassandra 5.0 keeps one copy of it by default. When the node that holds a login is down, that login fails.

The role sets `system_auth` to three copies in each datacenter, or the number of nodes in a datacenter that has fewer. Here that is three copies in `dc1`, one on each node. Then it runs `nodetool repair --full system_auth` on each node, one at a time, which copies the existing data to the other nodes.

The course for a new cluster with a self-hosted AxonOps server does this by hand in [lesson 6](../../06-three-node-cluster/#copy-the-login-data-to-every-node). This course skipped that lesson, and the role does the same work here.

## Example roles (opinion)

The `cassandra_access` role creates four roles without a login. Users get their rights through these roles. The roles, their names and their rights are opinions of the role, not Cassandra requirements. A company policy comes first: when it says otherwise, set `cassandra_access_roles` to other roles.

| Role | Rights | User in this lesson |
|---|---|---|
| `readonly` | `SELECT` on each keyspace in `cassandra_access_keyspaces` | `shop_report` |
| `readwrite` | `SELECT` and `MODIFY` on each listed keyspace | `shop_app` |
| `dba` | `CREATE` on `ALL KEYSPACES`; `ALTER`, `DROP`, `SELECT` and `MODIFY` on each listed keyspace | `ops_dba` |
| `security` | `CREATE`, `ALTER`, `DROP`, `AUTHORIZE` and `DESCRIBE` on `ALL ROLES` | None |

- Rights on listed keyspaces, instead of `ALL KEYSPACES`, are an opinion of the role. A role then reads and changes only the keyspaces it was meant for. The list is `cassandra_access_keyspaces`. This course lists one example keyspace, `shop`.
- `dba` keeps `CREATE` on `ALL KEYSPACES`, so it can create new keyspaces. Cassandra gives the creator of a keyspace all rights on it.
- `security` is in effect a superuser. With `AUTHORIZE` on `ALL ROLES`, it can grant itself any role, including a superuser role. In the tests of the role on Cassandra 5.0.9, a member of `security` granted the new superuser to another role. Give it only to people who may act as a superuser. This course gives it to nobody.
- Grants are additive. The role grants each right that is missing, and never revokes one. A right removed from the list stays until it is revoked by hand. See [Example roles](../../../roles/cassandra_access.md#example-roles).

Why three copies of `system_auth` (opinion): with three copies, a login still works when one node of three is down. The Apache Cassandra documentation names 3 to 5 copies in each datacenter as best practice.

What the source says: the Apache Cassandra documentation on security tells operators to create another superuser and to disable the default one, with `ALTER ROLE cassandra WITH SUPERUSER = false AND LOGIN = false`. For `system_auth` it says: "Best practice is to configure a replication factor of 3 to 5 per-DC." The text was compared with the page on 2026-12-25.

Sources:

- Apache Cassandra, Security: <https://cassandra.apache.org/doc/latest/cassandra/managing/operating/security.html>
- The opinions of the role, in [Opinions](../../../roles/cassandra_access.md#opinions) of the `cassandra_access` role documentation

## Add the passwords

The passwords go in the encrypted file from lesson 7, next to the three passphrases of lesson 8. Open it:

```bash
ansible-vault edit inventory/group_vars/all/vault.yml
```

Keep the three lines that are there, and add four lines at the end:

```yaml
vault_cassandra_superuser_password: "ReplaceWithALongRandomPassword4"
vault_shop_report_password: "ReplaceWithALongRandomPassword5"
vault_shop_app_password: "ReplaceWithALongRandomPassword6"
vault_ops_dba_password: "ReplaceWithALongRandomPassword7"
```

The whole file is in [`vault.yml.example`](inventory/group_vars/all/vault.yml.example). Save and close the editor. `ansible-vault edit` encrypts the file again.

Make each password long and random, for example 32 letters and digits from a password manager, and store a copy there too. The checks below need them. Leave out symbols and spaces: Ansible reads `{{`, `{%` and `{#` in a value as a template, and `cqlsh` drops spaces at the ends of a password. See [Passwords](../../../roles/cassandra_access.md#passwords).

## Create the example keyspace

The role grants rights on the keyspaces in `cassandra_access_keyspaces`, but it does not create them. Cassandra refuses a grant on a keyspace that does not exist, so `shop` must exist before the run. Create it now, as `cassandra`, which still logs in. Log in to `cass-02`, if the session of lesson 9 is closed, with `ssh ubuntu@192.0.2.22`. Then:

```bash
cqlsh 10.0.0.21 -u cassandra -e "CREATE KEYSPACE IF NOT EXISTS shop WITH replication = {'class': 'NetworkTopologyStrategy', 'dc1': 3}; CREATE TABLE IF NOT EXISTS shop.orders (id int PRIMARY KEY, item text);"
```

`cqlsh` asks for the password, which is still `cassandra`. The keyspace `shop` stores three copies of each row in `dc1`. The table `shop.orders` is for the checks below.

A password must never go on the command line, with `-p` or in any other way. Other users of the server can see the command line in the process list, and the shell keeps it in its history. When `cqlsh` gets only the user name, it asks for the password.

## The playbook

Create `playbooks/database-logins.yml`:

```yaml
---
- name: Database logins
  hosts: cassandra
  become: true
  vars:
    # The new superuser. Its password comes from the encrypted file.
    cassandra_access_superuser_name: dbadmin
    cassandra_access_superuser_password: "{{ vault_cassandra_superuser_password }}"

    # cqlsh connects with TLS and checks the certificate of the node with this CA chain.
    cassandra_access_ssl: true
    cassandra_access_ssl_ca_file: /etc/cassandra/tls/client-ca-chain.pem

    # The nodetool of the tar install. It is not on the path of an Ansible task.
    cassandra_access_nodetool: /opt/cassandra/bin/nodetool

    # The keyspaces that the example roles get rights on.
    cassandra_access_keyspaces:
      - shop

    # One user for each example role, except security.
    cassandra_access_users:
      - name: shop_report
        password: "{{ vault_shop_report_password }}"
        roles: [readonly]
      - name: shop_app
        password: "{{ vault_shop_app_password }}"
        roles: [readwrite]
      - name: ops_dba
        password: "{{ vault_ops_dba_password }}"
        roles: [dba]
  roles:
    - role: axonops.axonops.cassandra_access
```

| Variable | Meaning |
|---|---|
| `cassandra_access_superuser_name`, `cassandra_access_superuser_password` | The new superuser and its password. The name must not be `cassandra` |
| `cassandra_access_ssl` | Connect with TLS. The client port refuses connections without TLS since lesson 9. The default follows `cassandra_ssl_client_encryption_enabled`, which is already `true`. The line makes it visible |
| `cassandra_access_ssl_ca_file` | The CA chain on the node that checks the certificate of the node. Required with TLS. The `pki` role wrote it in lesson 9 |
| `cassandra_access_nodetool` | The `nodetool` that the role runs on each node. In a play without the `cassandra` role, the role needs the full path |
| `cassandra_access_keyspaces` | The keyspaces that the example roles get rights on |
| `cassandra_access_users` | Users with a login, each with a password and the roles it gets |

- The play names all three nodes. All CQL runs once, on the first node of the group, `cass-01`, with the `cqlsh` that the `cassandra` role installed there. Only `nodetool` runs on each node, one node at a time.
- No password goes on a command line. The role writes the login to a temporary file that only root can read, passes the CQL to `cqlsh` on its input, and removes the file at the end. The tasks that handle passwords hide their output.
- The settings are in the play, because only this role reads them. All variables are in the [`cassandra_access` role documentation](../../../roles/cassandra_access.md#variables).

In this course, `nodetool` on the nodes needs no JMX password yet. Lesson 11 adds one. The role then reads it from the same settings as the `cassandra` role.

## Run it

Back on the control node:

```bash
ansible-playbook playbooks/database-logins.yml
```

Ansible asks for the vault password. The `nodetool` tasks run on each node and show it after an arrow, for example `cass-01 -> cass-02`. The recap shows `failed=0`.

## Check that it works

The checks run on `cass-02`, as `ubuntu`. Each `cqlsh` command asks for a password. To see the passwords, run `ansible-vault view inventory/group_vars/all/vault.yml` on the control node, or take them from the password manager.

### The default login is refused

```bash
cqlsh 10.0.0.21 -u cassandra
```

Enter `cassandra` at the password prompt. The login is expected to be refused. An example of the output, not from a run of this course:

```text
Password:
Connection error: ('Unable to connect to any servers', {'10.0.0.21:9042': AuthenticationFailed('Failed to authenticate to 10.0.0.21:9042: Error from server: code=0100 [Bad credentials] message="Provided username cassandra and/or password are incorrect"')})
```

### The new superuser

```bash
cqlsh 10.0.0.21 -u dbadmin -e "LIST ROLES"
```

The output lists nine roles: `cassandra`, `dbadmin`, the four example roles and the three users. Expected values:

| Role | `super` | `login` |
|---|---|---|
| `cassandra` | `False` | `False` |
| `dbadmin` | `True` | `True` |
| `readonly`, `readwrite`, `dba`, `security` | `False` | `False` |
| `shop_report`, `shop_app`, `ops_dba` | `False` | `True` |

`cassandra` is still there, without its rights. `dbadmin` is the only superuser.

### A copy on each node

```bash
nodetool status system_auth
```

The `Owns (effective)` column shows `100.0%` for each of the three nodes: each node holds a full copy of `system_auth`. An example of the output, not from a run of this course:

```text
--  Address     Load        Tokens  Owns (effective)  Host ID                               Rack
UN  10.0.0.21   190.42 KiB  16      100.0%            e8265e30-567b-4234-ab23-0b6d28cbc701  rack1
UN  10.0.0.22   151.07 KiB  16      100.0%            813367d5-3b64-4782-ab2a-d84351ed76b6  rack1
UN  10.0.0.23   148.55 KiB  16      100.0%            9cc47540-8f53-4805-9cba-a3d4c7bf94d5  rack1
```

### The rights of each role

`shop_report` has the role `readonly`. It can read, and it cannot write:

```bash
cqlsh 10.0.0.21 -u shop_report -e "SELECT * FROM shop.orders"
cqlsh 10.0.0.21 -u shop_report -e "INSERT INTO shop.orders (id, item) VALUES (1, 'book')"
```

The `SELECT` is expected to work, with `(0 rows)`. The `INSERT` is expected to be refused. An example of the output, not from a run of this course:

```text
<stdin>:1:Unauthorized: Error from server: code=2100 [Unauthorized] message="User shop_report has no MODIFY permission on <table shop.orders> or any of its parents"
```

`shop_app` has the role `readwrite`. It can write, and it cannot create a table:

```bash
cqlsh 10.0.0.21 -u shop_app -e "INSERT INTO shop.orders (id, item) VALUES (1, 'book')"
cqlsh 10.0.0.21 -u shop_app -e "CREATE TABLE shop.notes (id int PRIMARY KEY, note text)"
```

The `INSERT` is expected to work. The `CREATE TABLE` is expected to be refused. An example of the message, not from a run of this course: `User shop_app has no CREATE permission on <keyspace shop> or any of its parents`.

`ops_dba` has the role `dba`. It can create and drop a table, and it cannot create a role:

```bash
cqlsh 10.0.0.21 -u ops_dba -e "CREATE TABLE shop.notes (id int PRIMARY KEY, note text)"
cqlsh 10.0.0.21 -u ops_dba -e "DROP TABLE shop.notes"
cqlsh 10.0.0.21 -u ops_dba -e "CREATE ROLE extra WITH LOGIN = false"
```

The first two are expected to work. The third is expected to be refused. An example of the message, not from a run of this course: `User ops_dba has no CREATE permission on <all roles> or any of its parents`.

### A login with one node stopped

Stop Cassandra on `cass-03`. In a second terminal:

```bash
ssh ubuntu@192.0.2.23
sudo systemctl stop cassandra
```

Back on `cass-02`, log in again:

```bash
cqlsh 10.0.0.21 -u shop_report -e "SELECT * FROM shop.orders"
```

The login is expected to work. Cassandra reads a login from two of the three copies, and two nodes are still up. Then start `cass-03` again, on `cass-03`:

```bash
sudo systemctl start cassandra
```

Wait until `nodetool status` shows `UN` for all three nodes before going on.

## Run it again

Back on the control node:

```bash
ansible-playbook playbooks/database-logins.yml
```

The recap should show `changed=0`. The superuser, the replication, the roles and the users are already as the playbook says.

Every run checks that the login as `cassandra` is refused. So every run writes a failed login for `cassandra`, which shows in the audit log of Cassandra when it is on.

## Logging in from now on

- `cqlsh -u <name>` asks for the password. Never add `-p`.
- Tools and agents get a user with only the rights they need, not `dbadmin` (opinion of the role). People who work on the cluster can get a user each in the same way (opinion): add them to `cassandra_access_users`, with a password in the encrypted file, and run the playbook.
- For a script that must log in without a prompt, the role documentation shows a credentials file that only its owner can read: see [Logging in by hand](../../../roles/cassandra_access.md#logging-in-by-hand).
- On every run the role tries to log in as each user in `cassandra_access_users`. When the login is refused, it sets the password from the encrypted file again and gives the login right back. So a password or a `LOGIN = false` set by hand is undone on the next run. To change a password, change it in the encrypted file and run the playbook.
- The role does not change the password of `dbadmin`. To change it, run `ALTER ROLE` by hand, then set the new password in the encrypted file.

## If something goes wrong

| Message | Cause |
|---|---|
| `'vault_cassandra_superuser_password' is undefined` | The name in the encrypted file differs, or the line is missing |
| `cassandra_access_ssl_ca_file must be set when cassandra_access_ssl is true.` | The CA line is missing from the playbook |
| `cqlsh on cass-01 could log in to ... neither as dbadmin nor as cassandra ... Cassandra refused neither login.` | No login was refused: a node is down, or the TLS settings are wrong. The message ends with the output of `cqlsh` |
| `Neither dbadmin nor cassandra can log in.` | The password of `dbadmin` in the encrypted file is wrong, and `cassandra` is already disabled |
| `nodetool version failed on ...` | `cassandra_access_nodetool` is wrong. After lesson 11, the JMX password in the settings is wrong |
| The run fails at the grants, with an error from `cqlsh` that names the keyspace `shop` | The keyspace `shop` was not created before the run |
| `The cluster has the datacenters ..., but the hosts of cassandra have ...` | `cassandra_dc` in `group_vars` differs from the datacenter of the nodes |

A run that stops half way can leave `cassandra` active. Run the playbook again after any failure. More messages are in [Troubleshooting](../../../roles/cassandra_access.md#troubleshooting) of the role documentation.

## Next

Lesson 11 of this course is [JMX and nodetool](../jmx-and-nodetool/). The [course page](../cloud.md) lists all lessons.

Further reading: [`cassandra_access` role](../../../roles/cassandra_access.md), [Apache Cassandra: Security](https://cassandra.apache.org/doc/latest/cassandra/managing/operating/security.html)
