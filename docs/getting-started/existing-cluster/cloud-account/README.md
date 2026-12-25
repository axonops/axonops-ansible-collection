Course: [existing cluster on AxonOps Cloud](../cloud.md) | [new cluster on AxonOps Cloud](../../new-cluster/cloud.md)

> [!NOTE]
> On the course for a [new cluster on AxonOps Cloud](../../new-cluster/cloud.md), this is lesson 12. Do not replace the contents of the encrypted file: it holds the passphrases of the CAs and the passwords of lessons 10 and 11. Open it with `ansible-vault edit inventory/group_vars/all/vault.yml`, keep the eight lines that are there, and add the two lines of [Put them in the encrypted file](#put-them-in-the-encrypted-file) at the end. The whole file is in [`vault.yml.example`](../../new-cluster/connect-to-cloud/inventory/group_vars/all/vault.yml.example) of lesson 13. Go on with [Connect to AxonOps Cloud](../../new-cluster/connect-to-cloud/) at the end of this lesson.

# AxonOps Cloud account

Put the two values that connect the agents to the right AxonOps Cloud organization in the encrypted file, and check that the servers can reach AxonOps Cloud.

## What this lesson covers

- The organization name and the agent key
- Changing an encrypted file
- Checking an outgoing connection

## Files

| File | Purpose |
|---|---|
| [`inventory/group_vars/all/vault.yml.example`](inventory/group_vars/all/vault.yml.example) | The two values to fill in |

## Find the two values

Log in to the AxonOps Cloud console at <https://console.axonops.cloud>.

| Value | Where it is |
|---|---|
| Organization name | Next to the logo at the top of the console |
| Agent key | **Agent setup**, then **Agent keys** |

<!-- TODO(owner): check in the console and add: (1) what to do when the Agent keys list is empty (how to create a key), (2) the format of the organization name (case, characters) and whether it must be copied exactly as shown next to the logo. -->

Copy the organization name exactly as the console shows it.

An agent key is not an API token. AxonOps Cloud refuses an API token from the agent, so copy the key from **Agent keys**.

Treat the agent key like a password. The organization name goes in the same file, so that the two values that belong together stay together.

## Put them in the encrypted file

The file from the [Store secrets](../../07-store-secrets/) lesson holds example values for a self-hosted server, which this course does not need. Open it:

```bash
ansible-vault edit inventory/group_vars/all/vault.yml
```

Replace its contents with the two real values:

```yaml
---
vault_axonops_org_name: "example-org"
vault_axonops_agent_key: "the agent key"
```

Save and close the editor. `ansible-vault edit` encrypts the file again.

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
> Never print the agent key with `debug`. The output of a terminal often ends up in logs, tickets or screen shares.

## Check the connection

The agent connects from each Cassandra server to `agents.axonops.cloud` over HTTPS, on port 443. The connection is upgraded to a WebSocket, so a proxy or firewall in the way must support WebSocket.

On one of the Cassandra servers, after logging in with `ssh`:

```bash
curl https://agents.axonops.cloud/test.html
```

The same test from the control node, on every Cassandra server at once:

```bash
ansible cassandra -a "curl -sS https://agents.axonops.cloud/test.html"
```

The answer is one line of text:

```text
AxonOps Agent Test Page
```

Firewalls that filter by address can use the lists at <https://agents.axonops.cloud/ips-v4> and <https://agents.axonops.cloud/ips-v6>. All the connections that the course needs are in [Firewall rules](../cloud.md#firewall-rules).

Servers that reach the internet only through a proxy need an extra setting for the agent. The next lesson shows where it goes. The playbooks in this collection do not set up a proxy.

## If something goes wrong

| Message | Cause |
|---|---|
| `Decryption failed` | The vault password is wrong |
| `curl: (6) Could not resolve host` | The server cannot look up internet names. It may need a proxy |
| `curl: (7)` or `curl: (28)`, or no answer | A firewall blocks the connection |

## Next

Go back to the [course page](../cloud.md).
