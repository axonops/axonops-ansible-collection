[Back to the courses](../README.md)

# Connect an existing Cassandra cluster to a self-hosted AxonOps server

This course connects an Apache Cassandra® cluster that already runs, and holds data, to an AxonOps server of its own. It installs the AxonOps server on one new machine, then installs the AxonOps agents on the Cassandra servers and changes nothing else on them.

The cluster can come from Apache packages, a tar file or another tool. No cluster yet? See [Choose a course](../README.md#choose-a-course).

## What changes on each Cassandra server

Two agents connect a Cassandra server to AxonOps. `axon-agent` is a service that runs beside Cassandra and sends data to AxonOps. The Java agent is loaded by Cassandra itself and collects its metrics, so Cassandra must restart to load it.

1. The AxonOps package repository at `packages.axonops.com`, and the agent packages.
2. The `axonops` user, and the group memberships that let the two agents read each other's files.
3. The agent settings in `/etc/axonops`, the `axon-agent` service, which starts at once and at every boot, and a `sudo` rule that lets the `axonops` user start, stop, restart and check the status of the Cassandra service, and nothing else.
4. One line in `cassandra-env.sh` that loads the Java agent.
5. One restart of Cassandra, one node at a time, to load the Java agent. It is a separate step, run in a maintenance window.

Nothing else is configured, tuned or upgraded: no Java, no time service, no system settings, no TLS, no logins, no JMX changes. On Debian and Ubuntu, a few packages that apt needs to use the repository are installed if they are missing. The full list, file by file, is in [Existing Cassandra clusters](../../existing-clusters.md#what-changes-on-each-server).

> [!WARNING]
> Try the course on a test cluster first, if there is one. The last lesson restarts a running cluster. The playbooks can remove the connection again, in up to three runs that include another rolling restart: see [Undo it](load-the-java-agent/#undo-it). The agent's data and logs, and the helper packages for apt, stay: see [what stays](../../existing-clusters.md#removing-axonops).

## Lessons

Work through them in order. The lessons from the other course are shared: at their end, come back to this page.

| # | Lesson | Result |
|---|---|---|
| 1 | [First playbook](../01-first-playbook/) | Ansible installed and working |
| 2 | [Connect to a server](../02-connect-to-a-server/). Use one of the Cassandra servers | Ansible controls the server |
| 3 | [Install the collection](../03-install-the-collection/), up to "Use a role" | The collection is installed |
| 4 | [Store secrets](../07-store-secrets/) | An encrypted file in the project |
| 5 | [AxonOps server](../08-axonops-server/), on one new machine | The AxonOps dashboard |
| 6 | [Get to know the cluster](get-to-know-the-cluster/) | The settings for the agents, read from the running cluster |
| 7 | [Connect to the AxonOps server](connect-to-self-hosted/) | The agents installed, Cassandra not restarted |
| 8 | [Load the Java agent](load-the-java-agent/) | The cluster in the AxonOps dashboard |

Terms such as `--limit`, `nodetool` or drain are explained in [Terms used in the lessons](../README.md#terms-used-in-the-lessons).

## What is needed

- A control node, as in [what is needed](../README.md#what-is-needed), with internet access to download the collection, and Java for lesson 5. The servers listed there are for the new-cluster course.
- Collection 0.9.0 or later. The playbooks used here are not in earlier versions.
- One new machine for the AxonOps server: 4 CPUs, 8 GB RAM and 40 GB disk. Lesson 5 installs it. Do not use a Cassandra server for it.
- SSH access to every Cassandra server with a user that can use `sudo`, and Python 3 on every Cassandra server.
- Cassandra running on every server under systemd, and every node up and normal (`UN` in `nodetool status`).
- The network connections in [Firewall rules](#firewall-rules).
- A maintenance window for the restart in lesson 8. Its checklist is in [Before the restart](load-the-java-agent/#before-the-restart).

## Firewall rules

| From | To | Port | Purpose |
|---|---|---|---|
| Control node | Every Cassandra server and the AxonOps server | 22 | SSH, for Ansible |
| Every Cassandra server | `packages.axonops.com` | 443 | The agent packages |
| AxonOps server | The internet | 443 | The downloads in lesson 5 |
| Every Cassandra server | AxonOps server | 1888 | The agent connection |
| Trusted addresses only | AxonOps server | 3000 | The dashboard |

> [!WARNING]
> The dashboard of the server from lesson 5 has no login until it is connected to a directory, so anyone who can reach port 3000 sees the cluster's metrics. Allow only trusted addresses to reach it, and block port 8080 from other machines, as lesson 5 explains.

## For the change ticket

Teams that need approval for changes can use this list.

The privileged changes on the Cassandra servers:

1. A `sudo` rule, `/etc/sudoers.d/axonops`, that lets the `axonops` user start, stop, restart and check the status of the Cassandra service, and nothing else.
2. The `axonops` user joins the Cassandra group, so that `axon-agent` can read the Cassandra files.
3. The Cassandra user joins the `axonops` group, so that Cassandra can read the agent files.
4. A line in `cassandra-env.sh` that loads the AxonOps Java agent into Cassandra at its next start.

The files that change: the AxonOps package source (`/etc/apt/sources.list.d/packages_axonops_com_apt.list` and its key on Debian and Ubuntu, `/etc/yum.repos.d/axonops-yum-noarch.repo` on Rocky Linux), `/etc/axonops/axon-agent.yml`, `/etc/sudoers.d/axonops`, `/etc/passwd` and `/etc/group` for the user and the memberships, and `cassandra-env.sh`. The full list, with the packages: [What changes on each server](../../existing-clusters.md#what-changes-on-each-server).

The network: the [firewall rules](#firewall-rules) above. The AxonOps server is a new machine of its own.

The length of the restart window: for each node, the drain, then up to two waits of `cassandra_restart_timeout`, 600 seconds each by default. In the worst case that is the drain plus 20 minutes per node, one node after the other.
