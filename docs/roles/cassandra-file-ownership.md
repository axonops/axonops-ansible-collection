# Who owns the files of Cassandra, and why

The [cassandra role](cassandra.md) gives the files that Cassandra only reads to `root`. Cassandra keeps write access
only to what it writes while it runs. This page explains the reason, the ways an attacker could use a file that the
`cassandra` user can change, and what the role sets.

## Owner, group and mode in short

Every file on Linux has an owner (a user), a group and a mode. The mode, for example `0640`, gives rights to three
kinds of user:

| Digit | Who | `6` | `4` | `0` |
|---|---|---|---|---|
| 2nd | the owner | read and write | read | nothing |
| 3rd | members of the group | read and write | read | nothing |
| 4th | everyone else | read and write | read | nothing |

So `root:cassandra 0640` means: `root` reads and writes, members of the `cassandra` group read, others get nothing.
The owner of a file can always change its mode, so the owner can always change the file. For a folder, write
access means the right to add, delete and rename the files in it, whoever owns those files.

A service runs as a user. Cassandra runs as `cassandra`. The rule this collection follows:

- A service owns only what it writes while it runs. For Cassandra that is the data, the commit log, the hints, the
  saved caches, `cdc_raw`, the logs and its temp folders.
- Everything a service only reads belongs to `root`. The service reads it through its group.
- Write access for the service needs a stated reason.

## Why it matters: the attack paths

Assume someone has become the `cassandra` user. Possible ways:

- a bug in Cassandra or in a library it loads;
- a trigger or a user defined function, when the cluster has them turned on;
- a shell, a `sudo` rule or a service account that gives someone the `cassandra` user.

With files that `cassandra` can change, that person can do more than read the data. Other users run the scripts and
tools of Cassandra, and those read files from the configuration folder. The table shows what each file can do. The
line numbers are from the scripts of Apache Cassandra 3.11.19, 4.1.10 and 5.0.9.

| File | Versions | What reads it | What a change can do |
|---|---|---|---|
| `jvm-clients.options`, `jvm11-clients.options`, `jvm17-clients.options` | 4.1, 5.0 | `bin/cassandra.in.sh` (4.1 lines 154 to 165, 5.0 lines 152 to 163) adds every line that starts with `-` to the Java options of `nodetool` and the sstable tools in `bin`. On 5.0, `tools/bin/cassandra.in.sh` does the same for the tools in `tools/bin` | A `-javaagent:` line runs any Java code in the tool, as the user who runs the tool |
| `cassandra-env.sh` | 3.11, 4.1 | `bin/nodetool` runs it as a shell script (`. "$CASSANDRA_CONF/cassandra-env.sh"`, 3.11 lines 58 to 65, 4.1 lines 46 to 52) | Any shell command runs as the user who runs `nodetool` |
| `cassandra-env.sh` | 5.0 | `bin/nodetool` only reads `JMX_PORT` from it with `grep` (lines 48 to 54) | A wrong port. `bin/cassandra` still runs the file as a script when Cassandra starts |
| Any file in the configuration folder | 3.11, 4.1, 5.0 | `cassandra.in.sh` puts the folder first on the class path (`CLASSPATH="$CASSANDRA_CONF"`, 4.1 and 5.0 line 27, 3.11 line 41) | Java looks there first for resources such as `logback-tools.xml`, which the tools load as their log setup |
| `cassandra.yaml` | 3.11, 4.1, 5.0 | The sstable tools, for example `bin/sstablescrub`, load the settings and the classes it names, such as the partitioner | Another class name, or a different setting for every tool that reads the file |
| `jvm-server.options`, `jvm.options`, `logback.xml`, `cassandra-rackdc.properties` | 3.11, 4.1, 5.0 | Cassandra itself, at the next start | Code or settings that survive a restart |
| The `triggers` folder in the configuration folder | 3.11, 4.1, 5.0 | Cassandra loads trigger classes from it, unless `cassandra.triggers_dir` names another folder | Code that runs inside Cassandra on writes |
| A folder of the install, such as `conf` or `bin` | all | | Whoever can write the folder can replace a file in it, even a file that belongs to `root` |

Who runs these tools:

- `root`, by hand, or through a playbook that uses `become`.
- Operators and administrators who run `nodetool` or the sstable tools under their own user.
- The nodetool front door of the [nodetool role](nodetool.md). Its gatekeepers run `nodetool` as `cassandra`, and
  for `root` the direct tier first changes to `cassandra`. So the front door itself does not give the `cassandra`
  user a way to `root`.

So a file of the install that `cassandra` can change is a path from the `cassandra` user to `root` and to every
person who runs a Cassandra tool. Even without that path, a change to a file that Cassandra reads at start keeps the
attacker in place after a restart.

```mermaid
flowchart LR
  A[Attacker becomes the cassandra user] --> B[Adds a -javaagent line to jvm-clients.options]
  B --> C[root runs nodetool]
  C --> D[The agent code runs as root]
```

With `root` as the owner, the same attacker can read the files, but not change them:

```mermaid
flowchart LR
  A[Attacker becomes the cassandra user] -. no write access .-> B[jvm-clients.options, root:cassandra 0640]
  C[root runs nodetool] --> B
  D[Cassandra reads its config through the cassandra group] --> B
```

## What the role sets

| What | Owner and group | Mode | Variable | Why |
|---|---|---|---|---|
| Program files of a tar install: the install folder, `bin`, `lib`, `tools`, `conf` and the files the role does not write | `root:root` | as in the tar file | `cassandra_binary_owner`, `cassandra_binary_group` (default `root`) | Cassandra and its tools run them. #340 plans to deprecate the variables, so that the owner is always `root` |
| Config files the role writes: `cassandra.yaml`, `cassandra-env.sh`, `cassandra-rackdc.properties`, `logback.xml`, and `jvm.options` (3.11), or `jvm-server.options`, `jvm11-server.options`, `jvm-clients.options`, `jvm11-clients.options` (4.1, 5.0), and also `jvm17-server.options`, `jvm17-clients.options` (5.0) | `root:cassandra` | `0640` | none | Cassandra only reads them. The tools of other users load them |
| JMX password file (`cassandra_jmx_password_file`) | `cassandra:cassandra` | `0640` | `cassandra_jmx_password_file_mode` (`0640` or `0600`) | It stays with `cassandra`. With `root` as owner, mode `0600` would lock Cassandra out. With `0640`, members of the `cassandra` group can read it, which the alias of `cassandra_bash_profile` needs |
| JMX access file (`cassandra_jmx_access_file`) | `cassandra:cassandra` | `0640` | none | As for the password file |
| SSL folder (`cassandra_ssl_path`, default `/opt/ssl`) | `cassandra:cassandra` | `0700` | `cassandra_ssl_path_mode` (`0700` or `0750`) | Only Cassandra needs the keys |
| Files copied from `cassandra_ssl_files` | `cassandra:cassandra` | `0600` | `cassandra_ssl_files_mode` (`0600` or `0640`) | The private key of the node. The AxonOps agent is in the `cassandra` group and does not need it |
| Data, commit log, hints, saved caches, logs, GC logs, and `cdc_raw` when CDC is on | `cassandra:cassandra` | `0750` | the `*_directory` and `*_dir` variables | Cassandra writes them. The role makes the commit log and `cdc_raw` folders too, so that Cassandra does not make them with its own umask, which can let other users read them. It sets `cdc_raw` only when it creates it: an existing `cdc_raw` keeps its owner and mode, for a CDC consumer that needs group write |

The modes must be quoted strings, such as `"0600"`. The role refuses other values.

When the AxonOps agent is installed, the cassandra role adds the `axonops` user to the `cassandra` group
(`roles/cassandra/tasks/axonops_user.yml`). Every file that the `cassandra` group can read is then readable by the
agent too. This is why the keys in the SSL folder get no group access by default.

### Package installs

The Apache Cassandra packages install their configuration as `root:root 0644` and their program files as
`root:root`. The data and log folders belong to `cassandra`. The role then writes its config files as
`root:cassandra 0640`, as for a tar install. The files the role does not write keep the owner and mode of the package.

## Upgrade from an older version of the role

Older versions wrote the config files as `cassandra:cassandra 0640`. On the first run of this version:

1. The role reads the config files that exist and changes only their owner to `root`, with group `cassandra` and mode
   `0640`. This task has no handler, so it does not restart Cassandra.
2. The template tasks then find the files with the right owner and the same content, and report no change.
3. The commit log folder gets mode `0750` if Cassandra made it with another mode.
4. The SSL folder and the copied keystores get modes `0700` and `0600`. These tasks do not restart Cassandra either.

The run shows these tasks as `changed`. Cassandra keeps running: changing the owner or mode of a file does not
affect a running JVM, and Cassandra can still read every file.

To keep the old modes for the SSL files, set:

```yaml
cassandra_ssl_path_mode: "0750"
cassandra_ssl_files_mode: "0640"
```

## What this does not cover

- `cassandra.yaml` holds the keystore and truststore passwords inline on Cassandra 4.1 and 5.0. The
  `keystore_password_file` and `truststore_password_file` settings only exist from Cassandra 6.0, so the role cannot
  move the passwords to a separate file. `cassandra.yaml` is readable by the `cassandra` group, and so by the agent
  when it is installed. #339 asks whether the agent needs to read `cassandra.yaml`.
- The JMX password file stays readable by the `cassandra` group with the default mode `0640`. Set
  `cassandra_jmx_password_file_mode: "0600"` to stop that.
- Cassandra always runs as `cassandra`. #340 plans to add `cassandra_user` and `cassandra_group`.
- A package install does not lock the Cassandra version. #341 covers this.
- Files that the role does not write, for example files added by hand to the configuration folder, keep their owner.
  The [nodetool role](nodetool.md) refuses to install its front door when a file the tools run or load does not
  belong to `root`.

## Common errors

**The nodetool role refuses the install.**

```text
The nodetool wrapper would run files that anyone other than root can change.
These files of Cassandra do not belong to root: /opt/apache-cassandra-5.0.9/bin/nodetool (cassandra).
With a tar install, the cassandra role gives the program files to cassandra_binary_owner, which must stay root.
```

The install was made with `cassandra_binary_owner` set to another user, or a file was changed by hand. Remove the
setting, then give the files back to `root`, for example `chown -R root:root /opt/apache-cassandra-5.0.9/bin
/opt/apache-cassandra-5.0.9/lib`, and run the cassandra role again for the config files.

**The cassandra role stops at "Check the modes of the JMX password file and the TLS files".**

```text
cassandra_jmx_password_file_mode must be "0600" or "0640" (now 416), ...
```

A mode was written without quotes, so YAML read it as a number, or the value is not allowed. Write it as a quoted
string, for example `cassandra_jmx_password_file_mode: "0600"`.

**cqlai or cqlsh can no longer read a certificate or key in `/opt/ssl`.**

The SSL folder and its files are now readable only by `cassandra` and `root`. Run the tool as one of them, or set
`cassandra_ssl_path_mode: "0750"` and `cassandra_ssl_files_mode: "0640"` and add the user of the tool to the
`cassandra` group. The agent can then read the keys too.
