[Back to the collection README](../../README.md)

# Getting started: from no Ansible to a monitored Cassandra cluster

This course starts with a machine that has never run Ansible. It ends with a three-node Apache Cassandra® cluster monitored by a self-hosted AxonOps server, all built from one small project.

No knowledge of Ansible, Ansible Galaxy or AxonOps is assumed. Basic Linux skills are: opening a terminal, editing a text file and connecting to a server with SSH.

## Choose a course

Two questions decide which course to follow.

**Is there already a Cassandra cluster?** A cluster that runs and holds data needs a different approach from new servers: the AxonOps agents are added to it, and nothing else is changed.

**Where should AxonOps run?** AxonOps Cloud is the recommended choice, because there is nothing to install or look after except the agents. A self-hosted AxonOps server runs on a machine of its own.

| | AxonOps Cloud (recommended) | Self-hosted AxonOps |
|---|---|---|
| **New cluster** | [A new cluster on AxonOps Cloud](new-cluster/cloud.md). Some of its lessons are not written yet | [The lessons below](#lessons): a new cluster and an AxonOps server, without HTTPS or logins. A secured course is being written: [A new cluster with a self-hosted AxonOps server](new-cluster/self-hosted.md) |
| **Existing cluster** | [Connect an existing cluster to AxonOps Cloud](existing-cluster/cloud.md) | [Connect an existing cluster to a self-hosted AxonOps server](existing-cluster/self-hosted.md) |

The courses share their first lessons. The rest of this page describes the course for a new cluster with a self-hosted AxonOps server.

## How the pieces fit together

| Term | Meaning |
|---|---|
| Ansible | A tool that sets up servers from text files. It connects over SSH, so the servers need no Ansible software |
| Control node | The machine Ansible runs on, such as a laptop or an admin server |
| Inventory | The file that lists the servers |
| Playbook | The file that says what to do to the servers |
| Role | A ready-made set of steps, such as "install Cassandra" |
| Collection | A package of roles |
| Ansible Galaxy | The public website that collections are downloaded from |

This repository is a collection named `axonops.axonops`. There is no need to clone or edit it. Ansible downloads it from Galaxy into a separate project, and that project holds only the server list, the settings and a few short playbooks. The course builds that project.

```text
  Ansible Galaxy
        |
        |  axonops.axonops collection (roles)
        v
  control node  ---- SSH ---->  servers
  (the project: inventory, settings, playbooks)
```

### Terms used in the lessons

| Term | Meaning |
|---|---|
| `become` | Running a task as root, through `sudo`. Lesson 2 shows it |
| `--limit` | An option that runs a playbook on some of the servers only, for example `--limit cass-01` |
| `--check` | An option that runs a playbook as a dry run: Ansible reports what would change and changes nothing |
| systemd | The service manager of most Linux systems. `systemctl` starts, stops and restarts a service, and `journalctl` shows its log |
| Java agent | A `.jar` file that a Java program loads when it starts, named with the `-javaagent:` option. The AxonOps Java agent runs inside Cassandra and collects its metrics |
| JMX | The management interface of a Java program. `nodetool` uses it to talk to Cassandra |
| `nodetool` | The command line tool that comes with Cassandra, for example `nodetool status` |
| `UN` | Up and Normal: the state of a healthy node in the output of `nodetool status` |
| Drain | `nodetool drain`, run before a restart: the node writes its memory to disk and stops accepting requests |

## Lessons

Each lesson adds one idea to the same project. Work through them in order.

### Part 1: Ansible basics

| # | Lesson | New idea | Result |
|---|---|---|---|
| 1 | [First playbook](01-first-playbook/) | Playbooks, tasks, running twice safely | Ansible installed and working |
| 2 | [Connect to a server](02-connect-to-a-server/) | Inventory, SSH, `become` | Ansible controls a remote server |
| 3 | [Install the collection](03-install-the-collection/) | Galaxy, collections, roles | The server is checked and ready |

### Part 2: Cassandra

| # | Lesson | New idea | Result |
|---|---|---|---|
| 4 | [Single-node Cassandra](04-single-node-cassandra/) | Variables | A running Cassandra node |
| 5 | [Change settings](05-change-settings/) | `group_vars`, previewing a change | A setting changed safely |
| 6 | [Three-node cluster](06-three-node-cluster/) | One server at a time with `serial` | A three-node cluster |

### Part 3: AxonOps

| # | Lesson | New idea | Result |
|---|---|---|---|
| 7 | [Store secrets](07-store-secrets/) | Ansible Vault | Passwords encrypted in the project |
| 8 | [AxonOps server](08-axonops-server/) | A second group of servers | The AxonOps dashboard |
| 9 | [Connect the agents](09-connect-the-agents/) | A hand-written playbook | The cluster visible in AxonOps |

Already running Cassandra? Follow one of the [courses for an existing cluster](#choose-a-course) instead. Do not run the `prepare.yml` or `cassandra.yml` playbooks against existing servers.

## What is needed

A control node. Linux is the simplest choice. On Windows, use Windows Subsystem for Linux (WSL), because Ansible does not run on Windows directly. macOS works, with extra packages in lesson 8.

Servers. Use virtual machines that can be deleted afterwards, either in the cloud or on a local computer. Every server needs SSH access, a user with `sudo` rights, Python 3 and internet access.

| From lesson | Servers in total | Suggested size |
|---|---|---|
| 1 | None | |
| 2 | 1 | 2 CPUs, 4 GB RAM, 20 GB disk |
| 6 | 3 | The same for each |
| 8 | 4 | 4 CPUs, 8 GB RAM, 40 GB disk for the fourth |

The lessons were tested with Ubuntu 24.04 on the control node and the servers, ansible-core 2.21 and collection 0.8.0. The servers were containers, so the kernel settings that the roles apply on real machines were not part of the test. The roles also support Debian, Rocky Linux and Red Hat Enterprise Linux. Those use other package names, and Red Hat systems often run a firewall that must allow the ports named in lessons 6 and 8.

> [!WARNING]
> Use new servers for this course. Its playbooks install and restart software, so they must not be run against servers that hold real data.

## Following along

Each lesson folder holds only the files that the lesson adds or changes, at the same paths they have in the project. Type them in or copy them. When a lesson repeats an existing file name, its version replaces the earlier one.

Addresses that start with `192.0.2.` and `10.0.0.` are placeholders. Replace them with the real server addresses. Commands run on the control node, in the project folder, unless a step says otherwise.
