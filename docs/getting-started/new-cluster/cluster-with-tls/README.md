Course: [new cluster on AxonOps Cloud](../cloud.md)

# Three-node cluster with TLS

Turn on TLS on `cass-01`, then add two servers that use TLS from their first start. Work on one server at a time.

> [!NOTE]
> Parts of this lesson are not verified on a running cluster: ECDSA P-384 node certificates from the `pki` role in the PEM support of Cassandra 5.0 on three nodes, and the `cqlsh` from PyPI with TLS 1.3 and P-384. The checks below show what the settings are meant to do. The output in this lesson is an example and does not come from a run of this course.

## What this lesson covers

- The TLS settings of the `cassandra` role
- Refusing connections without TLS on the client port
- What TLS checks with these settings, and what it does not
- `cqlsh` with TLS
- `serial`: limiting how many servers change at once

## Before starting

The project from [Certificates](../certificates/), with the CA in `pki/` and the certificates on `cass-01`.

Two more new servers are needed, the same size as the first. Connect to each one by hand once, as in [lesson 2](../../02-connect-to-a-server/).

The three servers must reach each other on TCP port 7000, which Cassandra nodes use to talk to each other. Applications connect on port 9042. On a cloud platform this usually needs a firewall or security group rule. Allow 7000 only between the Cassandra servers, and 9042 only from the Cassandra servers and the applications that need it. TLS does not replace these rules: see [What TLS checks here](#what-tls-checks-here).

> [!WARNING]
> This lesson turns on TLS on `cass-01` while it runs. That is safe here only because `cass-01` holds no data and has no clients. On a cluster in use, the restart would cut off every node and client that does not use TLS yet. Turning on TLS on a cluster that is in use needs a conversation with AxonOps support first.

## Files

| File | Purpose |
|---|---|
| [`inventory/hosts.yml`](inventory/hosts.yml) | Adds `cass-02` and `cass-03` |
| [`inventory/group_vars/cassandra.yml`](inventory/group_vars/cassandra.yml) | Changes the seed node and adds the TLS settings |
| [`playbooks/cassandra.yml`](playbooks/cassandra.yml) | Creates the certificates of each node and works on one server at a time |

## Add the servers

In `inventory/hosts.yml`, add the new servers:

```yaml
    cassandra:
      hosts:
        cass-01:
          ansible_host: 192.0.2.21
          node_ip: 10.0.0.21
        cass-02:
          ansible_host: 192.0.2.22
          node_ip: 10.0.0.22
        cass-03:
          ansible_host: 192.0.2.23
          node_ip: 10.0.0.23
```

Check the result. This command only reads the inventory:

```bash
ansible-inventory --graph
```

## Point every node at the same seed

A new node joins a cluster by contacting a **seed** node. Until now each server was its own seed, so three servers would form three separate clusters. Change `cassandra_seeds` in `inventory/group_vars/cassandra.yml`:

```yaml
cassandra_seeds: "{{ hostvars[groups['cassandra'][0]].node_ip }}"
```

`groups['cassandra'][0]` is the first server in the group, and `hostvars` looks up its address. All three nodes now use `cass-01`. For a production cluster, the Apache Cassandra documentation recommends more than one seed per datacenter.

## The TLS settings

Add these lines to the end of `inventory/group_vars/cassandra.yml`, below the certificate settings from lesson 8:

```yaml
# TLS between the nodes, port 7000. The files come from the pki role.
cassandra_ssl_internode_encryption: all
cassandra_ssl_internode_ssl_context_factory: pem
cassandra_ssl_internode_keystore_file: /etc/cassandra/tls/internode.pem
cassandra_ssl_truststore_file: /etc/cassandra/tls/internode-ca.pem
cassandra_ssl_internode_protocol: TLSv1.3

# TLS for clients, port 9042. Connections without TLS are refused.
cassandra_ssl_client_encryption_enabled: true
cassandra_ssl_client_encryption_optional: false
cassandra_ssl_client_ssl_context_factory: pem
cassandra_ssl_client_keystore_file: /etc/cassandra/tls/client.pem
cassandra_ssl_client_truststore_file: /etc/cassandra/tls/client-ca.pem
cassandra_ssl_client_encryption_protocol: TLSv1.3

# Key exchange with the P-384 group only, on both ports.
cassandra_jvm17_server_settings:
  - -Djdk.tls.namedGroups=secp384r1
```

| Variable | Meaning |
|---|---|
| `cassandra_ssl_internode_encryption` | `all` encrypts every connection between nodes. The default is `none` |
| `cassandra_ssl_client_encryption_enabled` | Turns on TLS on the client port |
| `cassandra_ssl_client_encryption_optional` | With `true`, the default of the role, the client port accepts connections with and without TLS. `false` refuses connections without TLS |
| `cassandra_ssl_internode_ssl_context_factory`, `cassandra_ssl_client_ssl_context_factory` | `pem` makes Cassandra read PEM files, the format of the `pki` role. Cassandra 4.1 and later can do this |
| `cassandra_ssl_internode_keystore_file`, `cassandra_ssl_client_keystore_file` | The file with the key, the certificate and its CA that a node shows on each port |
| `cassandra_ssl_truststore_file` | The CAs that a node trusts for other nodes |
| `cassandra_ssl_client_truststore_file` | The CAs for client certificates. Cassandra asks clients for a certificate only with `cassandra_ssl_client_require_client_auth: true`, which this course does not set |
| `cassandra_ssl_internode_protocol`, `cassandra_ssl_client_encryption_protocol` | `TLSv1.3` allows TLS 1.3 only, on Cassandra 5.0. The default `TLS` also allows TLS 1.2 |
| `cassandra_jvm17_server_settings` | Lines for the Java options file of Cassandra on Java 17, which the `java` role installs for Cassandra 5.0 |

`-Djdk.tls.namedGroups=secp384r1` is a Java setting. It limits the key exchange to the P-384 group. With it and `TLSv1.3`, both ports accept only TLS 1.3 with P-384. Every client, driver and tool that connects must support both.

The keys in the PEM files are not encrypted, so no password variable is set. See [Where the keys live](../certificates/#where-the-keys-live).

## TLS policy (opinion)

The settings below are one way to run TLS for Cassandra. They are opinions, not Cassandra requirements. They were checked against the sources below on 2026-12-25. The sources cover the TLS 1.3 row; the other rows follow from lesson 8 or from the course. A company policy comes first: when it says otherwise, change the variables.

| Choice | Setting | Variables |
|---|---|---|
| TLS on both ports from the first start of each node | `all`, `true` | `cassandra_ssl_internode_encryption`, `cassandra_ssl_client_encryption_enabled` |
| No connections without TLS on the client port | `false` | `cassandra_ssl_client_encryption_optional` |
| TLS 1.3 only | `TLSv1.3` | `cassandra_ssl_internode_protocol`, `cassandra_ssl_client_encryption_protocol` |
| Key exchange with P-384 only, the same curve as the keys of lesson 8 | `-Djdk.tls.namedGroups=secp384r1` | `cassandra_jvm17_server_settings` |

Why TLS 1.3 only (opinion): TLS 1.3 removed the older key exchanges and ciphers that TLS 1.2 still allows, so there is less to configure and less to get wrong. A new cluster has no old clients that need TLS 1.2. The cost is that every client must support TLS 1.3.

Why P-384 for the key exchange (opinion): the same reasons as for the keys, in [TLS policy (opinion)](../certificates/#tls-policy-opinion) of lesson 8.

What the source says: RFC 8446 (August 2018), which defines TLS 1.3, says that "Static RSA and Diffie-Hellman cipher suites have been removed", that "all public-key based key exchange mechanisms now provide forward secrecy", and that the list of symmetric algorithms "has been pruned of all algorithms that are considered legacy".

Sources:

- RFC 8446, The Transport Layer Security (TLS) Protocol Version 1.3, section 1.2: <https://www.rfc-editor.org/rfc/rfc8446#section-1.2>
- The sources of lesson 8, for P-384

## What TLS checks here

With these settings, TLS encrypts the traffic on both ports. A client that checks certificates, such as `cqlsh` below, knows that it talks to a node with a certificate from the client CA.

Cassandra itself does not ask the other side for a certificate. That is set by `cassandra_ssl_client_require_client_auth`, which is `false` by default, and on Cassandra 5.0 it also applies between nodes when `cassandra_ssl_internode_require_client_auth` is not set. So any machine that reaches port 7000 can open a TLS connection to a node, as if it were a node itself. The firewall rule that allows port 7000 only between the Cassandra servers is what stops it. Certificates on both sides, called mutual TLS, are not part of this course.

Nothing in this course checks the names in the certificates either. `cassandra_require_endpoint_verification` is `false` by default, and `cqlsh` 6.2.x did not check the host name in the tests of the [`cassandra_access` role](../../../roles/cassandra_access.md#tls). The names from lesson 8 are there for clients that do check them.

## Work on one server at a time

By default Ansible runs each task on every server at once. In Cassandra 5.0, new nodes should join one at a time, and a running cluster must never have all its nodes restarted together. Replace the contents of `playbooks/cassandra.yml` with:

```yaml
---
- name: Install Cassandra
  hosts: cassandra
  become: true
  serial: 1
  any_errors_fatal: true
  pre_tasks:
    # The pki role needs the cassandra user. The cassandra role creates it with the
    # same arguments, so it reports no change later.
    - name: Create the cassandra user
      ansible.builtin.user:
        name: cassandra
        home: /var/lib/cassandra
        shell: /bin/bash
        comment: "Created by Ansible"

    # Creates or renews the certificates of this node. It never creates a CA.
    - name: Create or renew the certificates of this node
      ansible.builtin.import_role:
        name: axonops.axonops.pki
        tasks_from: server
      vars:
        pki_internode_ca_passphrase: "{{ vault_pki_internode_ca_passphrase }}"
        pki_client_ca_passphrase: "{{ vault_pki_client_ca_passphrase }}"
  roles:
    - role: axonops.axonops.java
    - role: axonops.axonops.cassandra
  post_tasks:
    - name: Apply any pending restart now
      ansible.builtin.meta: flush_handlers

    - name: Wait until this node has joined the cluster
      when: not ansible_check_mode
      ansible.builtin.command: /opt/cassandra/bin/nodetool status
      register: ring
      changed_when: false
      until: ring.stdout is search('UN\s+' ~ (node_ip | regex_escape) ~ '\s')
      retries: 60
      delay: 10

    - name: Wait until this node accepts client connections
      when: not ansible_check_mode
      ansible.builtin.wait_for:
        host: "{{ node_ip }}"
        port: 9042
        timeout: 600
```

- `serial: 1` finishes the whole playbook on one server before starting the next.
- `any_errors_fatal: true` stops the run if a server fails, so a mistake affects one node and not three.
- `pre_tasks` run before the roles. The first creates the `cassandra` user, as in lesson 8. The second runs only the node part of the `pki` role, `tasks_from: server`. It creates the certificates of a new node and renews those that are due, before Cassandra starts. It needs only the internode and client passphrases: it never creates a CA, and it stops when one is missing.
- `post_tasks` run after the roles. `flush_handlers` makes any restart happen now, so that the checks that follow see the restarted node.
- The last two tasks wait until the node is `UN` and then until port 9042 accepts a connection. Each waits for up to 10 minutes. The `when` lines skip them during a `--check` preview. `nodetool` uses JMX, which TLS does not change.

> [!WARNING]
> This playbook does not check the other nodes. Before changing a running cluster, check that `nodetool status` shows `UN` for every node. Otherwise a restart can take down a second node.

## Preview the change on cass-01

```bash
ansible-playbook playbooks/cassandra.yml --check --diff --limit cass-01
```

The preview shows the new line in `jvm17-server.options`, and lists `RUNNING HANDLER ... Restart Cassandra`. The task that writes `cassandra.yaml` reports `changed` but shows no diff: the role hides the content of that file, because it can hold keys and passwords.

## Run it

Prepare the new servers, then run the playbook on all three:

```bash
ansible-playbook playbooks/prepare.yml
ansible-playbook playbooks/cassandra.yml
```

The run starts with `cass-01`. It gets the new settings and restarts with TLS on both ports. Then `cass-02` and `cass-03` get their certificates, Java and Cassandra, one after the other, and start with TLS from the first start.

`FAILED - RETRYING: [cass-02]: Wait until this node has joined the cluster` is normal. It means that the node is still starting and Ansible is waiting.

## Check that it works

### The ring

On any of the three servers:

```bash
nodetool status
```

All three lines start with `UN`. An example of the output, not from a run of this course:

```text
--  Address     Load        Tokens  Owns (effective)  Host ID                               Rack
UN  10.0.0.21   127.13 KiB  16      64.7%             e8265e30-567b-4234-ab23-0b6d28cbc701  rack1
UN  10.0.0.22   80.94 KiB   16      59.3%             813367d5-3b64-4782-ab2a-d84351ed76b6  rack1
UN  10.0.0.23   85.97 KiB   16      76.0%             9cc47540-8f53-4805-9cba-a3d4c7bf94d5  rack1
```

The nodes now connect to each other only over TLS, so three `UN` lines are expected only when TLS between the nodes works.

### A CA file for the login user

The checks below run on `cass-02`, and connect to `cass-01`. They need the CA chain of the node, which only `root` and the `cassandra` user can read in `/etc/cassandra/tls`. Copy it to the home folder of the login user:

```bash
ssh ubuntu@192.0.2.22
mkdir -p ~/.cassandra
sudo cat /etc/cassandra/tls/client-ca-chain.pem > ~/.cassandra/client-ca-chain.pem
```

The file holds only CA certificates, which are public. It holds the root CA, which signed both lower CAs, so it can check the certificates on both ports.

### The ports, with openssl

Connect to the client port with TLS 1.3 and the P-384 group:

```bash
openssl s_client -connect 10.0.0.21:9042 -tls1_3 -groups secp384r1 -CAfile ~/.cassandra/client-ca-chain.pem </dev/null
```

The connection is expected to work. The output then holds lines like these, from an OpenSSL test server and not from Cassandra. The cipher can differ:

```text
New, TLSv1.3, Cipher is TLS_AES_256_GCM_SHA384
Verify return code: 0 (ok)
```

Then try what the settings refuse:

```bash
openssl s_client -connect 10.0.0.21:9042 -tls1_2 -CAfile ~/.cassandra/client-ca-chain.pem </dev/null
openssl s_client -connect 10.0.0.21:9042 -tls1_3 -groups prime256v1 -CAfile ~/.cassandra/client-ca-chain.pem </dev/null
openssl s_client -connect 10.0.0.21:9042 -tls1_3 -groups X25519 -CAfile ~/.cassandra/client-ca-chain.pem </dev/null
```

Each one is expected to be refused. The output then holds `Cipher is (NONE)` and an error line with an alert. An example, from an OpenSSL test server and not from Cassandra:

```text
...:error:0A00042E:SSL routines:ssl3_read_bytes:tlsv1 alert protocol version:...
CONNECTED(00000003)
New, (NONE), Cipher is (NONE)
```

`CONNECTED` only means that the network connection opened. The line with `Cipher is (NONE)` shows that TLS was refused.

Repeat the four commands with port 7000 instead of 9042. The expected results are the same. Port 7000 is open between the Cassandra servers only, so run them on a Cassandra server, as here.

### cqlsh

`cqlsh` reads its settings from `~/.cassandra/cqlshrc`. That file does not exist yet, so `cqlsh` connects without TLS. Try it:

```bash
cqlsh 10.0.0.21
```

The client port is expected to refuse it. The error is about the connection, not about a login. An example of the output, not from a run of this course:

```text
Connection error: ('Unable to connect to any servers', {'10.0.0.21:9042': ConnectionShutdown('Connection to 10.0.0.21:9042 was closed')})
```

Now create `~/.cassandra/cqlshrc`:

```bash
cat > ~/.cassandra/cqlshrc <<'EOF'
[connection]
ssl = true

[ssl]
certfile = ~/.cassandra/client-ca-chain.pem
validate = true
EOF
```

- `ssl = true` makes `cqlsh` use TLS. The option `--ssl` does the same for one command.
- `certfile` is the CA chain that checks the certificate of the node. `validate = true` makes the check required.

Log in. `cqlsh` asks for the password when only the user name is given. The password is still `cassandra`:

```bash
cqlsh 10.0.0.21 -u cassandra -e "SELECT cluster_name, release_version FROM system.local"
```

An example of the output, not from a run of this course:

```text
Password:
 cluster_name | release_version
--------------+-----------------
     learning |           5.0.9
```

The default login `cassandra` is still in place. Lesson 10 replaces it, and also stores a copy of the login data on each node.

`cqlsh` on the nodes comes from the `cassandra` role, which installs it from PyPI. Other clients need the same CA chain and support for TLS 1.3 with P-384. Lesson 15 adds an application.

## Run it again

Back on the control node:

```bash
ansible-playbook playbooks/cassandra.yml
```

The recap should show `changed=0` for each node, and no handler should restart Cassandra.

## If something goes wrong

| Symptom | Cause |
|---|---|
| `cass-01` does not come back after the restart | Run `sudo journalctl -u cassandra` and read `/var/log/cassandra/system.log` on `cass-01`. A wrong path in the TLS settings shows up there |
| `Set cassandra_ssl_client_pem_private_key, or set cassandra_ssl_client_keystore_file ...` | A TLS setting is missing or misspelled in `group_vars` |
| A new node never becomes `UN` | Port 7000 is blocked between the servers |
| Each server shows only itself | `cassandra_seeds` still points at the server itself. Fix it, then rebuild the new servers, because separate Cassandra clusters are not merged afterwards |
| `These CA certificates do not exist: ...` | `pki_dir` does not point to the CA of lesson 8, or `pki/` is missing on this control node |
| `cqlsh` reports `certificate verify failed` | `certfile` in `cqlshrc` does not point to `client-ca-chain.pem` |
| `Validation is enabled; SSL transport factory requires a valid certfile` | `cqlshrc` has `validate = true` but no `certfile` |

## Next

Lesson 10 of this course is [Database logins](../database-logins/). The [course page](../cloud.md) lists all lessons.

Further reading: [`cassandra` role, SSL/TLS configuration](../../../roles/cassandra.md#ssltls-configuration), [`pki` role](../../../roles/pki.md), [Ansible: `serial`](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_strategies.html)
