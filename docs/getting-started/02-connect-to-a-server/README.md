[Back to the course](../README.md) | Previous: [1. First playbook](../01-first-playbook/) | Next: [3. Install the collection](../03-install-the-collection/)

> [!NOTE]
> On a course for an existing cluster, use one of the Cassandra servers instead of a new one: this lesson only reads from it. Go back to the course page for [AxonOps Cloud](../existing-cluster/cloud.md) or [self-hosted AxonOps](../existing-cluster/self-hosted.md) at the end.

# 2. Connect to a server

List a server in an inventory and run commands on it through Ansible.

## What this lesson covers

- The inventory: which servers exist and how they are grouped
- `ansible.cfg`: the project's own Ansible settings
- Running commands as root with `become`

## Before starting

One new server is needed. See [what is needed](../README.md#what-is-needed).

Ansible uses ordinary SSH with keys. Connect by hand first, with the server's own user name and address:

```bash
ssh ubuntu@192.0.2.21
```

Answer `yes` if SSH asks whether to trust the server, then type `exit`. If SSH asks for a password, set up a key and try again:

```bash
ssh-keygen -t ed25519            # only if there is no key yet
ssh-copy-id ubuntu@192.0.2.21
```

If the server came with a key file, connect with `ssh -i ~/key.pem ubuntu@192.0.2.21` and add the line `ansible_ssh_private_key_file: ~/key.pem` below `ansible_user` in the inventory.

Ansible cannot connect until this works without a password.

While logged in to the server, also look up the address that the server itself uses:

```bash
hostname -I
```

Cloud servers often have two addresses: a public one for SSH and a private one that this command shows. If there are several, choose the one that the other servers can reach.

## Files

| File | Purpose |
|---|---|
| [`inventory/hosts.yml`](inventory/hosts.yml) | The list of servers |
| [`ansible.cfg`](ansible.cfg) | Ansible settings for this project |

## The inventory

Create the project's folders, then `inventory/hosts.yml`:

```bash
cd ~/axonops-project
mkdir -p inventory/group_vars/all playbooks
```

```yaml
---
all:
  vars:
    ansible_user: ubuntu          # the SSH user on the servers; must be able to use sudo
  children:
    cassandra:
      hosts:
        cass-01:
          ansible_host: 192.0.2.21   # the address used for SSH
          node_ip: 10.0.0.21         # the server's own address, from the hostname -I command
```

- `cass-01` is the name Ansible uses for the server. It appears in the output and can be any name.
- `ansible_host` is the address Ansible connects to.
- `node_ip` is the server's own address. Ansible has no built-in meaning for it: it is a name chosen for this project, and lesson 4 gives it to Cassandra. If the server has only one address, use the same value for both.
- `cassandra` is a **group**. Playbooks refer to groups, so adding a server later means adding lines here and nothing else.
- `ansible_user` is the SSH user. Cloud images use different names, such as `ubuntu`, `debian`, `rocky` or `ec2-user`.

## The project settings

Create `ansible.cfg` in the project folder:

```ini
[defaults]
inventory = inventory/hosts.yml
callback_result_format = yaml
interpreter_python = auto_silent
deprecation_warnings = False
```

Ansible reads this file only when it is run from the project folder. The first line tells it where the inventory is. The others make the output shorter and easier to read.

## Run it

```bash
ansible all -m ping
```

```text
cass-01 | SUCCESS =>
    ansible_facts:
        discovered_interpreter_python: /usr/bin/python3.12
    changed: false
    ping: pong
```

`pong` means that Ansible logged in and found Python. `all` means every server in the inventory, and `-m` names a module.

Simple commands can be run the same way. This one shows the disk space on every server:

```bash
ansible all -a "df -h /"
```

## Become root

Installing software needs root. Compare these two commands:

```bash
ansible all -a whoami
ansible all -a whoami --become
```

The first prints `ubuntu` and the second prints `root`. `--become` tells Ansible to use `sudo`. Playbooks have the same setting, written `become: true`.

If `sudo` asks for a password on the servers, add `--ask-become-pass` (or `-K`) to this command and to every `ansible-playbook` command in later lessons.

## If something goes wrong

| Message | Cause |
|---|---|
| `UNREACHABLE` with `Permission denied (publickey` | Wrong `ansible_user`, or the SSH key is not on the server |
| `UNREACHABLE` with `Connection timed out` | Wrong address, or a firewall blocks port 22 |
| `Missing sudo password` or `a password is required` | Add `--ask-become-pass` |
| `provided hosts list is empty` | The command was not run from the project folder |

## Next

[3. Install the collection](../03-install-the-collection/) downloads the AxonOps roles and uses two of them.

Further reading: [Ansible: how to build an inventory](https://docs.ansible.com/ansible/latest/inventory_guide/intro_inventory.html)
