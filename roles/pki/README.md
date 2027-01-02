# pki

Creates a private CA and the TLS certificates of Cassandra nodes, and renews the certificates on each run.

The full guide is [docs/roles/pki.md](../../docs/roles/pki.md).

## Purpose

- A root CA, an internode CA and a client CA on the CA host (`pki_ca_host`, `localhost` by default). An AxonOps CA is optional.
- A key on each node. The key never leaves the node. Only the signing request goes to the CA host, and only the certificate comes back.
- PEM files that the `cassandra` role reads in file mode.
- Renewal when a certificate expires within `pki_renew_days` days or no longer matches the settings.
- A CA whose `ca.crt` exists is never replaced, and gets no new key. With all lower CAs in place, the root key can stay offline.
- With `tasks_from: client`: the CA files and truststores for one application, and an optional client certificate. The playbook `axonops.axonops.issue_client_certificate` runs it. See [Files for an application](../../docs/roles/pki.md#files-for-an-application).

The role uses only `ansible.builtin` and `community.crypto` modules.

## The CA tree

Under `pki_dir` on the CA host:

```text
pki_dir/
  root/ca.key, root/ca.crt            root CA, signs the lower CAs
  internode/ca.key, internode/ca.crt  signs the certificates between nodes
  client/ca.key, client/ca.crt        signs the certificates that clients see
  axonops/ca.key, axonops/ca.crt      only with pki_axonops_ca_enabled: true
```

Folders are `0700`, CA keys `0600` (encrypted PKCS#8), CA certificates `0644`.

On each node, under `pki_server_dir` (`/etc/cassandra/tls`):

```text
internode.d/10-key.pem  20-cert.pem  30-chain.pem
internode.pem           key, certificate and chain in one file
client.d/...            the same for the client certificate
client.pem
internode-ca.pem        internode CA (+ pki_internode_extra_trusted_cas)
client-ca.pem           client CA (+ pki_client_extra_trusted_cas)
client-ca-chain.pem     client CA, root CA (+ pki_client_extra_trusted_cas)
```

For each application, under `pki_dir/clients/<pki_client_name>/` on the CA host (`tasks_from: client`):

```text
ca.pem               client CA, root CA (+ pki_client_extra_trusted_cas), for Python clients and Node.js (Node.js not tested)
truststore.p12       the same certificates as a PKCS12 truststore, for Java
truststore.jks       only with pki_client_jks: true
truststore.sources   SHA-256 of each certificate in the truststores
client.key, client.crt, client-chain.pem   only with pki_client_certificate: true
```

## What trusts what

| Connection | Certificate shown | Trusted by |
|------------|-------------------|------------|
| Node to node | `internode.pem`, from the internode CA | `internode-ca.pem` on the other node |
| Client to node | `client.pem`, from the client CA | `client-ca-chain.pem` on the client (`cqlsh` and others) |
| Client certificate to node | from the client CA (not made by this role) | `client-ca.pem` on the node |

The role writes `client-ca-chain.pem` to the nodes only. A client on another host needs a copy of it.

## Requirements

- Ansible 2.17 or higher, `community.crypto` (tested with 3.7.0)
- Python `cryptography` on the CA host
- The `cassandra` user and group on the nodes before the role runs, see [The cassandra user](../../docs/roles/pki.md#the-cassandra-user)
- `become: true` on the nodes

## Role Variables

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `pki_ca_host` | str | `localhost` | Host that keeps the CA files and signs the certificates |
| `pki_ca_become` | bool | `false` | Use become for the tasks on `pki_ca_host` |
| `pki_dir` | path | `"{{ playbook_dir }}/pki"` | Folder of the CA tree on `pki_ca_host`. Must be an absolute path. Back it up and keep it out of Git. |
| `pki_key_curve` | str | `secp384r1` | Curve of all keys |
| `pki_digest` | str | `sha384` | Digest of all signatures |
| `pki_not_before` | str | `-5m` | `notBefore` of node certificates, relative to now |
| `pki_root_ca_days` | int | `1461` | Lifetime of the root CA |
| `pki_lower_ca_days` | int | `730` | Lifetime of the internode, client and AxonOps CAs |
| `pki_server_days` | int | `90` | Lifetime of node certificates |
| `pki_renew_days` | int | `30` | Renew a node certificate when it expires within this many days. At least 14. |
| `pki_force_renew` | bool | `false` | Renew all node certificates in this run |
| `pki_allow_new_ca` | bool | `false` | Create a missing root, internode or client CA even when a node already has `internode-ca.pem` from an earlier CA. When `false`, the role stops in that case. The AxonOps CA needs no flag. |
| `pki_root_ca_common_name` | str | `Cassandra root CA` | Common name of the root CA |
| `pki_internode_ca_common_name` | str | `Cassandra internode CA` | Common name of the internode CA |
| `pki_client_ca_common_name` | str | `Cassandra client CA` | Common name of the client CA |
| `pki_axonops_ca_enabled` | bool | `false` | Create the AxonOps CA. No certificate is issued from it yet. |
| `pki_axonops_ca_common_name` | str | `AxonOps CA` | Common name of the AxonOps CA |
| `pki_root_ca_passphrase` | str | `""` | Passphrase of the root CA key. Needed only when a CA has to be created. Empty with an offline root. |
| `pki_internode_ca_passphrase` | str | `""` | Passphrase of the internode CA key. Needed when it is created or signs. |
| `pki_client_ca_passphrase` | str | `""` | Passphrase of the client CA key. Needed when it is created or signs. |
| `pki_axonops_ca_passphrase` | str | `""` | Passphrase of the AxonOps CA key. Needed when it is created. |
| `pki_server_certificates` | list of dict | `internode` (internode CA, `serverAuth` and `clientAuth`) and `client` (client CA, `serverAuth`) | Certificates on each node. Each entry has `name`, `ca` (`internode` or `client`) and `extended_key_usage` (`serverAuth`, `clientAuth`, `codeSigning`, `emailProtection`, `timeStamping`, `OCSPSigning`). |
| `pki_server_dir` | path | `/etc/cassandra/tls` | Folder of the node files |
| `pki_server_owner` | str | `cassandra` | Owner of the node files that hold a key. root owns the certificates, trust files and folders. Must exist. |
| `pki_server_group` | str | `cassandra` | Group of the node files. Must exist. |
| `pki_server_key_mode` | str | `"0600"` | Mode of the keys and of `<name>.pem` |
| `pki_server_cert_mode` | str | `"0644"` | Mode of the certificates and the trust files |
| `pki_server_san` | list | `DNS:<inventory_hostname>`, `IP:<default IPv4>`, then `pki_server_extra_san` | Subject alternative names. An inventory name that is an address goes in as `IP:` only. |
| `pki_server_extra_san` | list | `[]` | More subject alternative names, for example `DNS:node1.example.com`. Write IPv6 addresses in the short lowercase form, for example `IP:fd00::1`. The role stops on another form. |
| `pki_internode_extra_trusted_cas` | list | `[]` | CA files on `pki_ca_host` to add to `internode-ca.pem`. Certificates only. |
| `pki_client_extra_trusted_cas` | list | `[]` | CA files on `pki_ca_host` to add to `client-ca.pem` and `client-ca-chain.pem`. Certificates only. |
| `pki_install_dependencies` | bool | `true` | Install `python3-cryptography` on the nodes |

Variables of `tasks_from: client`:

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `pki_client_name` | str | none, required | Name of the application and of its folder under `pki_dir/clients/`. Must match `^[a-z0-9][a-z0-9_.-]{0,62}$`. |
| `pki_client_certificate` | bool | `false` | Create `client.key`, `client.crt` (`clientAuth`) and `client-chain.pem` as well. Renews them by the rules of the node certificates. |
| `pki_client_jks` | bool | `false` | Create `truststore.jks` as well as `truststore.p12` |
| `pki_client_truststore_password` | str | `""` | Password of the truststores, at least 6 characters. Keep it in Ansible Vault. `keytool` reads it from a file of mode `0600` in its temporary folder. The role stops when it is empty or too short. |
| `pki_keytool_host` | str | `"{{ (groups[pki_cassandra_group] \| default([]) + ['']) \| first }}"` | Host that runs `keytool` in a temporary folder. It needs Java only. Empty when the group has no host, and the role then stops with a message that names this variable. The playbook reads it from `-e` only. |
| `pki_keytool_path` | str | `keytool` | Path or name of `keytool` on `pki_keytool_host`. When a name without `/` is not on the PATH, the role uses the `keytool` next to `java`. A path with `/` is used as it is. |
| `pki_cassandra_group` | str | `cassandra` | Inventory group of the Cassandra nodes, for the default of `pki_keytool_host` |

The role sets the fact `pki_renewed_files` on each node: the `<name>.pem` paths it replaced in the run. It is an empty list when nothing changed. In check mode it lists the files that a normal run would renew.

`tasks_from: client` sets the fact `pki_renewed_clients`: the application folders where a file changed in the run, or an empty list.

## Example Playbook

```yaml
- name: Certificates for Cassandra
  hosts: cassandra
  become: true
  vars:
    pki_root_ca_passphrase: "{{ vault_pki_root_ca_passphrase }}"
    pki_internode_ca_passphrase: "{{ vault_pki_internode_ca_passphrase }}"
    pki_client_ca_passphrase: "{{ vault_pki_client_ca_passphrase }}"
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

To run only the node part when the CAs exist, use `include_role` with `tasks_from: server`. It needs only the passphrases of the CAs that sign.

A wrong passphrase stops the role before any file changes. See [CA keys and passphrases](../../docs/roles/pki.md#ca-keys-and-passphrases) for the offline root and for a missing CA key.

## Testing

```bash
cd roles/pki
molecule test -s default
molecule test -s renew
molecule test -s rejected
molecule test -s client
```

The `default` and `renew` scenarios start two node containers, `rejected` and `client` start one. `client` installs Zulu 17 on its node for `keytool`. All use the machine that runs Molecule as the CA host. They do not install Cassandra. See [Testing](../../docs/roles/pki.md#testing) for what each scenario checks.

## License

Apache-2.0

## Author

AxonOps Limited
