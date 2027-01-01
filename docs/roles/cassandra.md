# Cassandra Role

## Overview

The `cassandra` role installs and configures Apache Cassandra on target nodes. It supports multiple Cassandra versions including 3.11, 4.x, and 5.x, with extensive configuration options for production deployments.

## Requirements

- Ansible 2.9 or higher
- Target system running a supported Linux distribution (RHEL, CentOS, Ubuntu, Debian)
- Sufficient system resources (memory, disk space) for Cassandra
- Java installed (use the `java` role or ensure Java is available)

## Important Note for Cassandra 5.0

Apache Cassandra 5.0 introduced significant configuration changes, particularly the shift from parameter names that include units to explicit unit declarations in values. For example:

```yaml
# Cassandra 4.1
dynamic_snitch_reset_interval_in_ms: 600000

# Cassandra 5.0
dynamic_snitch_reset_interval: 600000ms
```

Before running this playbook for Cassandra 5.0, review the variables in [roles/cassandra/defaults/main.yml](../../roles/cassandra/defaults/main.yml) and compare them against the appropriate template.

## Durations and sizes

Set durations and sizes either with a unit or as a plain number:

```yaml
cassandra_read_request_timeout: "5s"      # with a unit
cassandra_read_request_timeout: 5000      # plain number, in the unit below
cassandra_memtable_heap_space: "2GiB"
```

On 4.1 the role converts a value with a unit to the unit the template writes.
A plain number is taken to be in that unit already. 3.11 uses the same
conversion, except that stream throughput is in megabits per second:

| Kind of setting | Plain number means (4.1) | Examples |
| --- | --- | --- |
| Timeouts, validity and update intervals | milliseconds | `cassandra_read_request_timeout`, `cassandra_roles_validity`, `cassandra_commitlog_sync_period` |
| Counter cache save period | seconds | `cassandra_counter_cache_save_period` |
| Index summary resize interval | minutes | `cassandra_index_summary_resize_interval` |
| Small sizes and throttles | KiB | `cassandra_trickle_fsync_interval`, `cassandra_batch_size_warn_threshold` |
| Cache, memtable and commit log sizes | MiB | `cassandra_memtable_heap_space`, `cassandra_key_cache_size` |
| Throughput | MiB/s | `cassandra_compaction_throughput`, `cassandra_stream_throughput_outbound` |

Accepted units are `ms`, `s`, `m`, `h`, `d` for durations and `KiB`, `MiB`,
`GiB` (or `K`/`KB`, `M`/`MB`, `G`/`GB`) for sizes. Size units are
case-sensitive. On 4.1 an unknown unit, such as `500us` or `mib`, stops the
play with an error. Results are rounded down to a whole number: `1.5GiB` becomes `1536MiB`,
but `512KiB` written as MiB becomes `0`, which turns a cache off. The sign of a
negative number is dropped.

Leave `cassandra_counter_cache_size` empty (the default) to let Cassandra size
the counter cache. Earlier versions of the role wrote an invalid value here
instead; see the upgrade notes in the role README.

On 5.0 the values are written unchanged, so give each one a unit Cassandra
accepts.

## Cassandra 3.11 support

Cassandra 3.11.x is supported via the dedicated `templates/3.11.x/` set and the
`vars/cassandra-3.11.yml` variable file. The role uses the **legacy**
`cassandra.yaml` schema (`_in_ms`, `_in_mb`, `_in_kb` suffixed keys) and a
single `jvm.options` file (4.x/5.x split into `jvm-server.options` plus
client/version files). The 4.x/5.x-only keys (`auto_optimise_*`,
`commitlog_sync_group_window`, `repaired_data_tracking_*`,
`corrupted_tombstone_strategy`, `full_query_logging_options`,
`client_encryption_options.optional` is preserved but unused on 3.11) are
**not emitted** for 3.11.

Cassandra 3.11 requires Java 8. The `axonops.axonops.java` role detects
`cassandra_version.startswith('3.11')` and selects the Java 8 package
automatically. Set `java_use_zulu: true` on RHEL 10+ / Debian 13+ where the
base repositories no longer ship OpenJDK 8.

```yaml
cassandra_version: 3.11.17
cassandra_cluster_name: legacy-cluster
cassandra_dc: dc1
cassandra_rack: rack1
cassandra_max_heap_size: 4G
```

See [examples/cassandra-3.11.yml](../../examples/cassandra-3.11.yml) for a
complete playbook including AxonOps agent.

## Role Variables

### Basic Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_version` | `5.0.9` | Version of Cassandra to install |
| `cassandra_cluster_name` | `default` | Name of the Cassandra cluster |
| `cassandra_dc` | `default` | Datacenter name |
| `cassandra_rack` | `rack1` | Rack name |
| `cassandra_install_format` | `tar` | Installation format: `tar` or `pkg` |
| `cassandra_install_root` | `/opt` | Install root for the tar format |
| `cassandra_download_url` | `downloads.apache.org` URL for `cassandra_version` | Tarball URL (tar format) |
| `cassandra_archive_url` | `archive.apache.org` URL for `cassandra_version` | Fallback URL used when the primary download fails (any error) |
| `cassandra_checksum` | `""` | Tarball checksum in `algorithm:value` form (`sha512:...`). When empty, the SHA-512 is read from the `.sha512` file next to the tarball that is downloaded. Applies to both `cassandra_download_url` and `cassandra_archive_url`. Set it when your mirror has no `.sha512` files. A mismatch fails the role before anything is extracted |
| `cassandra_cqlsh_venv_enabled` | `true` | Install `cqlsh` into a Python venv and expose it through a wrapper |
| `cassandra_cqlsh_venv_path` | `/opt/cassandra-cqlsh-venv` | cqlsh venv location |
| `cassandra_cqlsh_wrapper_path` | `/usr/local/bin/cqlsh` | cqlsh wrapper script path |
| `cassandra_start_on_boot` | `false` | Enable Cassandra to start on boot |

### Memory Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_max_heap_size` | `1G` | Maximum heap size for JVM |

### Network Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_listen_address` | `{{ ansible_default_ipv4.address }}` | IP address Cassandra listens on |
| `cassandra_rpc_address` | `{{ ansible_default_ipv4.address }}` | RPC address for client connections |
| `cassandra_seeds` | `127.0.0.1` | Comma-separated list of seed nodes |
| `cassandra_storage_port` | `7000` | Port for inter-node communication |
| `cassandra_ssl_storage_port` | `7001` | SSL port for inter-node communication |
| `cassandra_native_transport_port` | `9042` | Port for CQL client connections |
| `cassandra_jmx_port` | `7199` | JMX port |

### Data Directory Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_data_directory` | `/var/lib/cassandra/data` | Data (SSTable) directory |
| `cassandra_data_directory_check` | `true` | Fail the play if `cassandra_data_directory` has no `system` keyspace but its parent does (unmigrated pre-0.6.0 layout) |
| `cassandra_commitlog_directory` | `/var/lib/cassandra/commitlog` | Commit log directory. The role creates it as `cassandra:cassandra` with mode `0750`, so that Cassandra does not create it with its own umask |
| `cassandra_saved_caches_directory` | `/var/lib/cassandra/saved_caches` | Saved caches directory |
| `cassandra_hints_directory` | `/var/lib/cassandra/hints` | Hints directory |
| `cassandra_log_dir` | `/var/log/cassandra` | Log directory |
| `cassandra_java_tmp_dir` | `/tmp` | JVM temp directory (`-Djava.io.tmpdir`, `-Dio.netty.native.workdir`, `TMPDIR`). When set to anything other than `/tmp`, the role creates it as `cassandra:cassandra` with mode `0750` |
| `cassandra_jna_tmp_dir` | `/tmp` | JNA temp directory (`-Djna.tmpdir`), where JNA unpacks its native library. When set to anything other than `/tmp`, the role creates it as `cassandra:cassandra` with mode `0750` |

Point both at a directory on an `exec`-capable filesystem when `/tmp` is
mounted `noexec` — Cassandra cannot unpack its native libraries otherwise.
The role never touches `/tmp` itself: leave either variable at its default and
no directory task runs for it.

The role creates the data, commit log, saved caches, hints, log and GC log folders as `cassandra:cassandra` with mode
`0750`, and sets that owner and mode at each run. When `cassandra_cdc_enabled` is true, it also creates
`cassandra_cdc_raw_directory` as `cassandra:cassandra` `0750`, but only when the folder does not exist. An existing
`cdc_raw` folder keeps its owner and mode, because a CDC consumer that runs as another user may need group write to
delete the files it has read.

> **Behaviour change:** `cassandra_java_tmp_dir` was previously created with
> mode `1777` (world-writable, sticky). It is now created with mode `0750`.
> Any process outside the `cassandra` user and group that writes to that
> directory loses access.

### Authentication and Authorization

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_authenticator` | `PasswordAuthenticator` | Authentication class |
| `cassandra_authorizer` | `CassandraAuthorizer` | Authorization class |
| `cassandra_role_manager` | `CassandraRoleManager` | Role manager class |

### Audit logging

Cassandra 4.1 and 5.0 can record logins, schema changes and permission changes. Audit logging is off by default. Set both
`cassandra_audit_logging_options.enabled` and `cassandra_audit_log_enabled` to `true`:

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_audit_log_enabled` | `false` | Adds the audit log file to `logback.xml` |
| `cassandra_audit_logging_options` | `enabled: false`, see `defaults/main.yml` | Written to `audit_logging_options` in `cassandra.yaml` when `enabled` is `true` |
| `cassandra_audit_log_max_file_size` | `50MB` | Size at which the file is rotated |
| `cassandra_audit_log_max_file_history` | `30` | Days to keep rotated files |
| `cassandra_audit_log_total_size` | `5GB` | Maximum size of all rotated files |

```yaml
cassandra_audit_log_enabled: true
cassandra_audit_logging_options:
  enabled: true
  logger:
    - class_name: FileAuditLogger
  included_categories: DDL,DCL,AUTH,ERROR
```

The events are in `{{ cassandra_log_dir }}/audit/audit.log`, by default `/var/log/cassandra/audit/audit.log`.
Without `cassandra_audit_log_enabled`, `FileAuditLogger` writes them to `system.log`. Setting
`cassandra_audit_logging_options` replaces all of its default values, so list every option that is needed. A change
restarts Cassandra.

### Performance Tuning

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_num_tokens` | `16` | Number of virtual nodes |
| `cassandra_concurrent_reads` | `32` | Concurrent read operations |
| `cassandra_concurrent_writes` | `32` | Concurrent write operations |
| `cassandra_concurrent_compactors` | `1` | Number of concurrent compactors |
| `cassandra_compaction_throughput` | `64MiB/s` | Compaction throughput limit |
| `cassandra_stream_throughput_outbound` | `24MiB/s` | Stream throughput limit |

### Operating System Tuning

Applied by the role on non-container hosts (`os-config.yml`). Container guests are
detected from `ansible_virtualization_type` / `ansible_virtualization_tech_guest` against
`cassandra_container_virt_types` and skipped — inside a container the kernel belongs to the
host, so `sysctl`, `swapoff` and THP writes would tune the host instead of the guest.

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_disable_swap` | `true` | Disable swap entirely: `swapoff -a` and comment out every swap entry in fstab so it is not re-enabled after reboot |
| `cassandra_swapoff_active` | `true` | Run `swapoff -a`. Set `false` to apply only the fstab rewrite |
| `cassandra_fstab_path` | `/etc/fstab` | fstab file rewritten when disabling swap (override only for testing) |
| `cassandra_disable_thp` | `true` | Disable Transparent Huge Pages via the `cassandra-disable-thp.service` systemd unit (writes `never` to both `transparent_hugepage/enabled` and `transparent_hugepage/defrag` at boot) |
| `cassandra_thp_service_manage` | `true` | Enable and start that unit (set `false` only when exercising the tasks without systemd, e.g. in molecule) |

Swap is disabled outright rather than tuned down with `vm.swappiness`. A swapped-out
Cassandra node stays in the ring while answering too slowly to be useful, which is worse
for the cluster than a node that is down. THP is likewise disabled entirely — the JVM
options deliberately do **not** set `-XX:+UseTransparentHugePages`.

The role also sets Cassandra's sysctl tunables in `/etc/sysctl.d/99-cassandra.conf`,
`/etc/security/limits.d/cassandra.conf`, and disables `irqbalance`.

Read-ahead is **not** configured by this role. If you tune it, note that
`blockdev --setra` takes 512-byte sectors, so an 8 KiB read-ahead is `16` sectors.

### jemalloc

Cassandra runs with jemalloc as its memory allocator when the library is
preloaded. By default the role installs jemalloc from the OS packages
(`cassandra_jemalloc_source: os`). As an option, `cassandra_jemalloc_source:
github` builds the pinned GitHub release (5.4.0) on the host into
`/opt/jemalloc/<version>`. The OS packages are behind (about 5.2.1 to 5.3.0),
and upstream publishes source tarballs only, so the GitHub option compiles it
on the node. It needs access to `github.com` (or a mirror) and to OS
repositories with the compiler packages. A prebuilt jemalloc package from the
AxonOps repository is planned (#294).

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `cassandra_jemalloc_enabled` | bool | `true` | Install jemalloc and point Cassandra at it. Set `false` to skip all jemalloc tasks |
| `cassandra_jemalloc_source` | string | `os` | `os` installs the OS package. `github` downloads the pinned release and builds it on the host. With `os` the role never downloads from GitHub and never installs the build packages |
| `cassandra_jemalloc_version` | string | `5.4.0` | jemalloc release to build. Must look like `5.4.0`, because it becomes part of the install path |
| `cassandra_jemalloc_checksum` | string | `sha256:200776fac271093e7c2f21edd6d62657ecd2be578d9328633f2a86bfa6ef4f1d` (the 5.4.0 tarball) | Checksum the download must match, as `sha256:<64 hex digits>` |
| `cassandra_jemalloc_url` | string | `https://github.com/jemalloc/jemalloc/releases/download/{{ cassandra_jemalloc_version }}/jemalloc-{{ cassandra_jemalloc_version }}.tar.bz2` | Where the tarball is downloaded from. Can be an internal mirror or a `file://` path on the node |
| `cassandra_jemalloc_build_dir` | string | `/usr/local/src` | Folder the build runs in. The role makes a temp folder under it and removes it afterwards. It must allow exec, which `/tmp` often does not on hardened hosts. A missing folder is created as root with mode 0755; an existing one is used as it is |
| `cassandra_libjemalloc_path` | string | not set | Library written to `CASSANDRA_LIBJEMALLOC` in `cassandra-env.sh`. The role sets it. A value set in the inventory wins, and then nothing is downloaded or built |

**The OS package (default).** The role installs `libjemalloc2` on Debian and
Ubuntu, or `epel-release` (not on Amazon Linux) and `jemalloc` on the RedHat
family. Before it installs anything, it reads `CASSANDRA_LIBJEMALLOC` from the
`cassandra-env.sh` that Cassandra uses now. That file is in
`cassandra_conf_dir` when it is set. Otherwise it is in
`{{ cassandra_install_root }}/cassandra/conf/` for a tar install, and in
`/etc/cassandra/` (Debian and Ubuntu) or `/etc/cassandra/conf/` (RedHat
family) for a package install. A trailing `# comment` on the line is ignored.
When that path is an existing library outside `/opt/jemalloc`, the role keeps
that exact path. Otherwise it finds the library under `/usr/lib` or
`/usr/lib64`.

**Back from `github` to `os`.** A host built with `cassandra_jemalloc_source:
github` whose inventory no longer sets it goes back to the default, `os`, on
the next run. The role prints a warning, writes the OS library to
`cassandra-env.sh` and restarts Cassandra. Keep `cassandra_jemalloc_source:
github` in the inventory to stay on the GitHub build.

**How the GitHub build works.** It runs only with
`cassandra_jemalloc_source: github`. When
`/opt/jemalloc/<version>/lib/libjemalloc.so.2` exists, the role skips the
build: no download and no package changes. In check mode it also skips the
build and says so. Otherwise it:

1. Downloads the tarball into a temp folder under
   `cassandra_jemalloc_build_dir` and checks `cassandra_jemalloc_checksum`. A
   failed download or a wrong checksum stops the play with a message naming
   `cassandra_jemalloc_version`, `cassandra_jemalloc_checksum` and
   `cassandra_jemalloc_url`.
2. Installs the build packages: `gcc`, `make`, `bzip2` and `libc6-dev` on
   Debian and Ubuntu; `gcc`, `make`, `bzip2` and `tar` on the RedHat family.
   It writes the names of the packages this added to
   `/opt/jemalloc/.build-packages` (root, 0600).
3. Runs `./configure --prefix=/opt/jemalloc/<version>`, `make` and
   `make install` with umask 022 into a staging folder, then renames the
   result into `/opt/jemalloc/<version>`. A half-written library never sits at
   the final path. The role checks that nothing in it is world-writable.
4. Removes the temp and staging folders.
5. Removes the packages that step 2 added, and only those, and then
   `/opt/jemalloc/.build-packages`. A package that was installed before stays.
   Installing the compiler can upgrade a library it depends on (for example
   glibc to match glibc-devel, or libc6 to match libc6-dev); that upgrade is
   not undone.

If a run stops between steps 2 and 5, the packages stay installed and the
record stays behind. The next run does not remove them, because packages
installed since then may depend on them (`build-essential`, for example). It
prints a warning that lists them and says they were left installed, then
deletes the record. A record that is not a root-owned 0600 file holding a JSON
list of package names is deleted with a warning, and no package is removed.

On Debian and Ubuntu a compiler can still be on the host after the role
finishes. The cqlsh virtual environment (`cassandra_cqlsh_venv_enabled`, on
by default) installs `python3-pip`, and apt also installs its recommended
`build-essential`, which brings `gcc` and `make`. That is separate from the
jemalloc build, which removes only what it added itself.

The files under `/opt/jemalloc` are owned by root and none is world-writable.
The GitHub build does not install EPEL, `libjemalloc2` or `jemalloc`, and
does not remove them if they are there. The role installs jemalloc on the
Debian and RedHat OS families; on others it stops with a message, unless
`cassandra_libjemalloc_path` is set.

**Change the version.** With `cassandra_jemalloc_source: github`, set
`cassandra_jemalloc_version` and the matching `cassandra_jemalloc_checksum`
together. The role builds the new version and moves Cassandra to it, which
restarts it. The checksum is listed with the
tarball on the [jemalloc releases page](https://github.com/jemalloc/jemalloc/releases).
Older releases show no digest there; for those, download the tarball and run
`sha256sum` on it. The role asserts the format of both before it downloads
anything.

```yaml
cassandra_jemalloc_version: "5.3.1"
cassandra_jemalloc_checksum: "sha256:3826bc80232f22ed5c4662f3034f799ca316e819103bdc7bb99018a421706f92"
```

**Mirror or offline use.** Copy `jemalloc-<version>.tar.bz2` to an internal
web server, or to the node, and point `cassandra_jemalloc_url` at it. The
build packages must still come from an OS repository mirror. Without a
compiler on the mirror, keep the default, `cassandra_jemalloc_source: os`.

```yaml
cassandra_jemalloc_url: "https://mirror.example.com/jemalloc/jemalloc-{{ cassandra_jemalloc_version }}.tar.bz2"
# or a file already on the node
cassandra_jemalloc_url: "file:///srv/bundle/jemalloc-{{ cassandra_jemalloc_version }}.tar.bz2"
```

**How Cassandra loads it.** The role writes
`CASSANDRA_LIBJEMALLOC="<path>"` to `cassandra-env.sh`. `bin/cassandra`
sources that file, then sets `LD_PRELOAD` to the path and passes
`-Dcassandra.libjemalloc=<path>` to the JVM. To check a running node:

```bash
grep jemalloc /proc/$(pgrep -f CassandraDaemon)/maps
```

**Restarts.** A change of the library path (a new version, or a switch
between `os` and `github` in either direction) changes `cassandra-env.sh`,
which notifies the `Restart Cassandra` handler. On a running cluster, run such a change with
`serial: 1`.

**Older builds.** The role never removes an earlier
`/opt/jemalloc/<version>` folder, because a running Cassandra may still have
it loaded. Remove one by hand once no Cassandra process maps it:

```bash
grep -l /opt/jemalloc/5.3.1/ /proc/[0-9]*/maps 2>/dev/null   # no output: not in use
rm -rf /opt/jemalloc/5.3.1
```

### JVM

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_jvm_disable_base64_intrinsics` | `true` | Add `-XX:-UseBASE64Intrinsics` to the JVM options (CVE-2026-114938 mitigation). Applies to 4.1.x and 5.0.x when running Java 11 or later; not applied on 3.11.x or Java 8. Set to `false` to opt out |

### Garbage Collector

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_jvm_use_shenandoah` | `false` | Use Shenandoah instead of G1. Shenandoah runs with its default `adaptive` heuristic; the role never sets the `compact` heuristic or a fixed young generation size (`-Xmn`) |

### CQL Behavior

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_use_statements_enabled` | `true` | Allow CQL `USE <keyspace>` statements (Cassandra's default; set `false` to require fully-qualified `keyspace.table` names) |

### SSL/TLS Configuration

The task that copies `cassandra_ssl_files` and the task that renders `cassandra.yaml` set `diff: false`, because these files hold private keys and keystore passwords. A play run with `--diff` (or `--check --diff`) shows no diff for them. The tasks still report `changed` when the content changes, but print no content. The other configuration files, such as `cassandra-env.sh` and `jvm-server.options`, still show their diffs.

#### JKS (default)

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_ssl_internode_encryption` | `none` | Internode encryption: `none`, `all`, `dc`, or `rack` |
| `cassandra_ssl_client_encryption_enabled` | `false` | Enable client-to-node encryption |
| `cassandra_ssl_internode_keystore_file` | `conf/.keystore` | Keystore file path |
| `cassandra_ssl_internode_keystore_pass` | `cassandra` | Keystore password. Read by the role to write the password file or render the inline value. Alias `cassandra_ssl_keystore_pass` is also accepted. Any characters. The role quotes the value. |
| `cassandra_ssl_truststore_file` | `conf/.truststore` | Truststore file path |
| `cassandra_ssl_truststore_pass` | `cassandra` | Truststore password. Any characters. The role quotes the value. |
| `cassandra_ssl_client_keystore_pass` | `cassandra` | Client keystore password. Any characters. The role quotes the value. |
| `cassandra_ssl_client_truststore_pass` | not set | Client truststore password, written on 5.0 when `cassandra_ssl_client_truststore_file` is set. When it is not set, the role writes `cassandra`. Any characters. The role quotes the value. |

The role writes these passwords as quoted strings. Quotes or escapes added to the value become part of the password. Quote values that YAML reads as a number or boolean, such as `012345` or `yes`, so they reach the role as written.

##### Password files (not supported on Cassandra 4.1 / 5.0)

The `keystore_password_file` / `truststore_password_file` keys were added in Apache Cassandra 6.0 and do not exist in 4.1.x or 5.0.x, the only versions this role supports. Emitting them makes `cassandra.yaml` invalid and Cassandra refuses to start.

`cassandra_use_password_files` therefore defaults to `false`. If you set it to `true`, the role prints a warning and forces it back to `false`, so passwords are always written inline as `keystore_password` / `truststore_password`. Keep the keystore passwords in Ansible Vault.

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_use_password_files` | `false` | Reserved for Cassandra 6.0+. Forced to `false` on supported versions |
| `cassandra_ssl_keystore_password_file` | `{{ cassandra_conf_dir }}/server_keystore_passwordfile.txt` | Server keystore password file path (unused while the feature is off) |
| `cassandra_ssl_truststore_password_file` | `{{ cassandra_conf_dir }}/server_truststore_passwordfile.txt` | Server truststore password file path |
| `cassandra_ssl_client_keystore_password_file` | `{{ cassandra_conf_dir }}/client_keystore_passwordfile.txt` | Client keystore password file path |
| `cassandra_ssl_client_truststore_password_file` | `{{ cassandra_conf_dir }}/client_truststore_passwordfile.txt` | Client truststore password file path |

#### PEM-based TLS (Cassandra 4.1+)

Cassandra 4.1 introduced `PEMBasedSslContextFactory`, which accepts PEM-encoded certificates and keys directly — no Java keystore required. The role supports two modes:

- **Inline mode**: PEM content is passed as variable values (stored in Ansible Vault). The role renders a `parameters:` block in `cassandra.yaml`.
- **File mode**: Leave `pem_private_key` empty and point the existing `keystore_file` / `truststore_file` variables at PEM files on the target node. No `parameters:` block is rendered. The `cassandra` user must be able to read the files.

| File mode variable | Content |
|---|---|
| `cassandra_ssl_internode_keystore_file` | Key and certificates between nodes |
| `cassandra_ssl_truststore_file` | Trusted certificates between nodes |
| `cassandra_ssl_client_keystore_file` | Key and certificates for client connections |
| `cassandra_ssl_client_truststore_file` | Trusted client certificates, needed only with `cassandra_ssl_client_require_client_auth: true` |

`cassandra_ssl_files` can copy these files from the control node into `cassandra_ssl_path`. The folder and the files belong to `cassandra:cassandra`, with no access for the group (`0700` and `0600`), so only the `cassandra` user and `root` can read the keys. The AxonOps agent is in the `cassandra` group and does not need them. To let members of the group read them, for example for `cqlai` or a `cqlshrc` that points at these files, set `cassandra_ssl_path_mode: "0750"` and `cassandra_ssl_files_mode: "0640"`, the modes that older versions of the role used. A play run with `--diff` does not show the content of these files.

Cassandra also reads the files when TLS is off: if the key file exists, it accepts both encrypted and unencrypted connections.

Each block, between nodes and for clients, uses one mode for both the key and the trusted certificates. When TLS is on for a block, or its key file is set, the role stops if:

- there is no inline key and the keystore path is still the default
- an inline certificate is set without an inline key
- there are no trusted certificates for the chosen mode. For clients this applies only with `cassandra_ssl_client_require_client_auth: true`

**Key format requirement.** Cassandra's `PEMBasedSslContextFactory` requires **PKCS#8** private keys (`-----BEGIN PRIVATE KEY-----`). PKCS#1 keys (`-----BEGIN RSA PRIVATE KEY-----`) cause a `GeneralSecurityException: Invalid certificate format` at startup. Convert with:

```bash
openssl pkcs8 -topk8 -nocrypt -in server.key -out server-pkcs8.key
```

**Encrypted keys.** Set `cassandra_ssl_internode_pem_private_key_password` or `cassandra_ssl_client_pem_private_key_password` only when the key is encrypted. Cassandra treats every key with a password as encrypted. Keys that OpenSSL encrypts with its default settings stopped Cassandra 5.0.9 on Java 17 with `PBES2 SecretKeyFactory not available`. This older format works:

```bash
openssl pkcs8 -topk8 -v1 PBE-SHA1-3DES -in server.key -out server-encrypted.key
```

The format is weak by current standards, and the password is in `cassandra.yaml` on the same host. An unencrypted key with strict file permissions gives nearly the same protection and is simpler.

**`private_key` concatenation.** The `private_key` parameter must contain the private key **and** the certificate chain concatenated in a single value. Cassandra calls both `extractPrivateKey()` and `extractCertificates()` on the same field.

```bash
# Generate a PKCS#8 key and self-signed certificate
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out node.key
openssl req -new -x509 -key node.key -out node.crt -days 365 -subj "/CN=$(hostname -f)"

# Concatenate into a single value for private_key
cat node.key node.crt > node-combined.pem
```

Store the resulting PEM content in Ansible Vault.

**Internode (server_encryption_options) PEM variables:**

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_ssl_internode_ssl_context_factory` | `""` | Set to `pem` to enable `PEMBasedSslContextFactory` for internode TLS |
| `cassandra_ssl_internode_pem_private_key` | `""` | Inline PEM: private key + certificate chain concatenated. Leave empty for file mode |
| `cassandra_ssl_internode_pem_private_key_password` | `""` | Password for an encrypted private key. Leave empty for unencrypted keys. Any characters: the role quotes the value. Quote it in the inventory too, so YAML keeps it as a string |
| `cassandra_ssl_internode_pem_trusted_certificates` | `""` | Inline PEM: CA certificate(s) used as the trust store |
| `cassandra_ssl_internode_pem_outbound_private_key` | `""` | Optional separate identity for outbound internode connections (mTLS) |
| `cassandra_ssl_internode_pem_outbound_private_key_password` | `""` | Password for the outbound private key. Any characters: the role quotes the value. Quote it in the inventory too, so YAML keeps it as a string |
| `cassandra_ssl_internode_pem_outbound_trusted_certificates` | `""` | CA certificate(s) for validating outbound connections |

**Client (client_encryption_options) PEM variables:**

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_ssl_client_ssl_context_factory` | `""` | Set to `pem` to enable `PEMBasedSslContextFactory` for client TLS |
| `cassandra_ssl_client_pem_private_key` | `""` | Inline PEM: private key + certificate chain concatenated. Leave empty for file mode |
| `cassandra_ssl_client_pem_private_key_password` | `""` | Password for an encrypted private key. Any characters: the role quotes the value. Quote it in the inventory too, so YAML keeps it as a string |
| `cassandra_ssl_client_pem_trusted_certificates` | `""` | Inline PEM: CA certificate(s) used as the trust store |

#### Protocol, cipher suites and client certificates

The settings between nodes and for clients are separate. The last column shows the versions that use each variable.

| Variable | Default | Description | Versions |
|----------|---------|-------------|----------|
| `cassandra_ssl_internode_protocol` | `TLS` | TLS protocol between nodes. On 5.0, `TLSv1.3` allows only TLS 1.3. On 3.11, do not rely on it to turn off TLS 1.2 | 3.11, 5.0 |
| `cassandra_ssl_client_encryption_protocol` | `TLS` | TLS protocol for clients | all |
| `cassandra_cipher_suites_server_encryption` | not set | List of cipher suites between nodes | 5.0 |
| `cassandra_cipher_suites_client_encryption` | not set | List of cipher suites for clients | 4.1, 5.0 |
| `cassandra_ssl_internode_require_client_auth` | not set | Nodes must show a valid certificate when they connect to each other. If it is not set, 5.0 uses the value of `cassandra_ssl_client_require_client_auth`, and 3.11 uses `false` | 3.11, 5.0 |
| `cassandra_ssl_client_require_client_auth` | `false` | Clients must show a valid certificate. On 4.1 this also applies between nodes | all |
| `cassandra_ssl_internode_store_type` | not set | Type of the keystore and truststore between nodes: `JKS` or `PKCS12` | 5.0 |
| `cassandra_ssl_client_store_type` | `JKS` | Type of the keystore and truststore for clients: `JKS` or `PKCS12` | 5.0 |
| `cassandra_ssl_files` | not set | Files on the control node that the role copies to `cassandra_ssl_path` (`/opt/ssl`) when TLS is on between nodes or for clients | all |
| `cassandra_ssl_path_mode` | `0700` | Mode of `cassandra_ssl_path`. Older versions of the role used `0750` | all |
| `cassandra_ssl_files_mode` | `0600` | Mode of the files copied from `cassandra_ssl_files`. Older versions of the role used `0640` | all |

On 3.11 the role uses its own fixed list of cipher suites and ignores both cipher suite variables when they are set in an inventory or playbook.

See [TLS 1.3 only](#cassandra-50-with-tls-13-only) for an example.

## Latest version check

Before the install, the role compares `cassandra_version` with the newest Apache Cassandra release of the same `major.minor` line. The data is the public release list of the Apache projects, `releases.json`. The check prints hints and never stops the install, unless `apache_version_check_fail_on_outdated` is `true`. The `version_check` role runs it, and the same check runs in the `kafka` role.

| Variable | Type | Default | Purpose |
|----------|------|---------|---------|
| `apache_version_check_enabled` | bool | `true` | `false` makes no request and shows no hints |
| `apache_version_check_url` | str | `https://projects.apache.org/json/foundation/releases.json` | The release list, or a mirror that serves the same JSON object: a full copy, or one trimmed to the `cassandra` and `kafka` keys |
| `apache_version_check_host` | str | `localhost` | The host the request runs from. It needs Python (3.6 or later on a managed host) and access to the URL |
| `apache_version_check_fail_on_outdated` | bool | `false` | `true` fails on a pin behind the latest release of its line, before any download or package change |

Set these in inventory or play variables. They are separate from the `axonops_version_check_*` variables of the AxonOps check, so each check can be switched off or pointed at a mirror on its own.

### Same-line rule

Apache keeps several release lines current at the same time. A version is compared with the newest release of its own line, the first two numbers: `4.1.10` is compared with the newest `4.1` release, `4.1.12`. Each part is compared as a number, so `4.1.12` is newer than `4.1.9`. Only the leading `x.y.z` counts, so a package revision such as `-1` is ignored.

- A pin behind the newest release of its line prints:

  ```text
  WARNING: Apache Cassandra 4.1.10 is pinned (cassandra_version), but the latest 4.1 release is 4.1.12.
  ```

- When a higher line exists, the role prints the highest one. This is information only and never fails:

  ```text
  INFO: A newer Apache Cassandra release line exists: 5.0 (latest 5.0.9).
  ```

- A pin equal to or newer than the newest release of its line gives no warning.
- A version whose line is not in the release list, or that has no leading `x.y.z`, gives no hint.
- Only names of the form `Cassandra-x.y.z` count. Pre-releases (`alpha`, `beta`, `rc`) never count, nor do other artefacts such as drivers. The release dates are not used.

### Failing on an outdated pin

With `apache_version_check_fail_on_outdated: true`, the warning becomes a failure, before any download, extraction or package change:

```text
WARNING: Apache Cassandra 4.1.10 is pinned (cassandra_version), but the latest 4.1 release is 4.1.12. Set apache_version_check_fail_on_outdated: false to allow it.
```

It never fails when the release list could not be read, or for a newer line alone.

### The request

- A bare `GET` to `apache_version_check_url`, with the same request rules as the AxonOps check: no query string, body, cookies or `Authorization` header, a generic User-Agent, TLS certificates validated and the proxy environment variables honoured. Nothing about the hosts, the cluster or the organisation is sent. No other Apache site is contacted for the check.
- At most 5 seconds in total and at most 10 MB of the answer.
- Only `https://` and `http://` URLs are used, and redirects are not followed. A URL with a user name or password is refused, with no request, and messages and results show `the configured URL` in place of it. The same applies to any other URL the check refuses. Plain `http` has no integrity protection, so prefer `https` for a mirror too.
- The check host must be `localhost` or a host in the inventory. Any other name gives the reason `apache_version_check_host <name> is not in the inventory`, with no request.
- At most one request per run for each URL and check host, also with `serial`. One request covers both Cassandra and Kafka. With `strategy: free` the other hosts wait up to 7 seconds for the host that fetches.
- A timeout, a connection or TLS error, a status other than 200, or an answer that is not a JSON object prints this once, and the play goes on without hints:

  ```text
  Could not check the latest Apache releases at <url>: <reason>. No Apache version hints are shown.
  ```

`apache_version_check_enabled: false` makes no request and prints nothing. The check is tagged `version_check`, so `--skip-tags version_check` skips it for one run.

### Results

The role sets two facts on each host:

- `apache_latest_releases`: `checked`, `reason`, `url`, `releases`, the newest release of each line per project, and `elapsed`, the seconds the request took (`0` when no request ran).
- `apache_version_check_results`, keyed by component. `installed` is the version on the host before the install, or empty:

  ```yaml
  apache_version_check_results:
    cassandra:
      component: cassandra
      installed: ""
      pinned: "4.1.10"
      line: "4.1"
      latest_in_line: "4.1.12"
      upgrade_available: true
      newer_line: "5.0"
      newer_line_latest: "5.0.9"
  ```

`ansible-playbook -i inventory axonops.axonops.check_apache_versions` reports the installed versions and changes nothing. See [version_check](version_check.md#apache-cassandra-and-kafka).

### Things to know

- The installed version comes from the `cassandra` package when it is installed, otherwise from the target of the `<cassandra_install_root>/cassandra` symlink. After a move from `tar` to `pkg`, a host can have both, and the package wins. Older `apache-cassandra-<version>` folders that an upgrade leaves behind are never read.
- The role accepts versions starting with `3.11`, `4.1` or `5.`. A pin on a line with no release yet, such as `5.1.0`, gives no hint until Apache publishes a release of that line.

## Dependencies

- Java (JDK 11 for Cassandra 4.x, JDK 17 for Cassandra 5.x)

## Example Playbooks

### Basic Single Node Installation

```yaml
- name: Install Cassandra 5.0
  hosts: cassandra
  become: true
  vars:
    cassandra_version: 5.0.9
    cassandra_cluster_name: test-cluster
    cassandra_dc: DC1

  roles:
    - role: axonops.axonops.java
      vars:
        java_pkg: java-17-openjdk-headless

    - role: axonops.axonops.cassandra
```

### Multi-Node Cluster

```yaml
- name: Deploy Cassandra Cluster
  hosts: cassandra
  become: true
  vars:
    cassandra_version: 4.1.3
    cassandra_cluster_name: production
    cassandra_dc: DC1
    cassandra_rack: rack1
    cassandra_seeds: "{{ groups['cassandra'] | map('extract', hostvars, ['ansible_default_ipv4', 'address']) | list | join(',') }}"
    cassandra_listen_address: "{{ ansible_default_ipv4.address }}"
    cassandra_rpc_address: "{{ ansible_default_ipv4.address }}"
    cassandra_max_heap_size: 8G

  roles:
    - role: axonops.axonops.java
      vars:
        java_pkg: java-11-openjdk-headless

    - role: axonops.axonops.cassandra
```

### Cassandra with SSL/TLS

```yaml
- name: Deploy Cassandra with SSL
  hosts: cassandra
  become: true
  vars:
    cassandra_cluster_name: secure-cluster
    cassandra_dc: DC1
    cassandra_ssl_internode_encryption: all
    cassandra_ssl_client_encryption_enabled: true
    cassandra_ssl_internode_keystore_file: /etc/cassandra/conf/.keystore
    cassandra_ssl_internode_keystore_pass: "{{ vault_keystore_password }}"
    cassandra_ssl_truststore_file: /etc/cassandra/conf/.truststore
    cassandra_ssl_truststore_pass: "{{ vault_truststore_password }}"

  roles:
    - role: axonops.axonops.cassandra
```

### Cassandra with PEM-based TLS — inline mode (Cassandra 4.1+)

```yaml
- name: Deploy Cassandra with PEM-based TLS (inline)
  hosts: cassandra
  become: true
  vars:
    cassandra_version: "4.1.7"
    cassandra_ssl_internode_encryption: all
    cassandra_ssl_internode_ssl_context_factory: pem
    # private_key must contain the private key AND certificate chain concatenated.
    # Generate with:
    #   openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out node.key
    #   openssl req -new -x509 -key node.key -out node.crt -days 365 -subj "/CN={{ inventory_hostname }}"
    #   cat node.key node.crt > node-combined.pem
    # Store in Ansible Vault.
    cassandra_ssl_internode_pem_private_key: "{{ vault_cassandra_internode_pem_key }}"
    cassandra_ssl_internode_pem_trusted_certificates: "{{ vault_cassandra_internode_pem_ca }}"
    cassandra_ssl_client_encryption_enabled: true
    cassandra_ssl_client_ssl_context_factory: pem
    cassandra_ssl_client_pem_private_key: "{{ vault_cassandra_client_pem_key }}"
    cassandra_ssl_client_pem_trusted_certificates: "{{ vault_cassandra_client_pem_ca }}"

  roles:
    - role: axonops.axonops.java
      vars:
        java_pkg: java-11-openjdk-headless

    - role: axonops.axonops.cassandra
```

### Cassandra with PEM-based TLS — file mode (Cassandra 4.1+)

```yaml
- name: Deploy Cassandra with PEM-based TLS (file paths)
  hosts: cassandra
  become: true
  vars:
    cassandra_version: "4.1.7"
    cassandra_ssl_internode_encryption: all
    cassandra_ssl_internode_ssl_context_factory: pem
    # In file mode, leave pem_private_key empty and point keystore/truststore at PEM files.
    # The keystore PEM file must contain the private key + certificate chain concatenated.
    cassandra_ssl_internode_keystore_file: /etc/cassandra/tls/node-combined.pem
    cassandra_ssl_truststore_file: /etc/cassandra/tls/ca.pem
    cassandra_ssl_client_encryption_enabled: true
    cassandra_ssl_client_ssl_context_factory: pem
    cassandra_ssl_client_keystore_file: /etc/cassandra/tls/node-combined.pem
    cassandra_ssl_client_truststore_file: /etc/cassandra/tls/ca.pem

  roles:
    - role: axonops.axonops.java
      vars:
        java_pkg: java-11-openjdk-headless

    - role: axonops.axonops.cassandra
```

### Cassandra 5.0 with TLS 1.3 only

Every node, client and tool must support TLS 1.3. The example uses PKCS12 files with the key and certificate of each node. The same protocol and cipher settings work with PEM.

```yaml
- name: Deploy Cassandra 5.0 with TLS 1.3 only
  hosts: cassandra
  become: true
  vars:
    cassandra_version: 5.0.9
    cassandra_cluster_name: secure-cluster
    cassandra_dc: DC1
    cassandra_seeds: 10.0.1.10,10.0.1.11

    # One keystore for each node, and one truststore with the CA. Both are in the
    # directory files next to the playbook.
    cassandra_ssl_files:
      - "{{ inventory_hostname }}.p12"
      - truststore.p12

    # Between nodes
    cassandra_ssl_internode_encryption: all
    cassandra_ssl_internode_protocol: TLSv1.3
    cassandra_cipher_suites_server_encryption: [TLS_AES_256_GCM_SHA384]
    cassandra_ssl_internode_require_client_auth: true
    cassandra_require_endpoint_verification: true
    cassandra_ssl_internode_store_type: PKCS12
    cassandra_ssl_internode_keystore_file: "/opt/ssl/{{ inventory_hostname }}.p12"
    cassandra_ssl_keystore_pass: "{{ vault_keystore_password }}"
    cassandra_ssl_truststore_file: /opt/ssl/truststore.p12
    cassandra_ssl_truststore_pass: "{{ vault_truststore_password }}"

    # For clients
    cassandra_ssl_client_encryption_enabled: true
    cassandra_ssl_client_encryption_optional: false
    cassandra_ssl_client_encryption_protocol: TLSv1.3
    cassandra_cipher_suites_client_encryption: [TLS_AES_256_GCM_SHA384]
    cassandra_ssl_client_store_type: PKCS12
    cassandra_ssl_client_keystore_file: "/opt/ssl/{{ inventory_hostname }}.p12"
    cassandra_ssl_client_keystore_pass: "{{ vault_keystore_password }}"

    # Optional: allow only the secp384r1 key exchange. With Java 11, use
    # cassandra_jvm11_server_settings.
    cassandra_jvm17_server_settings:
      - -Djdk.tls.namedGroups=secp384r1
  roles:
    - role: axonops.axonops.java
    - role: axonops.axonops.cassandra
```

Node certificates need the IP address or name of the node as a subject alternative name, and both the server and the client extended key usage, because each node also connects to the others.

Create the truststore with `keytool`. Java finds no certificates in a PKCS12 truststore that was made with `openssl pkcs12 -export -nokeys`.

```bash
keytool -importcert -noprompt -alias ca -file ca.crt -keystore truststore.p12 -storetype PKCS12
```

Check the result from another host. The first command connects and the second is refused:

```bash
openssl s_client -connect <node>:9042 -tls1_3 -CAfile ca.crt </dev/null
openssl s_client -connect <node>:9042 -tls1_2 -CAfile ca.crt </dev/null
```

### Production Configuration Example

```yaml
- name: Deploy Production Cassandra Cluster
  hosts: cassandra
  become: true
  vars:
    # Cluster Configuration
    cassandra_version: 5.0.9
    cassandra_cluster_name: production
    cassandra_dc: DC1
    cassandra_rack: "{{ ansible_hostname | regex_replace('^.*rack([0-9]+).*$', 'rack\\1') }}"

    # Network
    cassandra_seeds: "192.168.1.10,192.168.1.11,192.168.1.12"
    cassandra_listen_address: "{{ ansible_default_ipv4.address }}"
    cassandra_rpc_address: "{{ ansible_default_ipv4.address }}"

    # Memory
    cassandra_max_heap_size: 16G

    # Performance
    cassandra_concurrent_reads: 64
    cassandra_concurrent_writes: 64
    cassandra_concurrent_compactors: 4
    cassandra_compaction_throughput: 128MiB/s

    # Data Directories
    cassandra_data_directory: /data/cassandra
    cassandra_commitlog_directory: /commitlog/cassandra

    # Authentication
    cassandra_authenticator: PasswordAuthenticator
    cassandra_authorizer: CassandraAuthorizer

    # Backup
    cassandra_incremental_backups: true
    cassandra_auto_snapshot: true

  roles:
    - role: axonops.axonops.java
      vars:
        java_pkg: java-17-openjdk-headless

    - role: axonops.axonops.cassandra
```

### Cassandra 4.1 Example

```yaml
- name: Deploy Cassandra 4.1
  hosts: cassandra
  become: true
  vars:
    cassandra_version: 4.1.3
    cassandra_cluster_name: cassandra-4
    cassandra_dc: DC1
    cassandra_seeds: "{{ groups['cassandra'][0] }}"

  roles:
    - role: axonops.axonops.java
      vars:
        java_pkg: java-11-openjdk-headless

    - role: axonops.axonops.cassandra
```

## Advanced Configuration

### Transparent Data Encryption

```yaml
cassandra_transparent_data_encryption_options:
  enabled: true
  chunk_length_kb: 64
  cipher: "AES/CBC/PKCS5Padding"
  key_alias: "cassandra:1"
  key_provider:
    - class_name: "org.apache.cassandra.security.JKSKeyProvider"
      parameters:
        - keystore: "/etc/cassandra/conf/.keystore"
          keystore_password: "{{ vault_keystore_password }}"
          store_type: "JCEKS"
          key_password: "{{ vault_key_password }}"
```

### JMX Authentication

JMX listens only on localhost by default and needs no password, so every local user can run `nodetool`. To require a
password on 3.11, 4.1 and 5.0, set `cassandra_jmx_password`:

```yaml
cassandra_jmx_password: "{{ vault_jmx_password }}"
```

| Variable | Default | Description |
|----------|---------|-------------|
| `cassandra_jmx_password` | - | JMX password. Turns on JMX authentication |
| `cassandra_jmx_user` | `cassandra` | JMX user |
| `cassandra_jmx_password_file` | `jmxremote.password` in the Cassandra `conf` directory | File that holds the user and password |
| `cassandra_jmx_password_file_mode` | `0640` | Mode of the password file. `0600` keeps the password from the `cassandra` group |
| `cassandra_jmx_access_file` | - | File that limits what each user can do. On 4.1 and 5.0, used only together with `cassandra_jmx_access` |
| `cassandra_jmx_access` | - | Content of the access file. If not set on 3.11, the file must already exist |

Turning on JMX authentication restarts Cassandra. After that, `nodetool` and every other tool that connects to JMX need
the user and password:

```bash
nodetool -u cassandra -pwf /opt/cassandra/conf/jmxremote.password status
```

With the default mode `0640`, `root`, the `cassandra` user and every member of the `cassandra` group can read the
password file. The AxonOps agent is a member of that group. Set `cassandra_jmx_password_file_mode: "0600"` so that only
`root` and `cassandra` can read it. The alias that `cassandra_bash_profile` writes then works only for them. The
[nodetool role](nodetool.md) gives other people and the agent nodetool through `sudo`, without the password.

Keep `cassandra_jmx_password` in Ansible Vault. The role does not show the password in `--diff` or verbose output.

To limit what a user can do, set both access variables:

```yaml
cassandra_jmx_access_file: "/opt/cassandra/conf/jmxremote.access"
cassandra_jmx_access: |
  cassandra readwrite
```

### File ownership

| What | Owner and group | Mode |
|---|---|---|
| Program files of a tar install | `root:root` (`cassandra_binary_owner`, `cassandra_binary_group`) | as in the tar file |
| Config files the role writes (`cassandra.yaml`, `cassandra-env.sh`, `cassandra-rackdc.properties`, `logback.xml`, the `jvm*.options` files) | `root:cassandra` | `0640` |
| JMX password file and access file | `cassandra:cassandra` | `cassandra_jmx_password_file_mode` (`0640`) for the password file, `0640` for the access file |
| SSL folder and the files copied from `cassandra_ssl_files` | `cassandra:cassandra` | `cassandra_ssl_path_mode` (`0700`), `cassandra_ssl_files_mode` (`0600`) |
| Data, commit log, hints, saved caches, logs | `cassandra:cassandra` | `0750` |

Cassandra only reads its config, and other users run the Cassandra tools that load it, so `root` owns it. A run over
an install from an older version of the role changes the owner without a restart. See
[Cassandra file ownership](cassandra-file-ownership.md) for the reasons, the attack paths and the common errors.

## Tags

- `cassandra`: OS tuning tasks (sysctl, swap, THP)
- `performance`: OS tuning only (sysctl, swap, THP)
- `sysctl`: sysctl settings only
- `swap`: Disable swap only
- `thp`: Disable Transparent Huge Pages only
- `jemalloc`: jemalloc install only (source check, GitHub build or OS package)

Validation, install and data-directory guard tasks are tagged `always` and run even when you select a tag.

The latest version check is tagged `version_check`. `--skip-tags version_check` skips it.

## Notes

- **Heap Size**: Adjust `cassandra_max_heap_size` based on your available memory. A common guideline is 8-14GB for production systems
- **Seeds**: List 2-3 nodes per datacenter as seeds. More seeds are not necessarily better
- **Data Directories**: For production, use separate disks for data and commit logs
- **Start on Boot**: It's recommended to leave `cassandra_start_on_boot` as `false` to prevent automatic startup during maintenance
- **Version Compatibility**: Ensure template compatibility when upgrading between major versions

## License

See the main collection LICENSE file.

## Author

AxonOps Limited
