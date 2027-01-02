[Back to the courses](../README.md)

# A new Cassandra cluster with a self-hosted AxonOps server

This course builds a new three-node Apache Cassandra® 5.0 cluster with Ansible, secured as in the course for [AxonOps Cloud](cloud.md), and monitors it with an AxonOps server of its own. The AxonOps server is reached over HTTPS only, the agents connect to it over TLS, and every login goes through a directory.

AxonOps Cloud is the recommended choice, because there is no AxonOps server to install or look after. This course is for teams that must keep AxonOps on their own machines.

Already running Cassandra? See [Choose a course](../README.md#choose-a-course).

> [!NOTE]
> The course is not complete. Most of the self-hosted lessons are marked "Not written yet" in the table below. The lessons that exist have not been run from start to end as one course. Output marked as an example was not produced by a run of this course.

## What the course builds

1. Everything that lessons 1 to 11 of the [AxonOps Cloud course](cloud.md) build: a time service, three Cassandra 5.0 nodes, a private CA, TLS 1.3 between the nodes and for clients, database logins and a JMX password.
2. The AxonOps license, or a decision to go without one.
3. An AxonOps server on a machine of its own: OpenSearch, axon-server and the dashboard, behind nginx with HTTPS.
4. Logins through the company's LDAP or Active Directory, or through single sign-on with SAML. For teams with no directory, an OpenLDAP server from this collection.
5. A check of the AxonOps server. The dashboard is opened to the network only after it passes.
6. The AxonOps agents, connected to the AxonOps server over TLS.
7. Renewed certificates, a database user for an application, and a fourth node.

> [!WARNING]
> Use new servers for this course. Its playbooks install and restart software, and lesson 9 turns on TLS on a running node. They must not be run against servers that hold real data.

## Lessons

Work through them in order. Lessons shared with the other courses keep their own numbers in their titles. At the end of a shared lesson, come back to this page, unless the lesson names the next one.

| # | Lesson | Result |
|---|---|---|
| 1 to 11 | Lessons 1 to 11 of the [AxonOps Cloud course](cloud.md#lessons) | Three Cassandra nodes with TLS, logins and a JMX password |
| 12 | [AxonOps license](axonops-license/) | The organization name and the license key in the encrypted file |
| 13 | AxonOps server with HTTPS | Not written yet |
| 14 | Connect a directory or single sign-on | Not written yet |
| 15 | An OpenLDAP directory, for teams without one | Not written yet |
| 16 | Check the AxonOps server | Not written yet |
| 17 | Connect the agents | Not written yet |
| 18 | Alerts and checks with an API token | Not written yet |
| 19 | Rotate certificates | Not written yet |
| 20 | [Add an application](add-an-application/) | The files and a database user for an application. Not adapted for this course yet |
| 21 | [Add a node](add-a-node/) | A fourth node, with no change on the other three. Not adapted for this course yet: the lesson connects the node to AxonOps Cloud |
| 22 | Look after the AxonOps server | Not written yet |

Terms such as `--limit`, `nodetool` or `UN` are explained in [Terms used in the lessons](../README.md#terms-used-in-the-lessons).

## What is needed

- Everything in [What is needed](cloud.md#what-is-needed) for the AxonOps Cloud course, except the AxonOps Cloud account.
- One more new server for AxonOps, from lesson 13: 4 CPUs, 8 GB RAM and 40 GB disk. Do not use a Cassandra server for it.
- An AxonOps license key, or the decision to go without one. Lesson 12 explains both.
- The network connections in [Firewall rules](#firewall-rules).

## Firewall rules

The lessons from 13 on are not written yet, so this table can still change.

| From | To | Port | Purpose |
|---|---|---|---|
| Control node | Every server | TCP 22 | SSH, for Ansible |
| Every server | The time servers | UDP 123 | Time synchronization |
| Every Cassandra server | The other Cassandra servers | TCP 7000 | Traffic between the nodes, from lesson 9 |
| The Cassandra servers and the applications | Every Cassandra server | TCP 9042 | Client connections |
| Every Cassandra server | `packages.axonops.com` | TCP 443 | The agent packages, from lesson 17 |
| Every Cassandra server | AxonOps server | TCP 1888 | The agent connection, from lesson 17 |
| AxonOps server | The internet | TCP 443 | The downloads in lesson 13 |
| Trusted addresses only, after lesson 16 | AxonOps server | TCP 443 | The dashboard over HTTPS |

The servers also download packages from the internet, for example Cassandra from `downloads.apache.org` and `archive.apache.org`.

Until lesson 16 has passed, the dashboard is reached only through an SSH tunnel from the control node. Lesson 12 explains why, and lesson 13 how.
