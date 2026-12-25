[Back to the course](../README.md) | Previous: [6. Three-node cluster](../06-three-node-cluster/) | Next: [8. AxonOps server](../08-axonops-server/)

> [!NOTE]
> On a course for an existing cluster, go back to the course page for [AxonOps Cloud](../existing-cluster/cloud.md) or [self-hosted AxonOps](../existing-cluster/self-hosted.md) at the end of this lesson. The course for an existing cluster on AxonOps Cloud replaces the example values later. The self-hosted course keeps them.

> [!NOTE]
> On the course for a [new cluster on AxonOps Cloud](../new-cluster/cloud.md), create the file with the example values shown here. That course replaces them with its own values in later lessons. Go on with [Certificates](../new-cluster/certificates/) at the end of this lesson.

# 7. Store secrets

Put passwords in an encrypted file, so that the project can be shared or stored in Git.

## What this lesson covers

- Encrypting a file with Ansible Vault
- The `all` group
- Using an encrypted value

## Files

| File | Purpose |
|---|---|
| [`inventory/group_vars/all/vault.yml.example`](inventory/group_vars/all/vault.yml.example) | The secrets to fill in |
| [`ansible.cfg`](ansible.cfg) | Adds `ask_vault_pass` |

## Create the secrets file

Every server belongs to a built-in group named `all`. A group's settings can be one file or a folder of files, and this lesson uses a folder to keep secrets apart from other settings.

Create `inventory/group_vars/all/vault.yml`:

```yaml
---
vault_axonops_license_key: ""
vault_opensearch_admin_password: "ReplaceWithALongPassword123"
```

- The license key comes from AxonOps. Leave it empty to follow the course without one: the server then accepts up to three monitored nodes, which is what lesson 9 uses.
- OpenSearch is one of the databases that lesson 8 installs. Choose a password of 16 or more letters and digits that starts with a letter. Leave out symbols: in collection 0.8.0 some of them break a configuration file in lesson 8.

The `vault_` prefix is a naming habit. It shows at a glance that a value comes from the encrypted file.

## Encrypt it

```bash
ansible-vault encrypt inventory/group_vars/all/vault.yml
```

Choose a vault password and store it in a password manager. The file cannot be read without it.

The file now starts with `$ANSIBLE_VAULT;1.1;AES256` followed by numbers. These commands work with it:

| Command | Purpose |
|---|---|
| `ansible-vault view inventory/group_vars/all/vault.yml` | Show the contents |
| `EDITOR=nano ansible-vault edit inventory/group_vars/all/vault.yml` | Change the contents. `EDITOR` chooses the text editor, which is `vi` otherwise |

> [!WARNING]
> Encrypt the file before the first `git commit`. A password that was committed unencrypted stays in the Git history.

## Use it

Ansible needs the vault password from now on, for every playbook. Add one line to the end of `ansible.cfg` so that it asks:

```ini
ask_vault_pass = True
```

Check that Ansible can read a value:

```bash
ansible cass-01 -m debug -a "var=vault_opensearch_admin_password"
```

```text
Vault password:
cass-01 | SUCCESS =>
    vault_opensearch_admin_password: ReplaceWithALongPassword123
```

This prints the password on the screen, so use it only to test.

## If something goes wrong

| Message | Cause |
|---|---|
| `Decryption failed` | The vault password is wrong |
| `Input is not vault encrypted data` | The file has not been encrypted yet |
| `'vault_opensearch_admin_password' is undefined` | The file is not in `inventory/group_vars/all/` |

## Next

[8. AxonOps server](../08-axonops-server/) uses both secrets.

Further reading: [Ansible Vault](https://docs.ansible.com/ansible/latest/vault_guide/index.html)
