Course: [new cluster on AxonOps Cloud](../cloud.md)

# Time synchronization

Choose the time servers for the Cassandra servers, apply them with the `chrony` role, and check that the clock follows them.

## What this lesson covers

- Why Cassandra and TLS certificates both depend on correct clocks
- Settings for every server in `group_vars/all`
- Checking a time service with `chronyc`

## Before starting

The project from [Install the collection](../../03-install-the-collection/). Its `playbooks/prepare.yml` already runs the `chrony` role, which lesson 3 added to fix a failed check. That run used the defaults of the role. This lesson explains why the clock matters and chooses the time servers.

## Files

| File | Purpose |
|---|---|
| [`inventory/group_vars/all/time.yml`](inventory/group_vars/all/time.yml) | The time servers of every server |

## Why the clocks matter

Two parts of this course read the clock.

**Cassandra.** Every write carries a timestamp. Cassandra takes it from the client when the client sends one, and from the node that receives the write otherwise. When two writes change the same value, Cassandra keeps the one with the later timestamp. A clock that runs ahead gives writes timestamps that are too late, so they win over writes that were made after them. Writes stamped by a clock that runs behind can be lost in the same way. Cassandra reports no error in either case.

**Certificates.** From lesson 8 on, the nodes use TLS certificates. Each certificate holds the time from which it is valid and the time at which it expires. A program that checks a certificate compares these times with its own clock. With a clock that is too far behind, a new certificate is not valid yet. With a clock that is too far ahead, a certificate expires early. The control node signs the certificates, so its own clock counts too.

Neither problem gives a warning in advance. A time service on every server keeps each clock close to the real time, and so close to the others.

## Choose the time servers

The `chrony` role writes the configuration of `chronyd`, the time service. By default it names a single server, `pool.ntp.org`. With one source, `chrony` cannot tell when that source is wrong. With several, it can compare them and leave out one that disagrees with the others.

Create `inventory/group_vars/all/time.yml`:

```yaml
---
# The time servers of every server in the project. The chrony role reads these.
# The role default is one server, pool.ntp.org. An empty value removes it.
ntp_prefered_server: ""
# A pool gives chrony several servers to compare.
ntp_pool_hosts:
  - pool.ntp.org
```

- The file is in `group_vars/all`, so the settings apply to every server in the inventory, also the servers that later lessons add.
- `ntp_prefered_server` is spelled this way in the role. An empty value leaves the line out of the configuration.
- `ntp_pool_hosts` lists pools. A pool is a name that stands for many time servers, and `chrony` takes several of them.

Public pools are one way to do it. Many companies and cloud platforms run time servers of their own, and a company network may allow no other. To use them instead, list them in `ntp_servers`, for example `ntp_servers: [ntp1.example.com, ntp2.example.com]`, and leave `ntp_pool_hosts` empty. All the variables are in the [`chrony` role documentation](../../../roles/chrony.md#role-variables).

The servers must reach the time servers on UDP port 123.

## Run it

```bash
ansible-playbook playbooks/prepare.yml --diff
```

`--diff` shows the change to the configuration file of `chrony`, `/etc/chrony/chrony.conf` on Ubuntu and Debian. It includes these two lines:

```diff
-server pool.ntp.org prefer iburst
+pool pool.ntp.org iburst
```

The changed file starts the handler `Restart chrony`. The recap shows `failed=0`.

## Check that it works

`chrony` needs a minute or two after the restart to pick its sources. Log in to the server and ask for its state:

```bash
ssh ubuntu@192.0.2.21
chronyc tracking
```

An example of the output:

```text
Reference ID    : C0000201 (192.0.2.1)
Stratum         : 3
Ref time (UTC)  : Fri Dec 25 07:41:02 2026
System time     : 0.000021534 seconds fast of NTP time
Last offset     : +0.000004112 seconds
RMS offset      : 0.000107822 seconds
...
Leap status     : Normal
```

- `System time` is the difference between the clock of the server and the time servers. It should be a few milliseconds or less.
- `Leap status : Normal` means that `chrony` is synchronized. `Not synchronised` means that it has no usable source yet.

Then list the sources:

```bash
chronyc sources
```

An example of the output:

```text
MS Name/IP address         Stratum Poll Reach LastRx Last sample
===============================================================================
^* 192.0.2.1                     2   6   377    35   +112us[ +140us] +/-   12ms
^+ 192.0.2.2                     2   6   377    34   -310us[ -282us] +/-   18ms
^+ 192.0.2.3                     2   6   377    35   +502us[ +530us] +/-   25ms
^- 192.0.2.4                     3   6   377    33  -1021us[-1021us] +/-   41ms
```

The pool gives several sources. The second character of each line is their state:

| Mark | Meaning |
|---|---|
| `*` | The source that `chrony` follows now. One line must have it |
| `+` | A good source that `chrony` combines with the selected one |
| `-` | A source that `chrony` leaves out of the combination |
| `?` | A source that cannot be reached, or not yet checked |
| `x` | A source that disagrees with the others |

If every line shows `?` after a few minutes, the server cannot reach the time servers. Check the firewall for UDP port 123.

With the default `chrony_makestep` setting, `chrony` moves a clock that is more than one second off in one step, but only during its first three updates. After that it changes the clock slowly. A clock that is still far off later needs a restart of the service: `sudo systemctl restart chrony` on Ubuntu and Debian, `sudo systemctl restart chronyd` on Rocky Linux.

## Run it again

Back on the control node:

```bash
ansible-playbook playbooks/prepare.yml
```

The recap shows `changed=0`.

## If something goes wrong

| Symptom | Cause |
|---|---|
| No `*` in `chronyc sources`, every line shows `?` | UDP port 123 is blocked, or the names of the time servers cannot be resolved |
| `506 Cannot talk to daemon` from `chronyc` | `chronyd` is not running. Run `sudo journalctl -u chrony`, or `-u chronyd` on Rocky Linux |

## Next

Lesson 5 of this course is [Single-node Cassandra](../../04-single-node-cassandra/). The [course page](../cloud.md) lists all lessons.

Further reading: [`chrony` role](../../../roles/chrony.md), [chrony documentation](https://chrony-project.org/documentation.html)
