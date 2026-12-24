# pki Role

## Overview

The `pki` role creates a private CA and the TLS certificates of Cassandra nodes. It renews the node certificates each time the play runs and a renewal is due.

The role:

- creates a root CA, an internode CA and a client CA on the CA host, and an optional AxonOps CA
- creates a key on each node; the key never leaves the node
- sends only a signing request to the CA host and copies only the signed certificate back
- writes PEM files that the [cassandra](cassandra.md) role reads in file mode
- never replaces a CA that exists

The role uses only `ansible.builtin` and `community.crypto` modules. It does not install, configure or restart Cassandra.

## Requirements

- Ansible 2.15 or higher
- The `community.crypto` collection. It is a dependency of this collection.
- The Python `cryptography` library on the CA host. The Python that runs Ansible usually has it.
- The `cassandra` user and group on each node, before the role runs. See [The cassandra user](#the-cassandra-user).
- Root on the nodes (`become: true`).

The role installs `python3-cryptography` on each node. Set `pki_install_dependencies: false` to skip this.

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
| `internode.d/10-key.pem` | Key of the internode certificate (PKCS#8, not encrypted) | `cassandra`, `0600` |
| `internode.d/20-cert.pem` | Internode certificate, for server and client authentication | `cassandra`, `0644` |
| `internode.d/30-chain.pem` | Internode CA certificate | `cassandra`, `0644` |
| `internode.pem` | Key, certificate and chain in one file | `cassandra`, `0600` |
| `client.d/...`, `client.pem` | The same for the certificate that clients see, for server authentication only | as above |
| `internode-ca.pem` | Internode CA, then `pki_internode_extra_trusted_cas` | `cassandra`, `0644` |
| `client-ca.pem` | Client CA, then `pki_client_extra_trusted_cas` | `cassandra`, `0644` |
| `client-ca-chain.pem` | Client CA, the root CA, then `pki_client_extra_trusted_cas` | `cassandra`, `0644` |

The `<name>.d` folders are owned by `cassandra`, mode `0700`. `pki_server_dir` is `root:cassandra`, mode `0750`. When `/etc/cassandra` does not exist, the role creates it as `root:root`, mode `0755`.

The role builds `<name>.pem` on the node with `ansible.builtin.assemble`. `assemble` writes the file with an atomic move, so Cassandra never reads a half-written file.

### Which file is for what

| File | Used for |
|------|----------|
| `internode.pem` | The key and certificate of a node towards other nodes (`cassandra_ssl_internode_keystore_file`) |
| `internode-ca.pem` | The CAs a node trusts for other nodes (`cassandra_ssl_truststore_file`) |
| `client.pem` | The key and certificate that a node shows to clients (`cassandra_ssl_client_keystore_file`) |
| `client-ca.pem` | The CAs a node trusts for client certificates (`cassandra_ssl_client_truststore_file`). Needed only when clients log in with certificates. |
| `client-ca-chain.pem` | The CAs that `cqlsh` and other clients on the node trust, to check the certificate of the node |

The trust files are plain PEM files with one or more CA certificates. A later CA change can add a second CA to them without a change of format.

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

## Quick start

```yaml
- name: Certificates for Cassandra
  hosts: cassandra
  become: true
  vars:
    pki_dir: "{{ playbook_dir }}/pki"
    pki_root_ca_passphrase: "{{ vault_pki_root_ca_passphrase }}"
    pki_internode_ca_passphrase: "{{ vault_pki_internode_ca_passphrase }}"
    pki_client_ca_passphrase: "{{ vault_pki_client_ca_passphrase }}"
  roles:
    - role: axonops.axonops.pki
```

Keep the passphrases in Ansible Vault. The root passphrase is needed only when a CA has to be created. After the first run it can stay out of the inventory. A lower CA passphrase is needed when that CA has to be created or has to sign a certificate in the run.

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
        pki_internode_ca_passphrase: "{{ vault_pki_internode_ca_passphrase }}"
        pki_client_ca_passphrase: "{{ vault_pki_client_ca_passphrase }}"
```

## Using the files with the cassandra role

The [cassandra](cassandra.md) role reads the files in PEM file mode (Cassandra 4.1 and later). The `pki` role runs first, so the files exist when Cassandra starts. The pre-task creates the `cassandra` user for it.

```yaml
- name: Cassandra with TLS from the pki role
  hosts: cassandra
  become: true
  vars:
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

`cassandra_ssl_internode_encryption` and `cassandra_ssl_client_encryption_enabled` turn TLS on. The other values point Cassandra at the files of this role.

## Renewal

On each run the role renews a node certificate when any of these holds:

- `20-cert.pem` or `10-key.pem` is missing
- the certificate expires within `pki_renew_days` days (30 by default)
- the subject alternative names or the extended key usage differ from the wanted values
- the issuer differs from the current issuing CA
- the key in `10-key.pem` does not match the certificate. This repairs a run that stopped between the new key and the new certificate.
- the key in `10-key.pem` uses another curve than `pki_key_curve`
- `pki_force_renew` is `true`

Each renewal creates a new key on the node, then a new certificate. When no renewal is due, the key stays as it is.

The role sets the fact `pki_renewed_files` on each node. It lists the `<name>.pem` paths that the run replaced, and is an empty list when nothing changed. A later task can use it to reload Cassandra.

In check mode the role changes no file. `pki_renewed_files` then lists the files that a normal run would renew.

Renewal happens only when the play runs. Nothing on the nodes renews the certificates between runs. Run the play at least every `pki_renew_days` days, 30 days with the defaults, so that each certificate is renewed before it expires.

Before it signs, the role checks that the issuing CA lives longer than the new certificate would. When it does not, the role stops and names the CA file and its expiry date. CA replacement is not available in this version.

The lifetimes must follow this order, or the role stops: `14 <= pki_renew_days < pki_server_days < pki_lower_ca_days < pki_root_ca_days`.

## Back up pki_dir

`pki_dir` holds the CA keys. Without it the role cannot sign new certificates from the same CAs. Losing it means a new CA, new trust files on every node, and new trust files on every client.

- Back up `pki_dir`, for example to an encrypted store.
- Keep `pki_dir` out of Git, also when the CA keys are encrypted.
- Keep the passphrases in a separate place from the backup.

## TLS policy (opinion)

The defaults below are one way to run a private CA for Cassandra. They are opinions, not Cassandra requirements. They are dated 2026-12-23. A company policy comes first: when it says otherwise, change the variables.

| Choice | Default | Variables |
|--------|---------|-----------|
| ECDSA P-384 keys and SHA-384 signatures for all CAs and certificates | `secp384r1`, `sha384` | `pki_key_curve`, `pki_digest` |
| Three CAs: root, internode and client. A fourth CA for AxonOps components is optional. | AxonOps CA off | `pki_axonops_ca_enabled` |
| Lifetimes: 90 days for node certificates, 2 years for lower CAs, 4 years for the root. Renewal with 30 days left. | `90`, `730`, `1461`, `30` | `pki_server_days`, `pki_lower_ca_days`, `pki_root_ca_days`, `pki_renew_days` |
| A new key at each renewal | always | none |
| Keys made on the node. PEM files with unencrypted keys and strict file modes instead of PKCS12 files with passwords. | PEM | none |
| `notBefore` 5 minutes in the past, to allow for small clock differences between nodes | `-5m` | `pki_not_before` |
| Key mode `0600` and certificate mode `0644` | `0600`, `0644` | `pki_server_key_mode`, `pki_server_cert_mode` |

P-256 is not broken. ECDSA with P-256 and with P-384 are both approved today. NIST IR 8547 plans to deprecate quantum-vulnerable signatures such as ECDSA after 2030 and to disallow them after 2035. P-384 is chosen here for a larger margin over the lifetime of the CAs. Short node lifetimes keep a later change of algorithm small.

Sources for these choices:

- NIST IR 8547, Transition to Post-Quantum Cryptography Standards: <https://nvlpubs.nist.gov/nistpubs/ir/2026/NIST.IR.8547.pdf>
- NIST statement of 2026-12-03 on the implications of recent research for cryptographic security: <https://www.nist.gov/pqc/nist-statement-implications-recent-research-cryptographic-security>
- Google Chrome, keeping HTTPS connections safe: <https://blog.google/security/keeping-https-connections-safe-in-chrome/>
- Mozilla, the post-quantum transition: <https://blog.mozilla.org/en/mozilla/post-quantum-transition/>

## Other ways to get certificates

The `pki` role is one way to get the files. The [cassandra](cassandra.md) role takes file paths, so certificates from a company CA work as well. Copy the key, certificate and trust files to the nodes and point the `cassandra_ssl_*_file` variables at them.

With OpenBao, the [pki_agent](pki_agent.md) role issues and renews certificates from the OpenBao PKI engine.

## Compatibility

The role is built and tested for Cassandra 5.0. It is untested on Cassandra 4.1 and 3.11. Cassandra 3.11 has no PEM support, so the files do not work there without a conversion.

The Molecule tests of the role run on Rocky Linux 9 and 10, Ubuntu 22.04, 24.04 and 26.04, and Debian 12 and 13. They do not start Cassandra.

## Limits

- No certificate revocation list. A lost node key stays valid until its certificate expires.
- No CA replacement yet. A CA that is about to expire stops the role.
- CA keys are encrypted. Node keys are not: file modes protect them.

## Role Variables

See [the role README](../../roles/pki/README.md#role-variables) for the full table.

## License

Apache-2.0

## Author

AxonOps Limited
