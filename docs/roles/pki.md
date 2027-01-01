# pki Role

## Overview

The `pki` role creates a private CA and the TLS certificates of Cassandra nodes. It renews the node certificates each time the play runs and a renewal is due.

The role:

- creates a root CA, an internode CA and a client CA on the CA host, and an optional AxonOps CA
- creates a key on each node; the key never leaves the node
- sends only a signing request to the CA host and copies only the signed certificate back
- checks each signing request on the CA host before it signs
- writes PEM files that the [cassandra](cassandra.md) role reads in file mode
- never replaces a CA whose `ca.crt` exists, and never makes a new key for it
- creates the CA files and truststores for an application with `tasks_from: client` and the playbook `axonops.axonops.issue_client_certificate`, see [Files for an application](#files-for-an-application)

The role uses only `ansible.builtin` and `community.crypto` modules. It does not install, configure or restart Cassandra.

## Requirements

- Ansible 2.17 or higher
- The `community.crypto` collection. It is a dependency of this collection. The role is tested with version 3.7.0. Older versions are not tested.
- The Python `cryptography` library on the CA host. The Python that runs Ansible usually has it.
- The `cassandra` user and group on each node, before the role runs. See [The cassandra user](#the-cassandra-user).
- Root on the nodes (`become: true`).
- Write access to `pki_dir` on the CA host for the user that runs the CA tasks. With `pki_ca_become: false` this is the Ansible user.
- For `tasks_from: client` only: Java with `keytool` on `pki_keytool_host`, the first Cassandra node by default. The tests use Zulu 17 from the [java](java.md) role.
- Supported platforms of the nodes: Rocky Linux / RHEL 9 and 10, Ubuntu 22.04 / 24.04 / 26.04, Debian 12 / 13

The role installs `python3-cryptography` on each node. Set `pki_install_dependencies: false` to skip this. On a node that holds files from an earlier run, the role installs it before its checks, because it reads those files with it.

## Example playbook

```yaml
- name: Certificates for Cassandra
  hosts: cassandra
  become: true
  vars:
    pki_dir: /srv/pki/cassandra
    pki_root_ca_passphrase: "{{ vault_pki_root_ca_passphrase }}"
    pki_internode_ca_passphrase: "{{ vault_pki_internode_ca_passphrase }}"
    pki_client_ca_passphrase: "{{ vault_pki_client_ca_passphrase }}"
  roles:
    - role: axonops.axonops.pki
```

Keep the passphrases in Ansible Vault. See [CA keys and passphrases](#ca-keys-and-passphrases) for which passphrase each run needs.

To run only the node part when the CAs exist:

```yaml
- name: Renew the node certificates
  hosts: cassandra
  become: true
  tasks:
    - name: Renew the node certificates
      ansible.builtin.include_role:
        name: axonops.axonops.pki
        tasks_from: server
      vars:
        pki_dir: /srv/pki/cassandra
        pki_internode_ca_passphrase: "{{ vault_pki_internode_ca_passphrase }}"
        pki_client_ca_passphrase: "{{ vault_pki_client_ca_passphrase }}"
```

`tasks_from: server` never creates a CA. It stops when a CA certificate is missing.

## What the role creates

### On the CA host

The CA host is `pki_ca_host`, `localhost` by default. All CA tasks and all signing run there. The files live under `pki_dir`:

| File | What it is |
|------|------------|
| `root/ca.key`, `root/ca.crt` | Root CA. Signs the lower CAs only. |
| `internode/ca.key`, `internode/ca.crt` | Internode CA, signed by the root. Signs the certificates that nodes use between each other. |
| `client/ca.key`, `client/ca.crt` | Client CA, signed by the root. Signs the certificates that nodes show to clients. |
| `axonops/ca.key`, `axonops/ca.crt` | AxonOps CA, signed by the root. Only with `pki_axonops_ca_enabled: true`. The role issues no certificate from it yet. |

Folders are mode `0700`, CA keys `0600`, CA certificates `0644`. Each CA key is a PKCS#8 key, encrypted with the passphrase of that CA.

The root CA can sign lower CAs (`pathlen:1`). The lower CAs can sign node certificates only (`pathlen:0`).

### On each node

The files live under `pki_server_dir`, `/etc/cassandra/tls` by default. Each entry of `pki_server_certificates` gives one set of files. With the default list:

| File | Content | Owner and mode |
|------|---------|----------------|
| `internode.d/10-key.pem` | Key of the internode certificate (PKCS#8, not encrypted) | `pki_server_owner` (default `cassandra`), `pki_server_key_mode` (default `0600`) |
| `internode.d/20-cert.pem` | Internode certificate, for server and client authentication | `root`, `pki_server_cert_mode` (default `0644`) |
| `internode.d/30-chain.pem` | Internode CA certificate | `root`, `pki_server_cert_mode` |
| `internode.pem` | Key, certificate and chain in one file | `pki_server_owner`, `pki_server_key_mode` |
| `client.d/...`, `client.pem` | The same for the certificate that clients see, for server authentication only | as above |
| `internode-ca.pem` | Internode CA, then `pki_internode_extra_trusted_cas` | `root`, `pki_server_cert_mode` |
| `client-ca.pem` | Client CA, then `pki_client_extra_trusted_cas` | `root`, `pki_server_cert_mode` |
| `client-ca-chain.pem` | Client CA, the root CA, then `pki_client_extra_trusted_cas` | `root`, `pki_server_cert_mode` |

The group of all node files is `pki_server_group` (default `cassandra`). Only the files that hold a key belong to `pki_server_owner`. root owns the certificates, the trust files and the folders, so Cassandra can read them but not change them. The `<name>.d` folders are owned by `root`, mode `0750`. `pki_server_dir` is owned by `root` and `pki_server_group`, mode `0750`. When `/etc/cassandra` does not exist, the role creates it as `root:root`, mode `0755`.

The role builds `<name>.pem` on the node with `ansible.builtin.assemble`. Before that, it sets the owner and key mode on the file, so the new file is never readable by others. `assemble` writes the file with an atomic move, so Cassandra never reads a half-written file.

### Which file is for what

| File | Used for |
|------|----------|
| `internode.pem` | The key and certificate of a node towards other nodes (`cassandra_ssl_internode_keystore_file`) |
| `internode-ca.pem` | The CAs a node trusts for other nodes (`cassandra_ssl_truststore_file`) |
| `client.pem` | The key and certificate that a node shows to clients (`cassandra_ssl_client_keystore_file`) |
| `client-ca.pem` | The CAs a node trusts for client certificates (`cassandra_ssl_client_truststore_file`). Needed only when clients log in with certificates. |
| `client-ca-chain.pem` | The CAs that `cqlsh` and other clients on the node trust, to check the certificate of the node |

The role writes `client-ca-chain.pem` to the nodes only. A `cqlsh` on another host needs a copy of it.

The trust files are plain PEM files with one or more CA certificates. A later CA change can add a second CA to them without a change of format.

The files in `pki_internode_extra_trusted_cas` and `pki_client_extra_trusted_cas` must hold certificates only. A file with a private key, or with no certificate, stops the role before any change.

### Subject alternative names

`pki_server_san` is `DNS:<inventory_hostname>`, then `IP:` with the default IPv4 address of the node, then `pki_server_extra_san`. An inventory name that is an address goes in as `IP:` only.

The role compares the names in the certificate with `pki_server_san` on each run. OpenSSL prints an IPv6 address in its short lowercase form, for example `IP:fd00::1`. Write IPv6 addresses in that form. In any other form, such as `IP:fd00:0:0:0:0:0:0:1`, the name would never match the certificate. The role therefore checks the form of each IPv6 name before any change, and stops with the form to use.

## The cassandra user

The role needs the `cassandra` user and group before it runs. It never creates them. When the user or group is missing, the role stops with a message that points to this section.

The [cassandra](cassandra.md) role creates the user when it installs Cassandra, so the `pki` role usually runs after the `cassandra` role. To run the `pki` role first, create the user in a pre-task with the same arguments as the `cassandra` role. The `cassandra` role then reports no change later. The group comes with the user.

```yaml
- name: Certificates for Cassandra
  hosts: cassandra
  become: true
  pre_tasks:
    - name: Create the cassandra user
      ansible.builtin.user:
        name: cassandra
        home: /var/lib/cassandra
        shell: /bin/bash
        comment: "Created by Ansible"
  roles:
    - role: axonops.axonops.pki
```

## Where the CA lives

`pki_dir` defaults to `{{ playbook_dir }}/pki`, so it moves with the playbook. In production a fixed absolute path is safer (opinion). `pki_dir` must be an absolute path, or the role stops.

The role creates the CAs that have no `ca.crt` in `pki_dir`. A wrong or empty `pki_dir` would then lead to new CAs that no node trusts. To prevent this, the role checks `pki_server_dir/internode-ca.pem` on the nodes before it creates the root, internode or client CA. When a node already has that file, the role stops and creates nothing. The AxonOps CA does not count: no node trusts it, so it can be added to a running tree without `pki_allow_new_ca`. Set `pki_allow_new_ca: true` to create the new CAs anyway, for example after a planned removal of a lost CA.

All CA work happens on one host, `pki_ca_host`. The role does not copy `pki_dir` to other hosts.

## CA keys and passphrases

`ca.key` and `ca.crt` of a CA belong together. A CA exists when its `ca.crt` exists.

- When both files are missing, the role creates the CA.
- When `ca.key` exists but `ca.crt` is missing, for example after a first run that stopped in the middle, the role keeps the key and creates only the certificate. The passphrase of that CA must open the existing key.
- When `ca.crt` exists and `ca.key` is missing, the role makes no new key, because a new key would not match the certificate. It stops when that CA has to sign in the run, and names the missing file. In a run where the CA does not sign, the role goes on.
- When `root/ca.crt` is missing but a lower CA exists, the role stops. A new root CA would not have signed the lower CAs.

The passphrases each run needs:

- The root passphrase, when any CA has to be created. The root CA signs every lower CA.
- A lower CA passphrase, when that CA has to be created or has to sign a certificate in the run.

When a passphrase does not open its CA key, or a CA key does not match its `ca.crt`, the role stops before it changes any file. It checks every CA key that is present and has a passphrase set.

The role cannot change a passphrase. It never encrypts an existing key again. A CA key can be encrypted again outside the role, for example with `openssl pkey`.

### Offline root

After the first run, the root key is needed only to create a new lower CA. It can then live offline:

1. Move `root/ca.key` out of `pki_dir` to offline storage. Leave `root/ca.crt` in place. The nodes need it for `client-ca-chain.pem`.
2. Run the role with an empty `pki_root_ca_passphrase`. All lower CAs exist, so the role needs neither the root key nor its passphrase.
3. To add a lower CA later, for example the AxonOps CA, put `root/ca.key` back and set `pki_root_ca_passphrase` for that run.

## Using the files with the cassandra role

The [cassandra](cassandra.md) role reads the files in PEM file mode (Cassandra 4.1 and later). The `pki` role runs first, so the files exist when Cassandra starts. The pre-task creates the `cassandra` user for it.

```yaml
- name: Cassandra with TLS from the pki role
  hosts: cassandra
  become: true
  vars:
    pki_dir: /srv/pki/cassandra
    pki_internode_ca_passphrase: "{{ vault_pki_internode_ca_passphrase }}"
    pki_client_ca_passphrase: "{{ vault_pki_client_ca_passphrase }}"
    cassandra_ssl_internode_encryption: all
    cassandra_ssl_internode_ssl_context_factory: pem
    cassandra_ssl_internode_keystore_file: /etc/cassandra/tls/internode.pem
    cassandra_ssl_truststore_file: /etc/cassandra/tls/internode-ca.pem
    cassandra_ssl_client_encryption_enabled: true
    cassandra_ssl_client_ssl_context_factory: pem
    cassandra_ssl_client_keystore_file: /etc/cassandra/tls/client.pem
    cassandra_ssl_client_truststore_file: /etc/cassandra/tls/client-ca.pem
    cassandra_ssl_client_encryption_optional: false
  pre_tasks:
    - name: Create the cassandra user
      ansible.builtin.user:
        name: cassandra
        home: /var/lib/cassandra
        shell: /bin/bash
        comment: "Created by Ansible"
  roles:
    - role: axonops.axonops.pki
    - role: axonops.axonops.cassandra
```

`cassandra_ssl_internode_encryption` and `cassandra_ssl_client_encryption_enabled` turn TLS on. The other values point Cassandra at the files of this role. `cassandra_ssl_client_encryption_optional: false` makes every client use TLS. It is a choice of this example. The files work without it.

### What Cassandra needs

This section is not verified against a running Cassandra here. The Molecule tests of the role do not start Cassandra.

- `<name>.pem` holds the key, then the certificate, then the chain. `PEMBasedSslContextFactory` reads the key and the certificates from this one file.
- The key is an unencrypted PKCS#8 key. In file mode the `cassandra` role writes no key password when `cassandra_ssl_internode_pem_private_key_password` and `cassandra_ssl_client_pem_private_key_password` are empty, as they are by default.
- Cassandra must be able to read the files. Cassandra runs as `cassandra`: it owns the key files (`pki_server_owner`), and it can read the certificates, the chains and the CA files, which belong to `root` with mode `0644` (`pki_server_cert_mode`), in `<name>.d` folders that belong to `root` and the group `cassandra` (`pki_server_group`), mode `0750`.
- The internode certificate has `clientAuth` as well as `serverAuth`. A node is a TLS client when it connects to another node. With client authentication between nodes, the other node checks this certificate.

## Files for an application

An application that connects to the client port of Cassandra needs the CA files to check the certificate of the node. The playbook `axonops.axonops.issue_client_certificate` creates them for one application:

```sh
ansible-playbook -i inventory axonops.axonops.issue_client_certificate -e pki_client_name=orders --ask-vault-pass
```

The command assumes that `pki_dir` and `pki_client_truststore_password` are set in the inventory, with the password in Ansible Vault. The playbook needs these variables in the inventory or with `-e`:

- `pki_client_name`: the name of the application.
- `pki_dir`: the same `pki_dir` as for the nodes. The playbook stops when it is not set, because the default of the role would point into the installed collection.
- `pki_client_truststore_password`: the password of the truststores, at least 6 characters. Keep it in Ansible Vault.
- `pki_client_ca_passphrase`, only with `pki_client_certificate: true`, when the client certificate is created or renewed.

The CAs must exist. Run the whole role on the nodes first.

Two more variables pick the host that runs `keytool`. They are read from `-e` only:

- `cassandra_hosts`: the inventory group whose first host runs `keytool`. The default is `cassandra`.
- `pki_keytool_host`: one host of the inventory that runs `keytool`, instead of the first host of the group.

The `hosts` line of a play is set before Ansible knows any host, so a value of these two variables in the inventory is not seen. The playbook stops before any change when the group has no host, or when `pki_keytool_host` is not a host of the inventory. The message names the variable.

The playbook runs the role with `tasks_from: client`. A play can do the same:

```yaml
- name: Files for the application orders
  hosts: cassandra[0]
  become: true
  tasks:
    - name: Create the files
      ansible.builtin.include_role:
        name: axonops.axonops.pki
        tasks_from: client
      vars:
        pki_dir: /srv/pki/cassandra
        pki_client_name: orders
        pki_client_truststore_password: "{{ vault_orders_truststore_password }}"
```

The host of the play runs `keytool` (`pki_keytool_host`), so it needs Java. It needs no `cassandra` user: `tasks_from: client` skips the checks of the node owner and the node names.

### The files

The files live under `pki_dir/clients/<pki_client_name>/` on the CA host. The folder is mode `0700`.

| File | Content | Mode |
|------|---------|------|
| `ca.pem` | The client CA, the root CA, then one entry for each certificate in the files of `pki_client_extra_trusted_cas` | `0644` |
| `truststore.p12` | A PKCS12 truststore with the same certificates. Aliases `client-ca`, `root-ca`, then `extra-1`, `extra-2` and so on, one for each certificate in the files of `pki_client_extra_trusted_cas` | `0644` |
| `truststore.jks` | The same entries in JKS. Only with `pki_client_jks: true` | `0644` |
| `truststore.sources` | The SHA-256 fingerprint of each certificate in the truststores, one per line, in alias order | `0644` |
| `client.key` | Client key, ECC `pki_key_curve`, PKCS#8, not encrypted. Only with `pki_client_certificate: true` | `0600` |
| `client.crt` | Client certificate from the client CA. Extended key usage `clientAuth`, common name `pki_client_name`, lifetime `pki_server_days` | `0644` |
| `client-chain.pem` | `client.crt`, then the client CA | `0644` |

`pki_client_name` must match `^[a-z0-9][a-z0-9_.-]{0,62}$`. Other names stop the role before any change.

### Which file each client needs

| Client | File | Tested |
|--------|------|--------|
| Python `ssl` module | `ca.pem` | Yes, see below |
| Python driver and `cqlsh` | `ca.pem` | Only the TLS settings. No driver or `cqlsh` connection is tested. |
| Node.js | `ca.pem` | Not tested here |
| Java | `truststore.p12` and the truststore password. `truststore.jks` only for software that cannot read PKCS12. | Only `keytool` reads the files in the test. No Java application is tested. |

`ca.pem` holds the root as well as the client CA. OpenSSL accepts a certificate in the trust store as the end of a chain only when it is self-signed, unless the client sets the partial chain option ([OpenSSL verification options](https://docs.openssl.org/3.0/man1/openssl-verification-options/)). The client CA is not self-signed, so a client without that option fails with the client CA alone.

The `client` Molecule scenario checks this with the Python of the node, against `openssl s_server` with TLS 1.3, the P-384 group and the client port file of the node. CI runs the same checks on every platform of the role. On Debian 12 (Python 3.11.2, OpenSSL 3.0.22) and Rocky Linux 9 (Python 3.9.25, OpenSSL 3.5.10) the results were:

- `ssl.create_default_context(cafile="ca.pem")` connects with TLS 1.3.
- `ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)` with `verify_mode = ssl.CERT_REQUIRED` and `load_verify_locations("ca.pem")` connects with TLS 1.3.
- The pip `cqlsh` 6.2.2 passes `ca_certs`, `cert_reqs=ssl.CERT_REQUIRED` and `ssl_version=ssl.PROTOCOL_TLS` to the Python driver. This was read from `cqlshlib/sslhandling.py` and is not tested. The test uses `SSLContext(PROTOCOL_TLS_CLIENT)` with `CERT_REQUIRED` instead. A real `cqlsh` connection is not tested.
- The same settings with the client CA alone fail with a certificate verify error.

From Python 3.13, `ssl.create_default_context` sets `VERIFY_X509_PARTIAL_CHAIN` ([Python ssl documentation](https://docs.python.org/3/library/ssl.html#ssl.create_default_context)). With that context the client CA alone works too. The test expects this on platforms with Python 3.13 or later, and expects the client CA alone to fail without the flag on every platform.

How Node.js treats the client CA alone is not verified here. `ca.pem` works for both kinds of client.

The [cassandra](cassandra.md#cassandra-50-with-tls-13-only) role docs report that Java finds no certificates in a PKCS12 truststore made with `openssl pkcs12 -export -nokeys`. The `client` scenario does not test that report. The role makes the truststores with `keytool` to avoid the problem. The scenario lists both entries of each truststore with `keytool` from Zulu 17 and compares the SHA-256 fingerprints with the CA files. This passed on Debian 12 and Rocky Linux 9 for PKCS12 and JKS. No Java application or Cassandra driver loads the truststores in the test.

### How the truststores are made

The control node needs no Java. `keytool` runs on `pki_keytool_host`. With `tasks_from: client` this is the first host of the inventory group `pki_cassandra_group` (`cassandra`) by default. When that group has no host, `pki_keytool_host` is empty and the role stops with a message that names it. The playbook runs on the first host of the group `cassandra`, or of the group in `cassandra_hosts`, or on `pki_keytool_host` when it is set with `-e`, and uses that host for `keytool`.

`pki_keytool_path` is `keytool` by default. When it is not on the PATH, the role uses the `keytool` next to the `java` on the PATH. On Rocky Linux 9 the Zulu package and the [java](java.md) role put only `java` on the PATH, so this case comes up there. When neither is found, the role stops before it changes a file and names `pki_keytool_path`. A `pki_keytool_path` with a `/` is used as it is, with no search next to `java`.

On `pki_keytool_host` the role:

1. creates a temporary folder with mode `0700`;
2. copies the CA certificates there;
3. writes the truststore password to the file `storepass` in that folder, with mode `0600`. The task has `no_log` and no diff;
4. imports each certificate with `keytool -importcert` and `-storepass:file <folder>/storepass` ([keytool documentation](https://docs.oracle.com/en/java/javase/17/docs/specs/man/keytool.html)). The password is not on a command line and not in the environment of the command. With `become`, Ansible puts the environment of a task into the command that `sudo` runs, where `ps` on the host can show it. The `-vvv` output of ansible-core 2.22 showed this in the `client` scenario;
5. fetches the truststores to the control node and copies them to the folder of the application on the CA host;
6. removes the temporary folder with the password file, also after a failure.

When `keytool` fails, the role stops with its exit code and its error output. `keytool` does not print the password.

A truststore holds public certificates only. No key goes to the keytool host.

The role makes the truststores again only when `truststore.sources` differs from the fingerprints of the wanted CA set, or a truststore is missing. Otherwise no `keytool` task runs, and a second run reports no change.

- A new truststore password alone does not make the truststores again. Delete `truststore.sources` to make them again with the new password.
- When `pki_client_jks` is `false`, every run removes a `truststore.jks` left from an earlier run.

### Adding an application changes no node

The playbook changes no file on a Cassandra node outside the temporary folder. The trust files on the nodes stay as they are, and Cassandra needs no reload. The `client` scenario compares the SHA-256 of every file under `/etc/cassandra/tls` before and after its runs.

### Client certificate

With `pki_client_certificate: true` the role also creates `client.key`, `client.crt` and `client-chain.pem`. These files are for client certificate logins. No role uses them yet. Plain TLS needs only the trust files, so the client certificate is off by default.

The key is made on the CA host, because the application does not run on a host in the inventory. Copy `client.key` to the application host over a secure channel, and keep its mode `0600`.

The role renews `client.crt` with the rules of the node certificates (see [Renewal](#renewal)): a missing file, expiry within `pki_renew_days` days, another common name, extended key usage or issuer, a key that does not match, another curve, or `pki_force_renew: true`. Each renewal creates a new key. The truststores do not change on a renewal.

### pki_renewed_clients

The role sets the fact `pki_renewed_clients`: the list of application folders where a file changed in the run. It is an empty list when nothing changed. In check mode it lists the folder when the truststores or the client certificate are due. The last task prints the list.

An earlier client certificate stays valid until it expires. The owner of the application must pick up the new files.

## Renewal

On each run the role renews a node certificate when any of these holds:

| Reason | Detail |
|--------|--------|
| A file is missing | `20-cert.pem` or `10-key.pem` |
| Expiry | The certificate expires within `pki_renew_days` days (30 by default) |
| Names | The subject alternative names or the extended key usage differ from the wanted values |
| Issuer | The issuer differs from the current issuing CA |
| Earlier CA | The authority key identifier of the certificate differs from the key identifier of the issuing CA. This finds a certificate from an earlier CA with the same name. |
| Key | The key in `10-key.pem` does not match the certificate. This repairs a run that stopped between the new key and the new certificate. |
| Curve | The key in `10-key.pem` uses another curve than `pki_key_curve` |
| Forced | `pki_force_renew` is `true` |

Each renewal creates a new key on the node, then a new certificate. When no renewal is due, the key stays as it is.

The role sets the fact `pki_renewed_files` on each node. It lists the `<name>.pem` paths that the run replaced, and is an empty list when nothing changed. It also lists a `<name>.pem` that changed for another reason, for example a new chain.

Renewal happens only when the play runs. Nothing on the nodes renews the certificates between runs. Run the play at least every `pki_renew_days` days, 30 days with the defaults, so that each certificate is renewed before it expires.

Before it signs, the role checks that the issuing CA and the root CA live longer than the new certificate would. Before it creates a lower CA, it checks that the root CA lives longer than the new lower CA would. When a CA does not, the role stops and names the CA file and its expiry date. CA replacement is not available in this version.

The lifetimes must follow this order, or the role stops: `14 <= pki_renew_days < pki_server_days < pki_lower_ca_days < pki_root_ca_days`.

### Reload in Cassandra

The Cassandra 5.0 documentation says that Cassandra checks its key and trust files every 10 minutes and reloads them when they change. This holds for the built-in SSL context factories with files, `PEMBasedSslContextFactory` included. `nodetool reloadssl` reloads them at once. This is not verified against a running Cassandra here.

A task after the role can reload at once when files changed:

```yaml
    - name: Reload the TLS files in Cassandra
      ansible.builtin.command: nodetool reloadssl
      changed_when: true
      when: pki_renewed_files | length > 0
```

With JMX authentication, `nodetool` needs the JMX login as well, for example through the [nodetool](nodetool.md) role.

### Failure and re-run

On a node the role writes the trust files first, then the new key, the new certificate and the chain. `<name>.pem` comes last. When a run stops in the middle, `<name>.pem` still holds the earlier key and certificate, which belong together. The next run sees that `10-key.pem` does not match `20-cert.pem` and renews again.

### Check mode

In check mode the role changes no file. `pki_renewed_files` then lists the files that a normal run would renew. On a new `pki_dir` with no CA yet, it lists every `<name>.pem`.

## Back up pki_dir

`pki_dir` holds the CA keys. Without it the role cannot sign new certificates from the same CAs. Losing it means a new CA, new trust files on every node, and new trust files on every client.

- Back up `pki_dir`, for example to an encrypted store. Keep each `ca.key` with its `ca.crt`.
- Keep `pki_dir` out of Git, also when the CA keys are encrypted.
- Keep the passphrases in a separate place from the backup.

## Other ways to get certificates

The `pki` role is one way to get the files. The [cassandra](cassandra.md) role takes file paths, so certificates from a company CA work as well. Copy the key, certificate and trust files to the nodes and point the `cassandra_ssl_*_file` variables at them.

With OpenBao, the [pki_agent](pki_agent.md) role issues and renews certificates from the OpenBao PKI engine.

## Limitations

- No certificate revocation list. A lost node key stays valid until its certificate expires.
- No CA replacement yet. A CA that is about to expire stops the role.
- CA keys are encrypted. Node keys are not: file modes protect them.
- One CA host. The role does not copy `pki_dir` to other hosts.
- The default subject alternative names hold the default IPv4 address only. Add IPv6 addresses and other names with `pki_server_extra_san`.
- The AxonOps CA issues no certificate yet.
- The role does not remove files. After an entry is removed from `pki_server_certificates`, its `<name>.d` folder, its key and `<name>.pem` stay on the nodes. Delete them by hand.
- `tasks_from: client` handles one application per run. The role does not remove the folder of an application.
- The check for an earlier CA on the nodes sees only the hosts that are in the play at that point. It misses hosts left out with `--limit`, hosts of other play batches, and hosts that failed or could not be reached earlier in the play.

## Compatibility

| Cassandra | Status |
|-----------|--------|
| 5.0 | Built for 5.0. The files are not tested against a running Cassandra. |
| 4.1 | Not tested |
| 3.11 | Not tested. Cassandra 3.11 has no PEM support, so the files do not work there without a conversion. |

| Ansible | Status |
|---------|--------|
| ansible-core 2.17 | Tested on Debian 12 |
| Current ansible-core | Tested on all platforms below |

The Molecule tests of the role run on Rocky Linux 9 and 10, Ubuntu 22.04, 24.04 and 26.04, and Debian 12 and 13.

## Role Variables

See [the role README](../../roles/pki/README.md#role-variables) for the full table.

## Tags

None. The role has no tags.

## TLS policy (opinion)

The defaults below are one way to run a private CA for Cassandra. They are opinions, not Cassandra requirements. They were checked against the sources below on 2026-12-24. A company policy comes first: when it says otherwise, change the variables.

| Choice | Default | Variables |
|--------|---------|-----------|
| ECDSA P-384 keys and SHA-384 signatures for all CAs and certificates | `secp384r1`, `sha384` | `pki_key_curve`, `pki_digest` |
| Three CAs: root, internode and client. A fourth CA for AxonOps components is optional. | AxonOps CA off | `pki_axonops_ca_enabled` |
| Lifetimes: 90 days for node certificates, 2 years for lower CAs, 4 years for the root. Renewal with 30 days left. | `90`, `730`, `1461`, `30` | `pki_server_days`, `pki_lower_ca_days`, `pki_root_ca_days`, `pki_renew_days` |
| A new key at each renewal | always | none |
| Keys made on the node. PEM files with unencrypted keys and strict file modes instead of PKCS12 files with passwords. | PEM | none |
| `notBefore` 5 minutes in the past, to allow for small clock differences between nodes | `-5m` | `pki_not_before` |
| Key mode `0600` and certificate mode `0644` | `0600`, `0644` | `pki_server_key_mode`, `pki_server_cert_mode` |
| The CA file of an application holds the root as well as the client CA | always | none |
| PKCS12 truststores for applications. JKS only on request. | PKCS12 | `pki_client_jks` |
| No client key for an application by default, because plain TLS needs only the trust files | off | `pki_client_certificate` |

What the sources say:

- NIST SP 800-186 (February 2023) lists P-256 and P-384 among the curves allowed for ECDSA. FIPS 186-5 (February 2023) refers to SP 800-186 for the curves of ECDSA.
- NIST IR 8547 (October 2026) lists ECDSA as "Deprecated after 2030" and "Disallowed after 2035". The same dates apply to EdDSA and RSA. They apply to P-256 and P-384 alike.
- In a statement of 2026-12-03, NIST says it will soon release a revised and more aggressive deprecation timeline. The dates above can change. The statement names no curve.
- In a post of 2026-12-03, the Chrome Security Team says that Chrome intends to stop trusting CA keys with ECDSA P-256 from 2027-03-15, for certificate chains to a root in the Chrome Root Store. An update of 2026-12-11 says that Chrome will not block P-256 root or intermediate CAs in locally trusted private PKIs. A private CA for Cassandra is such a PKI, so this change does not affect it.
- In a post of 2026-12-03, Mozilla says that most intermediate and root certificates already use stronger algorithms like P-384 and RSA-4096.
- The OpenSSL documentation says that a certificate in the trust store ends a chain only when it is self-signed, unless the partial chain option is given. Python 3.13 and later set that option in `ssl.create_default_context`.
- The keytool documentation of Java 17 says that the default keystore type is PKCS12 since JDK 9, and that JKS is a proprietary format.

Why the root goes into the CA file of an application (opinion): a client without the partial chain option needs it, and a client with it works with it too.

Why PKCS12 for applications (opinion): it is the default type of current Java and a format that other tools read too. JKS is offered for older software only.

Why P-384 here (opinion): Mozilla reports that most public roots and intermediates already use stronger algorithms like P-384, and P-384 stays clear of the P-256 CA keys that Chrome plans to stop trusting on the public web. No source above says that P-384 lasts longer than P-256 against quantum attacks. Both fall under the same NIST dates. Short node lifetimes keep a later change of algorithm small.

Sources:

- NIST SP 800-186, Recommendations for Discrete Logarithm-based Cryptography: Elliptic Curve Domain Parameters: <https://csrc.nist.gov/pubs/sp/800/186/final>
- NIST FIPS 186-5, Digital Signature Standard (DSS): <https://csrc.nist.gov/pubs/fips/186-5/final>
- NIST IR 8547, Transition to Post-Quantum Cryptography Standards: <https://nvlpubs.nist.gov/nistpubs/ir/2026/NIST.IR.8547.pdf>
- NIST Statement on Implications of Recent Research on Cryptographic Security: <https://www.nist.gov/pqc/nist-statement-implications-recent-research-cryptographic-security>
- Chrome Security Team, Keeping HTTPS Connections Safe in Chrome: <https://blog.google/security/keeping-https-connections-safe-in-chrome/>
- Mozilla, Accelerating our post-quantum transition: <https://blog.mozilla.org/en/mozilla/post-quantum-transition/>
- OpenSSL 3.0, openssl-verification-options: <https://docs.openssl.org/3.0/man1/openssl-verification-options/>
- Python, ssl module, `create_default_context`: <https://docs.python.org/3/library/ssl.html#ssl.create_default_context>
- Java 17, The keytool Command: <https://docs.oracle.com/en/java/javase/17/docs/specs/man/keytool.html>

## Testing

```sh
cd roles/pki
MOLECULE_DISTRO=debian12 molecule test -s default
MOLECULE_DISTRO=debian12 molecule test -s renew
MOLECULE_DISTRO=debian12 molecule test -s rejected
MOLECULE_DISTRO=debian12 molecule test -s client
```

All scenarios use the machine that runs Molecule as the CA host. They do not install Cassandra.

- `default` starts two nodes and runs the role. It checks the CA tree, the node files, their owners and modes, the trust files, a second run with no change, the AxonOps CA added to the running tree, a run without the root key and with an empty root passphrase, `tasks_from: server`, and extra trusted CAs.
- `renew` starts two nodes with short lifetimes. It checks renewal with new keys, check mode, and renewal after a lost internode CA was created again with the same name.
- `rejected` starts one node and runs the role with wrong settings: lifetimes, `pki_dir`, extended key usages, a missing user or group, missing passphrases, a wrong passphrase, a CA key that cannot be read, a lost CA key, an IPv6 name in a long form, an extra trusted CA file with a key, CAs that expire too soon, and missing CAs while a node trusts an earlier CA. It checks that each case stops the role before any file changes.
- `client` starts one node with Zulu 17 and runs the role on it. It runs the playbook `issue_client_certificate` for the application `orders`, then a second time with no change. It runs it for `billing` with a client certificate and a JKS truststore, then with `pki_force_renew`, then without JKS. It adds an extra trusted CA to `orders` and removes it again, and deletes `truststore.p12` before a run. It lists the truststores with `keytool`. It connects with Python to `openssl s_server` (TLS 1.3, P-384), with `ca.pem` and with the client CA alone. It checks the client certificate, a check mode run for a new application, and a numeric truststore password. It checks that wrong settings stop the role or the playbook before any change: a wrong name, a missing `pki_dir`, an empty or short truststore password, a wrong group or keytool host, a wrong `pki_keytool_path`, a failing `keytool`, and a missing extra CA file. It runs the playbook on a keytool host with no `cassandra` user. It checks that no file under `/etc/cassandra/tls` changed and that no temporary folder is left.

The CI workflow also searches the logs of all runs for the test passphrases, the truststore password and key headers. On Debian 12 it runs the `client` converge with `-vvv` and checks that no command that Ansible runs on a host holds a secret.

## License

Apache-2.0

## Author

AxonOps Limited
