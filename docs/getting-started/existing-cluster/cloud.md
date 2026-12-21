[Back to the courses](../README.md)

# Connect an existing Cassandra cluster to AxonOps Cloud

This course connects an Apache Cassandra® cluster that already runs, and holds data, to AxonOps Cloud. It installs the AxonOps agents and changes nothing else. With AxonOps Cloud there is no AxonOps server to install or look after.

The cluster can come from Apache packages, a tar file or another tool.

## What changes on each Cassandra server

Two agents connect a Cassandra server to AxonOps. `axon-agent` is a service that runs beside Cassandra and sends data to AxonOps. The Java agent is loaded by Cassandra itself and collects its metrics, so Cassandra must restart to load it.

1. The AxonOps package repository at `packages.axonops.com`, and the agent packages.
2. The `axonops` user, and the group memberships that let the two agents read each other's files.
3. The agent settings in `/etc/axonops`, the `axon-agent` service, which starts at once and at every boot, and a `sudo` rule that lets the `axonops` user start, stop, restart and check the status of the Cassandra service, and nothing else.
4. One line in `cassandra-env.sh` that loads the Java agent.
5. One restart of Cassandra, one node at a time, to load the Java agent. It is a separate step, run in a maintenance window.

Nothing else is configured, tuned or upgraded: no Java, no time service, no system settings, no TLS, no logins, no JMX changes. On Debian and Ubuntu, a few packages that apt needs to use the repository are installed if they are missing. The full list, file by file, is in [Existing Cassandra clusters](../../existing-clusters.md#what-changes-on-each-server).

> [!WARNING]
> Try the course on a test cluster first, if there is one. The last lesson restarts a running cluster. Every change can be undone, except that the agent's data and logs and the helper packages for apt stay: see [what stays](../../existing-clusters.md#removing-axonops).

## Lessons

Work through them in order. The lessons from the other course are shared: at their end, come back to this page.

| # | Lesson | Result |
|---|---|---|
| 1 | [First playbook](../01-first-playbook/) | Ansible installed and working |
| 2 | [Connect to a server](../02-connect-to-a-server/). Use one of the Cassandra servers | Ansible controls the server |
| 3 | [Install the collection](../03-install-the-collection/), up to "Use a role" | The collection is installed |
| 4 | [Store secrets](../07-store-secrets/) | An encrypted file in the project |
| 5 | [Get to know the cluster](get-to-know-the-cluster/) | The settings for the agents, read from the running cluster |
| 6 | [AxonOps Cloud account](cloud-account/) | The organization name and agent key in the encrypted file |
| 7 | [Connect to AxonOps Cloud](connect-to-cloud/) | The agents installed, Cassandra not restarted |
| 8 | [Load the Java agent](load-the-java-agent/) | The cluster in AxonOps Cloud |

## What is needed

- A control node, as in [what is needed](../README.md#what-is-needed), with internet access to download the collection. The servers listed there are for the new-cluster course: this course needs no new servers.
- Collection 0.9.0 or later. The playbooks used here are not in earlier versions.
- SSH access to every Cassandra server with a user that can use `sudo`, and Python 3 on every Cassandra server.
- Outgoing HTTPS from every Cassandra server to `packages.axonops.com`, for the agent packages.
- Cassandra running on every server under systemd, and every node up and normal (`UN` in `nodetool status`).
- An AxonOps Cloud account, with access to the console at <https://console.axonops.cloud>. To get one, see [axonops.com](https://axonops.com/).
- Outgoing HTTPS from every Cassandra server to `agents.axonops.cloud`. Lesson 6 explains how to check it.
- A maintenance window for the restart in lesson 8.
