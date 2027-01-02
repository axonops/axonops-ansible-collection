[Back to the course](../README.md) | Previous: [7. Store secrets](../07-store-secrets/) | Next: [9. Connect the agents](../09-connect-the-agents/)

> [!NOTE]
> On the course for an existing cluster, install the AxonOps server on a new machine, never on a Cassandra server, and go back to the [course page](../existing-cluster/self-hosted.md) at the end of this lesson. Add only the `axonops_server` group to the inventory, above the `cassandra` group from lesson 2. The three Cassandra servers in this lesson's [`inventory/hosts.yml`](inventory/hosts.yml) are examples for the new-cluster course: the real ones come in the next lesson of that course, Get to know the cluster. Port 1888 is used by the connect lesson of that course.

# 8. AxonOps server

Install AxonOps and its two databases on one new server, then open the dashboard.

## What this lesson covers

- A second group with its own settings
- The parts of a self-hosted AxonOps installation
- Tasks that run on the control node

## Before starting

One more new server is needed, larger than the others: 4 CPUs, 8 GB RAM and 40 GB disk. Connect to it by hand once, as in [lesson 2](../02-connect-to-a-server/).

Install Java on the **control node**. OpenSearch encrypts its connections with TLS certificates. The role creates them on the control node with a Java program, then copies them to the server:

```bash
sudo apt install -y openjdk-17-jre-headless
```

On Debian 13, which has no Java 17 package, try `default-jre-headless`. On macOS, run `brew install openjdk@17 gnu-tar` and follow the note that Homebrew prints about adding Java to the path. The tar program that comes with macOS cannot unpack the certificate tool.

Open these ports:

| From | To | Port | Purpose |
|---|---|---|---|
| Cassandra servers | AxonOps server | 1888 | Agents, used in lesson 9 |
| The computer with the web browser | AxonOps server | 3000 | Dashboard |

> [!WARNING]
> The dashboard on port 3000 has no login until it is connected to an LDAP directory, which needs a license key. The server's own interface on port 8080 has no login either. No role sets up a firewall, so allow only trusted addresses to reach port 3000 and block port 8080 from other machines.

## Files

| File | Purpose |
|---|---|
| [`inventory/hosts.yml`](inventory/hosts.yml) | Adds the `axonops_server` group |
| [`inventory/group_vars/axonops_server.yml`](inventory/group_vars/axonops_server.yml) | Settings for that group |
| [`playbooks/axonops-server.yml`](playbooks/axonops-server.yml) | Installs everything on the server |

## What gets installed

| Component | Role | Purpose |
|---|---|---|
| axon-server | `server` | Receives data from the agents |
| axon-dash | `dash` | The web dashboard |
| OpenSearch | `opensearch` | Stores logs, events and AxonOps configuration |
| Cassandra | `cassandra` | Stores metrics |

This Cassandra belongs to AxonOps. It is separate from the three-node cluster and holds none of its data. Both use the same role with different settings for each group.

In this course, "the AxonOps server" means the machine that runs all four. They share one machine to keep the course small. Production installations usually place the databases on their own servers: see [`examples/self-hosted-example`](../../../examples/self-hosted-example/).

## Add the group

In `inventory/hosts.yml`, add the new group above `cassandra`:

```yaml
    axonops_server:
      hosts:
        axonops-01:
          ansible_host: 192.0.2.10
          node_ip: 10.0.0.10
```

## Add the settings

Create [`inventory/group_vars/axonops_server.yml`](inventory/group_vars/axonops_server.yml) with the contents of the linked file. The settings worth understanding are:

| Variable | Meaning |
|---|---|
| `axon_server_org_name` | The organization name. Agents must use the same one. Lower case letters, digits and dashes. It must start with a letter and cannot end with a dash |
| `axon_server_license_key`, `opensearch_admin_password` | Read from the encrypted file of lesson 7 |
| `cassandra_listen_address`, `opensearch_network_host` | Set to the server itself, so neither database can be reached from the network |
| `axon_server_searchdb_tls_skip_verify` | Accepts the certificate that the role created. It is safe here because the connection never leaves the server |
| `axon_dash_listen_address` | `0.0.0.0` lets other computers open the dashboard |

## The playbook

Create `playbooks/axonops-server.yml`:

```yaml
---
- name: Install the AxonOps server
  hosts: axonops_server
  become: true
  roles:
    - role: axonops.axonops.chrony
    - role: axonops.axonops.java
    - role: axonops.axonops.cassandra
    - role: axonops.axonops.opensearch
    - role: axonops.axonops.server
    - role: axonops.axonops.dash
```

The order matters: the databases come before the server that uses them.

## Run it

```bash
ansible-playbook playbooks/axonops-server.yml
```

Expect this to take 15 minutes or more. It ends with `failed=0`.

> [!WARNING]
> Do not use `--diff` with this playbook. It can print the OpenSearch password and the license key on the screen.

## Check that it works

On the new server:

```bash
systemctl is-active cassandra opensearch axon-server axon-dash
```

Each line should say `active`. Then open `http://192.0.2.10:3000` in a browser, with the address that the browser can reach. The dashboard opens, and has no clusters to show yet.

## If something goes wrong

| Message or symptom | Cause |
|---|---|
| `sgtlstool.sh: line 11: java: command not found` | Java is missing on the control node. The failed task is marked `[axonops-01 -> localhost]`, which means that it ran on the control node |
| `Destination directory /usr/share/opensearch/config does not exist` | An earlier run stopped just after downloading OpenSearch. Run `sudo rm /tmp/opensearch-*.tar.gz` on the server and run the playbook again |
| The browser cannot connect | Port 3000 is blocked. On the server, `curl -I http://localhost:3000` shows whether the dashboard itself is running |
| A service is not `active` | Read its log on the server, for example `sudo journalctl -u axon-server` |

After fixing the cause, run the same playbook again. Finished steps are skipped.

## Next

[9. Connect the agents](../09-connect-the-agents/) sends data to the dashboard.

Further reading: [`server`](../../roles/server.md), [`dash`](../../roles/dash.md), [`opensearch`](../../roles/opensearch.md)
