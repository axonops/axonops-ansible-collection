[Back to the course](../README.md) | Previous: [2. Connect to a server](../02-connect-to-a-server/) | Next: [4. Single-node Cassandra](../04-single-node-cassandra/)

> [!NOTE]
> On a course for an existing cluster, stop before "Use a role" and go back to the course page for [AxonOps Cloud](../existing-cluster/cloud.md) or [self-hosted AxonOps](../existing-cluster/self-hosted.md).

> [!NOTE]
> On the course for a [new cluster on AxonOps Cloud](../new-cluster/cloud.md), set the version in `requirements.yml` to the one named in [What is needed](../new-cluster/cloud.md#what-is-needed). Version 0.9.0 has no `pki` role. Do the whole lesson, then go on with [Time synchronization](../new-cluster/time/).

# 3. Install the collection

Download the AxonOps collection from Ansible Galaxy, then use two of its roles to check and prepare the server.

## What this lesson covers

- Galaxy, collections and roles
- Fixing the collection version with `requirements.yml`
- Reading a failure

## Files

| File | Purpose |
|---|---|
| [`requirements.yml`](requirements.yml) | Which collection to download, and which version |
| [`ansible.cfg`](ansible.cfg) | Adds `collections_path` |
| [`.gitignore`](.gitignore) | Keeps downloaded and secret files out of Git |
| [`playbooks/prepare.yml`](playbooks/prepare.yml) | Prepares the servers |

## Collections and roles

Installing Cassandra takes dozens of tasks. A **role** packages those tasks so that a playbook can use them by name. A **collection** is a set of roles that is published and versioned together.

Create `requirements.yml`:

```yaml
---
collections:
  - name: axonops.axonops
    version: "0.9.0"
```

Always set the version. Without it, two people who set up the project on different days can get different roles.

Add one line to `ansible.cfg` so that the collection is stored inside the project:

```ini
[defaults]
inventory = inventory/hosts.yml
collections_path = ./collections
callback_result_format = yaml
interpreter_python = auto_silent
deprecation_warnings = False
```

Create `.gitignore`. The `collections` folder can be downloaded again at any time, so it does not belong in version control:

```text
collections/
.vault_pass
```

Download the collection:

```bash
ansible-galaxy collection install -r requirements.yml
```

The output includes `axonops.axonops:0.9.0 was installed successfully`. The roles are now in `collections/ansible_collections/axonops/axonops/roles`. Read them to see what they do, but do not edit them: the next download replaces the folder.

## Use a role

The `preflight` role checks whether a server is suitable for Cassandra. Create `playbooks/prepare.yml` with the version below. It is shorter than the file in the lesson folder, which is the finished version from the end of this lesson:

```yaml
---
- name: Prepare the servers
  hosts: cassandra
  become: true
  roles:
    - role: axonops.axonops.preflight
```

Instead of `tasks`, this playbook has `roles`. The full name is the collection followed by the role.

```bash
ansible-playbook playbooks/prepare.yml
```

## Read the failure

On a server without a time service this run fails. Servers that already have one pass. Later failures look the same as this one:

```text
TASK [axonops.axonops.preflight : Check for NTP installation] ******************
fatal: [cass-01]: FAILED! =>
    ...
...ignoring

TASK [axonops.axonops.preflight : Assert Chrony is installed] ******************
fatal: [cass-01]: FAILED! =>
    ...
    msg: Neither NTP nor Chrony is installed.

PLAY RECAP *********************************************************************
cass-01                    : ok=3    changed=0    unreachable=0    failed=1    skipped=0    rescued=0    ignored=2
```

Read it from the bottom up:

1. The recap shows `failed=1`, so the run stopped.
2. The last `fatal` block holds the reason, in its `msg` line. The role found neither of the two time services it knows.
3. Earlier `fatal` blocks that end with `...ignoring` are not the problem. The role expected that those checks might fail.

In every version, Cassandra uses timestamps to decide which write is the newest, so the clocks of all nodes must agree.

## Fix it

The collection has a role for this too. Add `chrony` above `preflight`, because roles run in the order listed:

```yaml
  roles:
    - role: axonops.axonops.chrony
    - role: axonops.axonops.preflight
```

Run the playbook again:

```bash
ansible-playbook playbooks/prepare.yml
```

The recap now shows `failed=0`. It still shows `ignored=1`, because the role looks for two different time services and only one is installed.

## If something goes wrong

| Message | Cause |
|---|---|
| `The role 'axonops.axonops.preflight' was not found` | The collection is not installed, or `collections_path` is missing from `ansible.cfg` |
| `Swap is enabled. Disable swap for Cassandra.` | Run `sudo swapoff -a` on the server and remove the swap line from `/etc/fstab` |

## Next

[4. Single-node Cassandra](../04-single-node-cassandra/) installs a database.

Further reading: [all roles in this collection](../../roles/README.md), [`preflight`](../../roles/preflight.md), [`chrony`](../../roles/chrony.md)
