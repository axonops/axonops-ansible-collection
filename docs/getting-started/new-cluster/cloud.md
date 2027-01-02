[Back to the courses](../README.md)

# A new Cassandra cluster on AxonOps Cloud

This course builds a new three-node Apache Cassandra® 5.0 cluster with Ansible, connects it to AxonOps Cloud, and then adds a fourth node. With AxonOps Cloud there is no AxonOps server to install or look after.

Besides Cassandra, the course sets up synchronized clocks, TLS between the nodes and for clients, database logins and a JMX password, each in a lesson of its own.

Already running Cassandra? See [Choose a course](../README.md#choose-a-course).

> [!NOTE]
> The course is not complete. The lessons marked "Not written yet" in the table below do not exist yet. The lessons that exist have not been run from start to end as one course. Output marked as an example was not produced by a run of this course.

## What the course builds

1. Ansible on the control node, and a project folder that holds the inventory, the settings and a few short playbooks.
2. A time service, `chrony`, on every Cassandra server.
3. Cassandra 5.0 on three servers, added one at a time.
4. A private certificate authority (CA) on the control node, and a certificate for each node.
5. TLS 1.3 between the nodes and on the client port. The client port refuses connections without TLS.
6. Database logins: a new superuser, logins for an example application, and the default `cassandra` login turned off.
7. A JMX password, and a `nodetool` command that uses it without the password being typed.
8. The AxonOps agents, connected to AxonOps Cloud.
9. The trust files and a database user for an application.
10. A fourth node, added without a change on the other three.

> [!WARNING]
> Use new servers for this course. Its playbooks install and restart software, and lesson 9 turns on TLS on a running node. They must not be run against servers that hold real data.

Turning on TLS or database logins on a cluster that is in use needs a conversation with AxonOps support first.

## Lessons

Work through them in order. Lessons shared with the other courses keep their own numbers in their titles. At the end of a shared lesson, come back to this page, unless the lesson names the next one.

| # | Lesson | Result |
|---|---|---|
| 1 | [First playbook](../01-first-playbook/) | Ansible installed and working |
| 2 | [Connect to a server](../02-connect-to-a-server/) | Ansible controls a new server |
| 3 | [Install the collection](../03-install-the-collection/), with the version from [What is needed](#what-is-needed) | The server is checked and ready |
| 4 | [Time synchronization](time/) | The clock of the server follows a set of time servers |
| 5 | [Single-node Cassandra](../04-single-node-cassandra/) | A running Cassandra node |
| 6 | [Change settings](../05-change-settings/) | A setting changed safely |
| 7 | [Store secrets](../07-store-secrets/) | An encrypted file in the project |
| 8 | [Certificates](certificates/) | A private CA on the control node and certificates on the node |
| 9 | [Three-node cluster with TLS](cluster-with-tls/) | Three nodes that use TLS 1.3 only |
| 10 | [Database logins](database-logins/) | A new superuser, example roles and users |
| 11 | [JMX and nodetool](jmx-and-nodetool/) | `nodetool` with a JMX password |
| 12 | [AxonOps Cloud account](../existing-cluster/cloud-account/) | The organization name and agent key in the encrypted file |
| 13 | [Connect to AxonOps Cloud](connect-to-cloud/) | The agents installed, and the cluster in AxonOps Cloud |
| 14 | Rotate certificates | Not written yet |
| 15 | [Add an application](add-an-application/) | The files and a database user for an application |
| 16 | [Add a node](add-a-node/) | A fourth node, with no change on the other three |

Terms such as `--limit`, `nodetool` or `UN` are explained in [Terms used in the lessons](../README.md#terms-used-in-the-lessons).

## What is needed

- A control node, as in [what is needed](../README.md#what-is-needed), with internet access to download the collection.
- Four new servers, of the size given there: one from lesson 2, two more from lesson 9, and one more from lesson 16. Each needs SSH access, a user with `sudo` rights, Python 3 and internet access.
- For lesson 15, a host that stands for an application, with Python 3. It must reach port 9042 of the Cassandra servers. The control node can serve, when the firewall allows it.
- The first release of the collection that contains the `pki`, `nodetool` and `cassandra_access` roles. Version 0.9.0, which lesson 3 names, does not contain them.
  <!-- TODO(owner): name the first release that contains the pki, nodetool and cassandra_access roles, here and in the NOTE of lesson 3. -->
- An AxonOps Cloud account, from lesson 12 on, with access to the console at <https://console.axonops.cloud>. To get one, see [axonops.com](https://axonops.com/).
  <!-- TODO(owner): add the exact sign-up link for AxonOps Cloud; it could not be checked in this repo. -->
- The network connections in [Firewall rules](#firewall-rules).

The course installs Cassandra 5.0. The TLS settings of lesson 9 are for new Cassandra 5.0 clusters only.

## Firewall rules

| From | To | Port | Purpose |
|---|---|---|---|
| Control node | Every Cassandra server | TCP 22 | SSH, for Ansible |
| Every Cassandra server | The time servers | UDP 123 | Time synchronization, from lesson 4 |
| Every Cassandra server | The other Cassandra servers | TCP 7000 | Traffic between the nodes, from lesson 9 |
| The Cassandra servers and the applications | Every Cassandra server | TCP 9042 | Client connections |
| Every Cassandra server | `packages.axonops.com` | TCP 443 | The agent packages, from lesson 13 |
| Every Cassandra server | `agents.axonops.cloud` | TCP 443 | The agent connection to AxonOps Cloud, from lesson 13 |

The servers also download packages from the internet, for example Cassandra from `downloads.apache.org` and `archive.apache.org`.

TLS encrypts ports 7000 and 9042 from lesson 9 on, but it does not limit who can connect. Keep the rules for these two ports as narrow as the table shows. Lesson 9 explains why.
