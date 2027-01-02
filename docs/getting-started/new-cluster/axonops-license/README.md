Course: [new cluster with a self-hosted AxonOps server](../self-hosted.md)

> [!NOTE]
> This lesson has not been run as part of the course yet.

# AxonOps license

Decide whether to use an AxonOps license, and put the organization name and the license key in the encrypted file before anything of AxonOps is installed.

## What this lesson covers

- With or without a license, and where to get one
- The organization name and why it must match the license
- Adding two values to the encrypted file
- Going on without a license

## Files

| File | Purpose |
|---|---|
| [`inventory/group_vars/all/vault.yml.example`](inventory/group_vars/all/vault.yml.example) | The whole encrypted file after this lesson, with example values |

## With or without a license

A self-hosted AxonOps server runs without a license key, with fewer features. A license key unlocks the rest. What each plan includes is on the [AxonOps pricing page](https://axonops.com/pricing/). This course does not repeat it, because the plans can change.

One difference matters for this course: logins through a directory or single sign-on, in lessons 14 and 15, need a license. Without a key, axon-server ignores the LDAP and SAML settings, and the `server` role prints a warning that says so. The dashboard then has no login, and anyone who can reach it sees the cluster.

To get a license key, ask the organization's AxonOps account manager for its key, or ask for a trial license at <https://axonops.com/contact/>.

## The organization name

axon-server and every agent use the same organization name. With a license, it must be the name that the license was issued for, letter for letter, in the same case. The [AxonOps server installation guide](https://axonops.com/docs/installation/axon-server/axonserver_install/) says so, and it also says that these values cannot be found on `console.axonops.com`. They come from AxonOps with the license.

The `server` role of this collection accepts lower case letters, digits and dashes only, starting with a letter and not ending with a dash. If the name from AxonOps does not fit that rule, ask AxonOps support before going on.

Without a license, choose a name that fits the rule, for example the company name in lower case.

The organization name is not a secret. It goes in the encrypted file anyway, next to the license key, so that axon-server and the agents read one value.

## Put them in the encrypted file

Do not replace the contents of the encrypted file: it holds the passphrases of the CAs and the passwords of lessons 10 and 11. Open it:

```bash
ansible-vault edit inventory/group_vars/all/vault.yml
```

Keep the lines that are there and add these two at the end, with the real values:

```yaml
vault_axonops_org_name: "example-org"
vault_axonops_license_key: "the license key"
```

Without a license, leave the key empty:

```yaml
vault_axonops_org_name: "example-org"
vault_axonops_license_key: ""
```

Save and close the editor. `ansible-vault edit` encrypts the file again. The whole file is in [`vault.yml.example`](inventory/group_vars/all/vault.yml.example).

Copy the license key in one piece, with no line break and no extra character. axon-server rejects a key with an extra character.

Check that Ansible can read the organization name:

```bash
ansible cass-01 -m debug -a "var=vault_axonops_org_name"
```

```text
Vault password:
cass-01 | SUCCESS =>
    vault_axonops_org_name: example-org
```

The output shows the real organization name instead of `example-org`.

> [!WARNING]
> Never print the license key with `debug`. The output of a terminal often ends up in logs, tickets or screen shares.

## Keeping the key out of Ansible

Teams that do not let Ansible hold the license key can leave it empty. The `server` role does not stop when the key is empty. It prints a warning and installs axon-server without a license.

Do not add the key to `/etc/axonops/axon-server.yml` by hand. The `server` role writes that whole file at every run, so a line added by hand disappears at the next run, and axon-server restarts without it.

axon-server 2.0.20 and later can also read the license key from an environment variable, according to the AxonOps release notes.

<!-- TODO(owner): name the environment variable for the license key and where it is documented publicly. The release notes (2026-02-03, axon-server 2.0.20) say only "Support setting licence key via environment variable". Until then this section cannot show the steps. -->

Whichever way the key reaches axon-server, lesson 16 checks that the license is active.

## Without a license

Leave the key empty, as shown above, and go on with the course. The lessons point out where a step needs a license.

> [!WARNING]
> Without a license there is no login to the dashboard. Do not open it to the network. Lesson 13 keeps it closed to other machines, and it is then reached through an SSH tunnel from the control node only.

## If something goes wrong

| Message | Cause |
|---|---|
| `Decryption failed` | The vault password is wrong |
| `axon_server_org_name '...' is invalid` in lesson 13 | The organization name does not fit the rule in [The organization name](#the-organization-name) |

## Next

Go back to the [course page](../self-hosted.md).
