Course: [new cluster on AxonOps Cloud](../cloud.md)

# Certificates

Create a private certificate authority (CA) on the control node, and the TLS certificates of the Cassandra node. Cassandra does not use them yet: lesson 9 turns TLS on.

## What this lesson covers

- Keys, certificates and CAs
- The three CAs of the `pki` role, and what trusts what
- Where each key is made and where it stays
- Names and lifetimes in a certificate
- Backing up the CA

## Before starting

The project from [Store secrets](../../07-store-secrets/), with the encrypted file and the `ask_vault_pass` line in `ansible.cfg`. `cass-01` runs Cassandra from [Single-node Cassandra](../../04-single-node-cassandra/), lesson 5 of this course.

The collection must be the version named in [What is needed](../cloud.md#what-is-needed). Version 0.9.0 has no `pki` role.

## Files

| File | Purpose |
|---|---|
| [`playbooks/certificates.yml`](playbooks/certificates.yml) | Creates the CAs and the certificates of each node |
| [`inventory/group_vars/cassandra.yml`](inventory/group_vars/cassandra.yml) | Adds where the CA lives and the address of each node |
| [`inventory/group_vars/all/vault.yml.example`](inventory/group_vars/all/vault.yml.example) | The passphrases of the three CA keys |
| [`.gitignore`](.gitignore) | Adds `pki/` |

## Keys, certificates and CAs

TLS encrypts a connection. For that, each server has a **private key** and a **certificate**. The certificate holds the public half of the key, the names of the server and the dates between which it is valid. A **certificate authority** signs it with its own key.

A program that connects checks the certificate of the server: it must be signed by a CA that the program trusts, and the date must fall between the two dates in it. Programs that also check names compare the address they connect to with the names in the certificate. The private key never needs to leave the server. Whoever has it can pose as that server.

## The three CAs

The [`pki` role](../../../roles/pki.md) creates three CAs:

```text
  root CA
    |-- internode CA   signs the certificates that nodes show each other (port 7000)
    |-- client CA      signs the certificates that nodes show to clients (port 9042)
```

The root CA signs the two lower CAs and nothing else. After the first run its key is needed again only to create a new lower CA, so it can be kept offline: see [Offline root](../../../roles/pki.md#offline-root).

What trusts what, from lesson 9 on:

| Connection | The node shows | The other side checks it with |
|---|---|---|
| Node to node, port 7000 | `internode.pem`, from the internode CA | `internode-ca.pem` |
| Client to node, port 9042 | `client.pem`, from the client CA | `client-ca-chain.pem`: the client CA and the root CA |

A node trusts only the internode CA for other nodes. If nodes later check each other's certificates (mutual TLS), a certificate for an application, which comes from the client CA, cannot pass as a node.

## Where the keys live

| Key | Where it is made | Where it stays | Protection |
|---|---|---|---|
| The three CA keys | On the control node, by Ansible | `pki/` in the project | Encrypted with a passphrase from the encrypted file |
| The key of each node certificate | On the node | `/etc/cassandra/tls` on the node | Not encrypted. Readable only by the `cassandra` user (mode `0600`) |

A node key never leaves its node. The node sends only a signing request to the control node, and gets back only the signed certificate.

Why the node keys are not encrypted: keys that OpenSSL encrypts with its default settings stopped Cassandra 5.0.9 on Java 17 with `PBES2 SecretKeyFactory not available`. An older format works, but Cassandra would then need the password in `cassandra.yaml`, on the same server. An unencrypted key with strict file modes gives nearly the same protection and is simpler (opinion). See [PEM-based TLS](../../../roles/cassandra.md#pem-based-tls-cassandra-41) in the `cassandra` role documentation.

## Names and lifetimes

Each node certificate holds these names, called subject alternative names (SAN):

- `DNS:` with the inventory name, for example `DNS:cass-01`
- `IP:` with the main IPv4 address that Ansible finds on the node
- `IP:` with `node_ip`, from the setting below, so that the address Cassandra uses is always in it. When it is the same as the main address, it appears once.

The lifetimes are the defaults of the role:

| Certificate | Lifetime |
|---|---|
| Node certificates | 90 days |
| Internode CA and client CA | 2 years |
| Root CA | 4 years |

The role renews a node certificate when it has 30 days or less left, and makes a new key each time. It does this only when a playbook with the role runs. Nothing on the nodes renews a certificate by itself, so a playbook with the role must run at least every 30 days. From lesson 9 on, `playbooks/cassandra.yml` is such a playbook. Lesson 14 covers rotation.

Each node certificate is valid from 5 minutes before it was signed, to allow for small clock differences between the control node and the nodes. Larger differences are for the time service of lesson 4 to prevent.

## TLS policy (opinion)

The defaults below are one way to run a private CA for Cassandra. They are opinions, not Cassandra requirements. They were checked against the sources below on 2026-12-24. A company policy comes first: when it says otherwise, change the variables.

| Choice | Default | Variables |
|---|---|---|
| ECDSA P-384 keys and SHA-384 signatures for all CAs and certificates | `secp384r1`, `sha384` | `pki_key_curve`, `pki_digest` |
| Three CAs: root, internode and client | | |
| Lifetimes: 90 days for node certificates, 2 years for lower CAs, 4 years for the root. Renewal with 30 days left | `90`, `730`, `1461`, `30` | `pki_server_days`, `pki_lower_ca_days`, `pki_root_ca_days`, `pki_renew_days` |
| A new key at each renewal | always | |
| Keys made on the node. PEM files with unencrypted keys and strict file modes | PEM | |

Why P-384 (opinion): Mozilla reports that most public roots and intermediates already use stronger algorithms like P-384, and P-384 stays clear of the P-256 CA keys that Chrome plans to stop trusting on the public web. No source below says that P-384 lasts longer than P-256 against quantum attacks: both fall under the same NIST dates. Short node lifetimes keep a later change of algorithm small.

What the sources say, in short:

- NIST SP 800-186 lists P-256 and P-384 among the curves allowed for ECDSA.
- NIST IR 8547 lists ECDSA as "Deprecated after 2030" and "Disallowed after 2035", for P-256 and P-384 alike. In a statement of 2026-12-03, NIST says it will soon release a more aggressive timeline.
- The Chrome Security Team intends to stop trusting CA keys with ECDSA P-256 for the public web from 2027-03-15. Locally trusted private CAs, like this one, are not affected.
- Mozilla says that most intermediate and root certificates already use stronger algorithms like P-384 and RSA-4096.

The full list, with every choice of the role, is in [TLS policy (opinion)](../../../roles/pki.md#tls-policy-opinion) in the `pki` role documentation.

Sources:

- NIST SP 800-186: <https://csrc.nist.gov/pubs/sp/800/186/final>
- NIST IR 8547: <https://nvlpubs.nist.gov/nistpubs/ir/2026/NIST.IR.8547.pdf>
- NIST Statement on Implications of Recent Research on Cryptographic Security: <https://www.nist.gov/pqc/nist-statement-implications-recent-research-cryptographic-security>
- Chrome Security Team, Keeping HTTPS Connections Safe in Chrome: <https://blog.google/security/keeping-https-connections-safe-in-chrome/>
- Mozilla, Accelerating our post-quantum transition: <https://blog.mozilla.org/en/mozilla/post-quantum-transition/>

## Add the passphrases

Each CA key is encrypted with its own passphrase. The passphrases go in the encrypted file from lesson 7. Open it:

```bash
ansible-vault edit inventory/group_vars/all/vault.yml
```

The example values from lesson 7 are for a self-hosted AxonOps server, which this course does not need. Replace the contents with three passphrases:

```yaml
---
vault_pki_root_ca_passphrase: "ReplaceWithALongRandomPassphrase1"
vault_pki_internode_ca_passphrase: "ReplaceWithALongRandomPassphrase2"
vault_pki_client_ca_passphrase: "ReplaceWithALongRandomPassphrase3"
```

Make each one long and random, for example 32 characters from a password manager, and store a copy there too. Without its passphrase a CA key cannot be opened, and the role cannot change a passphrase later.

Save and close the editor. `ansible-vault edit` encrypts the file again.

## Where the CA lives

Add these lines to the end of `inventory/group_vars/cassandra.yml`:

```yaml
# Certificates. The CA lives in the pki folder of the project, on the control node.
pki_dir: "{{ inventory_dir | dirname }}/pki"
pki_server_extra_san:
  - "IP:{{ node_ip }}"
```

- `inventory_dir` is the folder of the inventory, `inventory`. Its parent is the project folder, so `pki_dir` is `~/axonops-project/pki`. The default of the role is a `pki` folder next to the playbook. Setting it here gives every playbook the same CA, also the playbooks that come with the collection.
- `pki_server_extra_san` adds `node_ip` to the names in each certificate.

`pki/` holds the CA keys, so it must never reach Git, also when the keys are encrypted. Add it to `.gitignore`:

```text
collections/
.vault_pass
pki/
```

## The playbook

Create `playbooks/certificates.yml`:

```yaml
---
- name: Create the CAs and the node certificates
  hosts: cassandra
  become: true
  pre_tasks:
    # The pki role needs the cassandra user. The cassandra role creates it with the
    # same arguments, so it reports no change later.
    - name: Create the cassandra user
      ansible.builtin.user:
        name: cassandra
        home: /var/lib/cassandra
        shell: /bin/bash
        comment: "Created by Ansible"
  roles:
    - role: axonops.axonops.pki
      vars:
        pki_root_ca_passphrase: "{{ vault_pki_root_ca_passphrase }}"
        pki_internode_ca_passphrase: "{{ vault_pki_internode_ca_passphrase }}"
        pki_client_ca_passphrase: "{{ vault_pki_client_ca_passphrase }}"
```

- `pre_tasks` run before the roles. The node files belong to the `cassandra` user, and the `pki` role stops when the user does not exist. On `cass-01` the `cassandra` role created it in lesson 5. The task matters for the servers that lesson 9 adds, where the certificates come before Cassandra.
- The play runs on the Cassandra servers, but the CA work runs on the control node. The output shows those tasks as `cass-01 -> localhost`. Before it creates a CA, the role checks the nodes for the trust file of an earlier CA, which is why the play names the nodes.
- The CA tasks run as the user who runs Ansible, without `sudo`. `become: true` applies to the tasks on the nodes.
- The passphrases are passed to this role only, here in the play. The root passphrase is needed only when a CA is created.

## Run it

```bash
ansible-playbook playbooks/certificates.yml
```

Ansible asks for the vault password. The first run creates the three CAs, then a key, a signing request and a certificate on `cass-01`. Tasks that run on the control node show `cass-01 -> localhost`. The recap shows `failed=0`.

## Check the result

On the control node, in the project folder:

```bash
ls -l pki pki/*
find pki -name '*.key'
head -1 pki/root/ca.key
```

- `pki` holds three folders, `root`, `internode` and `client`, each with `ca.key` and `ca.crt`. The folders are mode `drwx------` (`0700`), the keys `-rw-------` (`0600`).
- `find` lists the three CA keys and nothing else. No node key is on the control node.
- The first line of each CA key is `-----BEGIN ENCRYPTED PRIVATE KEY-----`. An unencrypted key would start with `-----BEGIN PRIVATE KEY-----`.

On `cass-01`, after logging in with `ssh`:

```bash
sudo ls -l /etc/cassandra/tls /etc/cassandra/tls/internode.d
```

| File | Owner | Mode |
|---|---|---|
| `internode.pem`, `client.pem`: key, certificate and CA in one file | `cassandra cassandra` | `-rw-------` |
| `internode-ca.pem`, `client-ca.pem`, `client-ca-chain.pem`: CA certificates only | `cassandra cassandra` | `-rw-r--r--` |
| `internode.d/10-key.pem`: the key | `cassandra cassandra` | `-rw-------` |
| `internode.d/20-cert.pem`, `internode.d/30-chain.pem`: the certificate and its CA | `cassandra cassandra` | `-rw-r--r--` |

`client.d` holds the same three files for the client port. `/etc/cassandra/tls` itself belongs to `root` and the `cassandra` group, mode `0750`, so other users cannot open the files in it. That is why the commands use `sudo`.

Read the internode certificate:

```bash
sudo openssl x509 -in /etc/cassandra/tls/internode.d/20-cert.pem -noout -text
```

Look for these lines. The values are examples:

| Line | Meaning |
|---|---|
| `Signature Algorithm: ecdsa-with-SHA384` | Signed with SHA-384 |
| `Issuer: CN = Cassandra internode CA` | Signed by the internode CA |
| `Not Before: Dec 25 07:43:14 2026 GMT` and `Not After : Mar 25 07:48:14 2027 GMT` | `Not After` is 90 days after the certificate was signed. `Not Before` is 5 minutes before it |
| `NIST CURVE: P-384` | The key is ECDSA P-384 |
| `DNS:cass-01, IP Address:10.0.0.21` | The names. The address is the `node_ip` of the node |
| `TLS Web Server Authentication, TLS Web Client Authentication` | A node acts as a server and as a client towards other nodes |

The client certificate in `client.d/20-cert.pem` looks the same, with `Cassandra client CA` as the issuer and `TLS Web Server Authentication` only.

Check that each certificate leads back to the root CA:

```bash
sudo openssl verify -CAfile /etc/cassandra/tls/client-ca-chain.pem -untrusted /etc/cassandra/tls/internode.d/30-chain.pem /etc/cassandra/tls/internode.d/20-cert.pem
sudo openssl verify -CAfile /etc/cassandra/tls/client-ca-chain.pem /etc/cassandra/tls/client.d/20-cert.pem
```

Each command prints the file name followed by `OK`. `client-ca-chain.pem` holds the root CA, which signed both lower CAs. `-untrusted` gives the internode CA as a link in the chain without trusting it.

## Run it again

Back on the control node:

```bash
ansible-playbook playbooks/certificates.yml
```

The recap shows `changed=0`. The CAs exist and the certificate has more than 30 days left, so nothing is created or renewed.

## Back up pki/

`pki/` holds the CA keys. Without them no new certificate can be signed from the same CAs. Losing the folder means a new CA, and new trust files on every node and every client.

- Copy the whole folder to a backup, for example an encrypted store. Keep each `ca.key` with its `ca.crt`.
- Keep the passphrases apart from that backup. They are in the encrypted file and in the password manager.
- Back it up again after a run that creates a CA.

## A company CA instead

The `pki` role is one way to get the files. Cassandra only needs the files: the `cassandra` role takes their paths, so certificates from a company CA work as well. Copy to each node one PEM file with the unencrypted key, the certificate and its CA chain, and a file with the trusted CA certificates. Then point the TLS settings of lesson 9 at those files instead. Renewal is then up to the process of the company CA. See [Other ways to get certificates](../../../roles/pki.md#other-ways-to-get-certificates).

## If something goes wrong

| Message | Cause |
|---|---|
| `'vault_pki_root_ca_passphrase' is undefined` | The name in the encrypted file differs, or the file is not in `inventory/group_vars/all/` |
| `pki_root_ca_passphrase is empty, but these CAs have to be created` | The value in the encrypted file is empty |
| `pki_internode_ca_passphrase does not open .../internode/ca.key` | The passphrase changed after the CA was created. Restore the old one |
| `The user cassandra does not exist on cass-01` | The `pre_tasks` section is missing from the playbook |
| `These CAs do not exist in ... But these nodes already hold /etc/cassandra/tls/internode-ca.pem` | `pki_dir` points to another folder, or `pki/` was lost. Restore it from the backup. The role stops so that it does not create new CAs that no node trusts |

## Next

Lesson 9 of this course is [Three-node cluster with TLS](../cluster-with-tls/). The [course page](../cloud.md) lists all lessons.

Further reading: [`pki` role](../../../roles/pki.md), [`cassandra` role, SSL/TLS configuration](../../../roles/cassandra.md#ssltls-configuration)
