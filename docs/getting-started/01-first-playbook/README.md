[Back to the course](../README.md) | Next: [2. Connect to a server](../02-connect-to-a-server/)

> [!NOTE]
> On a course for an existing cluster, go back to the course page for [AxonOps Cloud](../existing-cluster/cloud.md) or [self-hosted AxonOps](../existing-cluster/self-hosted.md) at the end of this lesson.

# 1. First playbook

Install Ansible and run a playbook on the control node itself. No servers are involved yet.

## What this lesson covers

- Installing Ansible
- Reading and running a playbook
- Why running the same playbook twice is safe

## Files

| File | Purpose |
|---|---|
| [`hello.yml`](hello.yml) | The first playbook |

## Install Ansible

On Ubuntu or Debian:

```bash
sudo apt update
sudo apt install -y pipx
pipx install --include-deps ansible
pipx ensurepath
```

On macOS, replace the first two commands with `brew install pipx`.

Close the terminal, open a new one, and check the result:

```bash
ansible --version
```

The first line shows a version, for example `ansible [core 2.21.7]`.

## Write the playbook

Create a folder for the project. Every later lesson works inside it.

```bash
mkdir ~/axonops-project
cd ~/axonops-project
```

Create `hello.yml` in that folder:

```yaml
---
- name: First playbook
  hosts: localhost
  tasks:
    - name: Show the operating system
      ansible.builtin.debug:
        msg: "This machine runs {{ ansible_facts['distribution'] }} {{ ansible_facts['distribution_version'] }}"

    - name: Create a file
      ansible.builtin.copy:
        dest: /tmp/hello-ansible.txt
        content: "Written by Ansible\n"
        mode: "0644"
```

- `hosts` says which machines to work on. `localhost` is the control node.
- `tasks` is a list of steps, run from top to bottom.
- `ansible.builtin.debug` and `ansible.builtin.copy` are **modules**. A module does one kind of job, such as printing a message or writing a file.
- `{{ ... }}` is replaced with a value. Here the values are facts that Ansible collects about the machine.

The file format is YAML, where indentation has meaning. Use spaces, never tabs, and keep the lines aligned as shown.

## Run it

```bash
ansible-playbook hello.yml
```

```text
TASK [Show the operating system] ***********************************************
ok: [localhost] => {
    "msg": "This machine runs Ubuntu 24.04"
}

TASK [Create a file] ***********************************************************
changed: [localhost]

PLAY RECAP *********************************************************************
localhost                  : ok=3    changed=1    unreachable=0    failed=0    skipped=0    rescued=0    ignored=0
```

Warnings about a missing inventory are expected. The inventory is added in lesson 2. A `CryptographyDeprecationWarning` comes from one of Ansible's own libraries and is harmless.

Check the last line after every run. `failed=0` and `unreachable=0` mean the playbook finished.

## Run it again

```bash
ansible-playbook hello.yml
```

This time the second task reports `ok` and the recap shows `changed=0`.

A playbook describes the result, not the steps to get there. The file already exists with the right content, so Ansible leaves it alone. This is called **idempotence**. It means a playbook that stopped halfway can be fixed and run again from the start.

## If something goes wrong

| Message | Cause |
|---|---|
| `ansible: command not found` | The terminal was not reopened after `pipx ensurepath` |
| `YAML parsing failed` or `mapping values are not allowed` | The indentation differs from the example, or contains a tab |

## Next

[2. Connect to a server](../02-connect-to-a-server/) moves from the control node to a real server.

Further reading: [Ansible: getting started](https://docs.ansible.com/ansible/latest/getting_started/index.html)
