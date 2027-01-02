# AxonOps Cassandra Ansible Role

Installs and configures Apache Cassandra from the Apache tar distribution.

## Supported versions

| Cassandra | Java | `cassandra.yaml` schema | JVM options file(s) |
|-----------|------|--------------------------|---------------------|
| 3.11.x    | 8    | Legacy (`*_in_ms`, `*_in_mb`) | `jvm.options` |
| 4.1.x     | 11   | Modern (duration/size strings) | `jvm-server.options`, `jvm11-server.options`, `jvm-clients.options`, `jvm11-clients.options` |
| 5.0.x     | 17   | Modern (duration/size strings) | `jvm-server.options`, `jvm11-server.options`, `jvm-clients.options`, `jvm11-clients.options`, `jvm17-server.options`, `jvm17-clients.options` |

Set `cassandra_version` to a value starting with `3.11`, `4.1`, or `5.` — anything
else makes the role fail fast at the version assertion.

With `cassandra_install_format: pkg` on RedHat-family hosts, 3.11.x is installed
from Apache's jFrog-hosted RPM mirror (`https://apache.jfrog.io/artifactory/cassandra-rpm/311x/`,
since `redhat.cassandra.apache.org` no longer serves 3.11 — 3.11 is EOL upstream).
Override the URL with `cassandra_redhat_repository_url_311x` if needed. On
Debian-family hosts, 3.11 is only available via `cassandra_install_format: tar`
— Apache never published a 3.11 apt repo and the jFrog mirror is RPM-only.

The jFrog mirror only indexes the **latest** 3.11.x point release (currently
`3.11.19`) — older point releases (e.g. `3.11.17`) still exist as files but are
not present in the repo's package metadata, so pinning one will fail with
`No package cassandra-3.11.17-1 available.`. Pin an exact older 3.11 point
release only via `cassandra_install_format: tar`.

The `axonops.axonops.java` role auto-selects the Java major version from
`cassandra_version` (Java 8 for 3.11, Java 11 for 4.1, Java 17 for 5.x); use
`java_use_zulu: true` on RHEL 10+ / Debian 13+ where the base repos no longer
ship the relevant OpenJDK package.

## Requirements

- Java must be installed before running this role (use `axonops.axonops.java`).
- The role includes `axonops.axonops.version_check` for the latest version check, so install the collection (`ansible-galaxy collection install axonops.axonops`), not only the role folder.

## Configuration

Key variables (see `defaults/main.yml` for the full list):

```yaml
cassandra_cluster_name: default
cassandra_dc: default
cassandra_rack: rack1
cassandra_max_heap_size: 1G
```

### Service control

| Variable | Default | Effect |
|----------|---------|--------|
| `cassandra_start_on_install` | `false` | When `false`, the role installs and (per `cassandra_start_on_boot`) enables the `cassandra` service but does **not** start it on first install — the node is left for an external operator to bootstrap. When `true`, the role starts the service. A node that is already running is always (re)started so a config change takes effect, regardless of this flag. |
| `cassandra_start_on_boot` | `false` | Controls boot-time enablement only (`systemctl enable`). Independent of `cassandra_start_on_install` — enabling at boot does not start the node during the play. |

### Download verification

The tar install checks the SHA-512 of the tarball before it is extracted. A corrupt, truncated or replaced tarball fails the role, and nothing is installed.

| Variable | Default | Effect |
|----------|---------|--------|
| `cassandra_download_url` | `downloads.apache.org` URL for `cassandra_version` | Tarball URL. The hash is read from the same URL with `.sha512` appended. |
| `cassandra_archive_url` | `archive.apache.org` URL for `cassandra_version` | Used when the download from `cassandra_download_url` fails, for example after a version has moved to the archive. Its hash is read from its own `.sha512` file. |
| `cassandra_checksum` | `""` | Checksum in `algorithm:value` form, for example `sha512:beaf3df6...`. Overrides the `.sha512` files and applies to both URLs. Set it when your mirror does not publish `.sha512` files. |

```yaml
cassandra_download_url: "https://mirror.example.com/cassandra/apache-cassandra-5.0.9-bin.tar.gz"
cassandra_checksum: "sha512:beaf3df6342ef1a0ccc83fa80214f250b32c35cfbb1af591b00e3fd539eef0915bc3b89f0e7ae73f6d50cbb03f6075c4e4cf32d3c46ff9c33f745542fcc925df"
```

### Audit logging

Audit logging is off by default, and two variables turn it on. See
[Audit logging](../../docs/roles/cassandra.md#audit-logging).

### JMX authentication

Set `cassandra_jmx_password` to require a user and password for JMX on 3.11, 4.1 and 5.0. The other settings are
`cassandra_jmx_user`, `cassandra_jmx_password_file`, `cassandra_jmx_password_file_mode` (default `0640`; `0600` keeps the
password from the `cassandra` group), `cassandra_jmx_access_file` and `cassandra_jmx_access`. Keep the
password in Ansible Vault. The role does not show it in `--diff` or verbose output. See
[JMX Authentication](../../docs/roles/cassandra.md#jmx-authentication).

### Latest version check

Before the install, the role compares `cassandra_version` with the newest Apache release of the same `major.minor` line, from the public Apache `releases.json`. A pin behind it prints a `WARNING` line, and a higher release line prints an `INFO` line. The check never stops the install, unless `apache_version_check_fail_on_outdated` is `true`.

| Variable | Type | Default | Purpose |
|----------|------|---------|---------|
| `apache_version_check_enabled` | bool | `true` | `false` makes no request and shows no hints |
| `apache_version_check_url` | str | `https://projects.apache.org/json/foundation/releases.json` | The release list, or a mirror that serves the same JSON object |
| `apache_version_check_host` | str | `localhost` | The host the request runs from |
| `apache_version_check_fail_on_outdated` | bool | `false` | `true` fails on a pin behind the latest release of its line, before any download or package change |

`ansible-playbook -i inventory axonops.axonops.check_apache_versions` reports the installed version against the latest releases. See [Latest version check](../../docs/roles/cassandra.md#latest-version-check) for the messages and the rules.

### File ownership

Cassandra only reads its config, so the role writes the config files as `root:cassandra 0640`: Cassandra reads them
through its group, and only `root` can change them. Other users run the scripts and tools of Cassandra, and those
read these files, so a config file that the `cassandra` user could change would let that user run code as `root`.
A run over an install made by an older version of the role changes the owner without a restart.

The SSL folder is `cassandra:cassandra 0700` and the files copied from `cassandra_ssl_files` are `0600`
(`cassandra_ssl_path_mode`, `cassandra_ssl_files_mode`; set `"0750"` and `"0640"` for the old modes). The data,
commit log, hints, saved caches and log folders are `cassandra:cassandra 0750`. See
[Cassandra file ownership](../../docs/roles/cassandra-file-ownership.md) for the reasons and the attack paths.

## cqlsh on modern Python (3.12+)

The `cqlsh` shipped with Apache Cassandra relies on a Python driver that imports
stdlib modules removed in Python 3.12 (e.g. `asyncore`, `imp`). On distributions
whose **system Python is 3.12 or newer — notably Ubuntu 24.04 and Debian 13** —
the bundled `cqlsh` aborts at startup with an import error. Older distros (Rocky
Linux 9, Ubuntu 22.04, Debian 12) ship Python 3.9–3.11 and are unaffected.

To make `cqlsh` work everywhere, the role provisions a dedicated Python virtual
environment containing the maintained standalone [`cqlsh`](https://pypi.org/project/cqlsh/)
package (which supports modern Python) and installs a wrapper that launches it.
The system Python and the distribution's own `cqlsh` are left untouched.

By default the wrapper is installed as `/usr/local/bin/cqlsh`, which **shadows**
the broken distribution `cqlsh` on the `PATH` (`/usr/local/bin` precedes the
tar install's `bin/` directory), so the plain command just works:

```bash
cqlsh <host> <port>
```

To install the wrapper side-by-side instead of shadowing, set
`cassandra_cqlsh_wrapper_path: /usr/local/bin/cqlsh-venv` and invoke it
explicitly:

```bash
cqlsh-venv <host> <port>
```

| Variable | Type | Default | Purpose |
|----------|------|---------|---------|
| `cassandra_cqlsh_venv_enabled` | bool | `true` | Provision the cqlsh venv and wrapper. Set `false` to skip entirely. |
| `cassandra_cqlsh_venv_path` | string | `/opt/cassandra-cqlsh-venv` | Absolute path of the virtual environment. |
| `cassandra_cqlsh_python` | string | `python3` | Target-host interpreter used to create the venv. The target's own `python3` is fine — the standalone `cqlsh` package supports Python 3.12+. |
| `cassandra_cqlsh_venv_packages` | list | `[cqlsh]` | Packages installed into the venv. `cqlsh` pulls in a compatible driver. Pin a version (e.g. `[cqlsh==6.2.0]`) for reproducible installs. |
| `cassandra_cqlsh_wrapper_path` | string | `/usr/local/bin/cqlsh` | Path of the wrapper script that execs cqlsh from the venv. Defaults to shadowing the distribution `cqlsh` on `PATH`. |

Set `cassandra_cqlsh_venv_enabled: false` on distributions whose Python is 3.11
or earlier (where the bundled cqlsh already works), or in air-gapped
environments without a PyPI mirror.

> **Note:** provisioning the venv installs `cqlsh` from PyPI, so the **target
> host** needs network access (or an internal PyPI mirror) at provision time.
> The venv is built with the target host's own `python3`; no additional Python
> version is required. The role installs `python3-pip` and `python3-setuptools`
> on all targets, plus `python3-venv` on Debian/Ubuntu, because `ansible.builtin.pip` needs
> setuptools on the target.

## jemalloc

By default the role installs jemalloc from the OS packages: `libjemalloc2` on
Debian and Ubuntu, `jemalloc` from EPEL on the RedHat family. It keeps the
exact library that `CASSANDRA_LIBJEMALLOC` in `cassandra-env.sh` already uses.
`bin/cassandra` preloads that library.

As an option, `cassandra_jemalloc_source: github` builds the pinned GitHub
release (5.4.0) on the host into `/opt/jemalloc/<version>`. The OS packages
are behind (about 5.2.1 to 5.3.0), and upstream publishes source tarballs
only. The build needs access to `github.com` (or a mirror) and to OS
repositories with the compiler packages. It checks the tarball against
`cassandra_jemalloc_checksum`, installs `gcc`, `make` and `bzip2` (plus
`libc6-dev` on Debian and Ubuntu, `tar` on the RedHat family), and removes
again the packages it added. It runs under `cassandra_jemalloc_build_dir`
(`/usr/local/src`), not `/tmp`, which is often noexec. A host that already
has the library of the pinned version is not touched. On Debian and Ubuntu
the cqlsh venv installs `python3-pip`, whose recommended `build-essential`
keeps a compiler on the host anyway. A prebuilt jemalloc package from the
AxonOps repository is planned (#294).

| Variable | Default | Purpose |
|----------|---------|---------|
| `cassandra_jemalloc_source` | `os` | `os` installs the OS package. `github` builds the pinned release on the host |
| `cassandra_jemalloc_version` | `5.4.0` | Release to build. Change it together with `cassandra_jemalloc_checksum` |
| `cassandra_jemalloc_checksum` | sha256 of the 5.4.0 tarball | `sha256:<64 hex digits>` |
| `cassandra_jemalloc_url` | the GitHub release asset | Point at an internal mirror or a `file://` path for air-gapped hosts |
| `cassandra_jemalloc_build_dir` | `/usr/local/src` | Folder for the build. It must allow exec |

A host on the GitHub build whose inventory drops `cassandra_jemalloc_source:
github` goes back to the OS library on the next run, with a warning, and
Cassandra restarts. See [jemalloc](../../docs/roles/cassandra.md#jemalloc)
for the full behaviour, offline use and how to remove older builds.

## TLS

With `--diff`, the role shows no diff for `cassandra.yaml` or for the files copied from `cassandra_ssl_files`, because they hold keystore passwords and private keys; those tasks report `changed` with no content.

### JKS (default)

```yaml
cassandra_ssl_internode_encryption: all
cassandra_ssl_client_encryption_enabled: true
cassandra_ssl_internode_keystore_file: /etc/cassandra/conf/.keystore
cassandra_ssl_internode_keystore_pass: "{{ vault_keystore_password }}"
cassandra_ssl_truststore_file: /etc/cassandra/conf/.truststore
cassandra_ssl_truststore_pass: "{{ vault_truststore_password }}"
```

Keystore and truststore passwords may contain any characters. The role quotes them in `cassandra.yaml`. Quotes or escapes added to the value become part of the password. Quote values that YAML reads as a number or boolean, such as `012345` or `yes`, so they reach the role as written.

#### Password files (`cassandra_use_password_files`) — not supported

> **⚠ Not supported on this role's Cassandra versions.** The `keystore_password_file:` / `truststore_password_file:` keys were added in **Apache Cassandra 6.0** ([CASSANDRA-13428](https://issues.apache.org/jira/browse/CASSANDRA-13428)) and do **not** exist in Cassandra 4.1.x or 5.0.x — the only versions this role supports. On those versions Cassandra rejects the keys at startup with `Invalid yaml. Please remove properties [truststore_password_file, keystore_password_file]` and refuses to boot.

For this reason `cassandra_use_password_files` defaults to `false` and the role **force-disables it with a warning** if you set it `true`, falling back to inline `keystore_password:` / `truststore_password:`. The variable is retained only so the path can be re-enabled once Cassandra 6.0+ becomes a supported target. Keep JKS passwords out of source control with Ansible Vault instead.

The protocol, cipher suites, keystore type and client certificates can also be set. See [Protocol, cipher suites and client certificates](../../docs/roles/cassandra.md#protocol-cipher-suites-and-client-certificates).

### PEM-based TLS (Cassandra 4.1+)

Set `cassandra_ssl_internode_ssl_context_factory: pem` (and/or `cassandra_ssl_client_ssl_context_factory: pem`) to use `PEMBasedSslContextFactory`.

Two modes are available:

**Inline mode** — pass PEM content as variable values (store in Ansible Vault):

```yaml
cassandra_ssl_internode_encryption: all
cassandra_ssl_internode_ssl_context_factory: pem
cassandra_ssl_internode_pem_private_key: "{{ vault_cassandra_internode_pem_key }}"
cassandra_ssl_internode_pem_trusted_certificates: "{{ vault_cassandra_internode_pem_ca }}"
```

**File mode** — leave `pem_private_key` empty and point `keystore_file` / `truststore_file` at PEM files on the target:

```yaml
cassandra_ssl_internode_encryption: all
cassandra_ssl_internode_ssl_context_factory: pem
cassandra_ssl_internode_keystore_file: /etc/cassandra/tls/node-combined.pem
cassandra_ssl_truststore_file: /etc/cassandra/tls/ca.pem
```

For client connections, use `cassandra_ssl_client_ssl_context_factory`, `cassandra_ssl_client_keystore_file` and, with client certificates, `cassandra_ssl_client_truststore_file`.

The keystore password variables are not used in file mode. For an encrypted key, set `cassandra_ssl_internode_pem_private_key_password` or `cassandra_ssl_client_pem_private_key_password`, and see [PEM-based TLS](../../docs/roles/cassandra.md#pem-based-tls-cassandra-41) for the formats that work. The passwords may contain any characters; the role quotes them in `cassandra.yaml`. Quote them in the inventory too, so YAML keeps a value such as `0777` or `yes` as a string.

**Key requirements:**
- Private keys must be **PKCS#8** format (`-----BEGIN PRIVATE KEY-----`). Convert PKCS#1 keys with `openssl pkcs8 -topk8 -nocrypt -in server.key -out server-pkcs8.key`.
- `private_key` / `keystore_file` must contain the private key **and** certificate chain **concatenated** — Cassandra reads both from the same value.

Generate a PKCS#8 key and self-signed certificate:

```bash
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out node.key
openssl req -new -x509 -key node.key -out node.crt -days 365 -subj "/CN=$(hostname -f)"
cat node.key node.crt > node-combined.pem
```

See `defaults/main.yml` for the full list of PEM variables (`cassandra_ssl_internode_pem_*` and `cassandra_ssl_client_pem_*`). See [docs/roles/cassandra.md](../../docs/roles/cassandra.md) for detailed descriptions and additional examples.

## Example Playbook

```yaml
- hosts: cassandra
  roles:
    - role: axonops.axonops.java
    - role: axonops.axonops.cassandra
      vars:
        cassandra_cluster_name: my-cluster
        cassandra_dc: dc1
```

## Upgrade Notes

For a rolling version upgrade without an outage, see [Upgrading Existing Deployments](../../docs/upgrading.md).

### 0.9.0: option to build jemalloc from the GitHub release

`cassandra_jemalloc_source` is new and defaults to `os`, which installs
jemalloc from the OS packages as before. Upgrading the collection does not
change `cassandra-env.sh` or restart Cassandra on hosts that use the OS
library. With `os` the role never downloads from GitHub and never installs
compiler packages.

`cassandra_jemalloc_source: github` is opt-in. It builds the pinned release
on the host, which needs access to `github.com` (or a mirror in
`cassandra_jemalloc_url`) and OS repositories that carry `gcc`, `make`,
`bzip2` and `libc6-dev` or `tar`. A prebuilt jemalloc package from the
AxonOps repository is planned (#294).

Setting `cassandra_jemalloc_source: github` on a running cluster changes
`CASSANDRA_LIBJEMALLOC` and notifies `Restart Cassandra` on every host in the
play. So does removing it again later: the host goes back to the OS library,
the role prints a warning, and Cassandra restarts. Run either change with
`serial: 1`. The handler does not wait for the node to rejoin the ring, so
check `nodetool status` between nodes or follow
[Upgrading Existing Deployments](../../docs/upgrading.md). The build installs
the compiler packages for a short time, and these can pull in a newer libc
(through `glibc-devel` or `libc6-dev`). The role removes the compiler
packages afterwards, but not that libc upgrade:

```yaml
- hosts: cassandra
  serial: 1
  roles:
    - role: axonops.axonops.cassandra
      vars:
        cassandra_jemalloc_source: github
```

### After 0.8.0 — Cassandra 4.1 durations and sizes corrected

Earlier versions wrote wrong values to `cassandra.yaml` on Cassandra 4.1. Some
stopped Cassandra starting (`credentials_validity: 2mms`), and others were too
small, for example `read_request_timeout: 5ms` instead of 5 seconds. The role now
converts each value to the unit the template writes. See
[Durations and sizes](../../docs/roles/cassandra.md#durations-and-sizes).

On a running 4.1 node, the next run changes these settings in `cassandra.yaml`
and restarts Cassandra: `read_request_timeout`, `range_request_timeout`,
`write_request_timeout`, `counter_write_request_timeout`,
`cas_contention_timeout`, `truncate_request_timeout`, `request_timeout`,
`roles_validity`, `roles_update_interval`, `permissions_validity`,
`permissions_update_interval`, `credentials_validity`,
`credentials_update_interval`, `commitlog_sync_period`,
`dynamic_snitch_reset_interval`, `trickle_fsync_interval`, `counter_cache_size`,
`counter_cache_save_period` and the two `entire_sstable_*_throughput_outbound`
settings. Run it one node at a time (`serial: 1`).

If you worked around the bug by setting plain numbers on 4.1 hosts, those still
mean the same thing and need no change.

### 0.6.0 — `cassandra_data_directory` default changed (breaking)

`cassandra_data_directory` now defaults to `/var/lib/cassandra/data` (previously
`/var/lib/cassandra`). New installs are unaffected.

For an **existing** cluster that relied on the old default, the data path moves,
so Cassandra would start against an empty directory. The role refuses to run in
that situation: a preflight guard fails the play when `cassandra_data_directory`
contains no `system` keyspace directory while its parent does (i.e. data is
still laid out under the old default). The guard can be disabled with
`cassandra_data_directory_check: false` once the data location is confirmed.

Migrate **one node at a time**, confirming the node is back to `UN` in
`nodetool status` before moving to the next:

1. Flush memtables and stop accepting writes: `nodetool drain`.
2. Take a safety snapshot (cheap, hard links): `nodetool snapshot -t pre-datadir-move`.
   The snapshot lives inside each keyspace directory and moves with it.
3. Stop Cassandra on the node.
4. Create `/var/lib/cassandra/data` and move the existing keyspace directories
   into it. The keyspace directories are the top-level subdirectories of
   `/var/lib/cassandra` (`system/`, `system_schema/`, `system_auth/`,
   `system_distributed/`, `system_traces/`, and your application keyspaces).
   For example:

   ```bash
   mkdir /var/lib/cassandra/data
   cd /var/lib/cassandra
   mv system system_schema system_auth system_distributed system_traces <your_keyspaces> data/
   ```

   Do **not** move `commitlog/`, `hints/`, `saved_caches/`, `cdc_raw/`, or
   filesystem metadata such as `lost+found/`.
5. Fix ownership: `chown -R cassandra:cassandra /var/lib/cassandra/data`.
6. Start Cassandra and verify the node rejoins the ring (`nodetool status`
   shows `UN`), schema agreement holds (`nodetool describecluster` shows a
   single schema version), and existing tables are readable.
7. Only then proceed to the next node. Once the whole cluster is migrated,
   clear the snapshots: `nodetool clearsnapshot -t pre-datadir-move`.

To keep the previous behavior instead, pin the variable:

```yaml
cassandra_data_directory: /var/lib/cassandra
```
## Example: Cassandra 3.11

Cassandra 3.11 requires Java 8 and uses the legacy `cassandra.yaml` schema.
The role picks the right template directory (`templates/3.11.x/`), variable
set (`vars/cassandra-3.11.yml`) and config file list (single `jvm.options`)
automatically when `cassandra_version` starts with `3.11`.

```yaml
- hosts: cassandra
  become: true
  vars:
    cassandra_version: 3.11.17
    cassandra_cluster_name: legacy-cluster
    cassandra_dc: dc1
    cassandra_rack: rack1
    cassandra_max_heap_size: 4G
    cassandra_seeds: "{{ groups['cassandra'] | map('extract', hostvars, ['ansible_default_ipv4', 'address']) | list | join(',') }}"
  roles:
    - role: axonops.axonops.java
      # No need to set java_zulu_version — the java role detects 3.11 → Java 8.
    - role: axonops.axonops.cassandra
```

A full working example lives at [`examples/cassandra-3.11.yml`](../../examples/cassandra-3.11.yml).
