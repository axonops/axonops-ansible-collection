# Changelog

All notable changes to this collection are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **Getting started course**: `docs/getting-started/` has nine lessons that take a reader with no Ansible
  experience from installing Ansible to a three-node Cassandra cluster monitored by a self-hosted AxonOps
  server. Each lesson has its own runnable project files. Two more courses,
  `docs/getting-started/existing-cluster/`, connect a running cluster to AxonOps Cloud or to
  a self-hosted AxonOps server with the existing cluster playbooks, and change nothing else.
- **Keystore types for Cassandra 5.0 in the `cassandra` role** (#219):
  `cassandra_ssl_internode_store_type` and `cassandra_ssl_client_store_type` can be `JKS` or
  `PKCS12`.
- **API address in the `server` role** (#220): `axon_server_api_listen_address` sets `api_host`
  in `axon-server.yml`, for example to `127.0.0.1` when the dashboard runs on the same host.
  Without it, the file does not change.
- **SAML single sign-on in the `server` role** (#221): `axon_server_saml_enabled` and
  `axon_server_saml_setting` write the SAML settings to `axon-server.yml`. The role checks
  the required settings before it changes anything, and can copy the certificate, key and
  identity provider metadata from the control node. The output for LDAP and for no
  authentication does not change.
- **Log rotation in the `dash` role** (#218): `axon_dash_logrotate_enabled` installs
  `logrotate` and rotates `/var/log/axonops/axon-dash*.log`, by default every day with 14
  compressed files. It is off by default. The role stops when another `logrotate` file
  already covers the log.
- **`openldap` role can create a bind account** (#215): `openldap_bind_user` and
  `openldap_bind_password` create an account that AxonOps Server uses to look up people. It
  can search, but not write or read password hashes, and it is in no group.
  `openldap_axon_server_ldap_setting` then uses it as `bindDN`. Without these variables
  nothing changes.
- **`openldap` role can use TLS files that are already on the server** (#225): with
  `openldap_tls_remote_src: true`, `openldap_tls_cert`, `openldap_tls_key` and
  `openldap_tls_ca` are paths on the directory server, so a private key created there does
  not have to be copied to the control node. The default is unchanged.
- **Playbooks for existing Cassandra clusters**: `inspect_cluster`,
  `connect_existing_cluster`, `rolling_restart` and `disconnect_existing_cluster` in the new
  `playbooks/` folder connect a running Cassandra cluster that this collection did not
  install to AxonOps Cloud or self-hosted AxonOps. They install the AxonOps agent and Java
  agent with a listed set of changes, refuse a Java agent that does not match the running
  Cassandra and Java, and refuse a user, group, service or `cassandra-env.sh` folder that
  the running Cassandra does not use. They check the group memberships and that the Java
  agent loads once, do not restart Cassandra while connecting, and undo the changes on
  request. See `docs/existing-clusters.md`. The Molecule scenario
  `extensions/molecule/existing-cluster` tests them against the Apache Debian package, the
  Apache RPM and a tar file install.

- **Configurable Debian repository for `agent`, `dash` and `cqlai`**: these roles hard-coded
  `packages.axonops.com` for the apt source, and all four Debian roles hard-coded the signing
  key URL. `agent`, `dash` and `cqlai` now read `axonops_debian_repository`, as `server`
  already did, and all four take the key from the new `axonops_debian_repository_key_url`,
  so an internal mirror can replace `packages.axonops.com`. Defaults are unchanged.

- **CLI: `--cluster-type` flag**: `cli/axonopscli` accepted only Cassandra clusters. Every
  component built its API URL with a hardcoded `cassandra` segment, so the CLI could not target a
  DSE or Kafka cluster no matter what was passed. Added a global `--cluster-type` flag (env var
  `AXONOPS_CLUSTER_TYPE`, default `cassandra`, also accepts `dse` and `kafka`) and threaded it
  through every component's URL (`nodes`, `repair`, `scheduledrepair`, `dashboard`, `silence`).
  Also fixed `Application.get_axonops()`, which was passing the cluster *name* into the
  `cluster_type` parameter of the `AxonOps` client instead of an actual cluster type.

### Changed

- **LDAP examples** (#223): connecting AxonOps Server to a directory and installing one are
  now separate. `examples/axon-server-ldap.yml` connects to any LDAP directory, and the
  optional `examples/openldap.yml` installs one. They replace
  `examples/openldap-axon-server.yml`.

  `examples/axon-server.yml` and `examples/air-gapped/axon-server.yml` no longer turn on
  LDAP. Running the new version against a server with LDAP login **turns login off**, so set
  `axon_server_ldap_enabled` and `axon_server_ldap_setting` first. In the air-gapped
  playbook, `install_openldap: true` alone no longer turns on login.

  For a directory that was installed with the old example, set `openldap_base_dn` in
  `examples/openldap.yml` to the old value (`dc=axonops,dc=local` by default) and
  `openldap_tls_common_name` to the name in its certificate. AxonOps Server now checks that
  certificate, so its host must trust the CA.
- **`examples/cassandra-rolling-start.yml`** (breaking) now runs the new `rolling_restart`
  playbook: it drains each node, restarts it, waits until every node is up, and stops if a
  node is already down. It no longer starts or restarts `axon-agent`, and the `state`
  variable is gone.

- **Cassandra agent loaded via `axonops-jvm.options`** (#148): the `cassandra` role
  `cassandra-env.sh` templates (3.11.x, 4.1.x, 5.0.x) now source
  `/usr/share/axonops/axonops-jvm.options` when that file is present (shipped by AxonOps
  Cassandra agents >= 1.1.0 for 3.11/4.0/4.1/5.0), and fall back to the raw
  `-javaagent:...` line only on older agents that do not provide it. The check is done at
  runtime in the shell, so it is correct regardless of the installed agent version.

### Fixed

- **Modules and the `configurations` role no longer print secrets** (#211): a failed API
  request put the request headers and data in the error message, which exposed the API token,
  the login password and integration secrets. Errors now show the method and URL with the
  server's response or the connection error. On a 401 or 403 they also name the credential
  that was used and its environment variable, but never the value. The secret arguments of
  the integration, `backup` and `commitlog_archive` modules have `no_log`, and stored secrets
  are masked in the diff. The role printed the secrets in its `config/` files with `-v` or
  `enable_logging: true`, and now hides them. Replace every token, password or webhook URL
  that appeared in output that was shared or stored, for example in CI logs.
- **`cassandra` and `kafka` roles restarted `axon-agent` on every run** (#208): the check for
  the group membership of the `axonops` user compared a user ID with user names and never
  matched. The agent is now restarted only when the role has to change the user's group or
  home folder. Both roles also removed `axonops` from every other extra group. On a host with
  both roles, each run removed the group that the other role had added. Extra groups are now
  kept.
- **`agent` role required a client certificate for plain TLS** (#224): with
  `axon_agent_tls_mode: TLS`, the role stopped unless `axon_agent_tls_certfile` and
  `axon_agent_tls_keyfile` were set, and then did not use them. They are now required only
  for `mTLS`.
- **`cassandra` role ignored `audit_logging_options`** (#212): `defaults/main.yml` defined this
  variable, but the templates for 4.1 and 5.0 read `cassandra_audit_logging_options`, so
  nothing was audited and no error was shown. The default now has the name that the templates
  use. The old name with `enabled: true` stops the play on 4.1 and 5.0, and the message names
  the new variable. The role also warns if only `cassandra_audit_log_enabled` is set.
  `cassandra.yaml` holds the `audit_logging_options` block only when `enabled` is `true`.
  Where `cassandra_audit_logging_options` is set and `enabled` is not `true`, the next run
  removes that block and restarts Cassandra. `nodetool enableauditlog` then uses the
  Cassandra defaults unless options are passed to it.
- **`cassandra_jmx_password` did not protect JMX on 3.11 and 4.1** (#216): the `cassandra` role
  wrote the password file, but JMX authentication stayed off, so every local user could still
  run `nodetool`. The password now turns on authentication on 3.11, 4.1 and 5.0.
  `cassandra_jmx_password_file` has a default, so setting only the password no longer fails.
  On 3.11 and 4.1 nodes that already set the password, the next run restarts Cassandra, and
  JMX then requires the password. Give the credentials to scripts and tools that connect to
  JMX first. Where an access file is configured, check that it lists the JMX user. On 3.11,
  the role now stops if `cassandra_jmx_access_file` is set but neither the file nor
  `cassandra_jmx_access` exists, because Cassandra would not start. On 4.1, Cassandra now
  reads `cassandra_jmx_password_file` instead of `/etc/cassandra/jmxremote.password`, and
  uses the access file if both access variables are set.
- **`cassandra` role: PEM files did not work** (#217): without an inline key, the role wrote
  an empty key to `cassandra.yaml` instead of the paths in
  `cassandra_ssl_internode_keystore_file`, `cassandra_ssl_client_keystore_file` and the
  truststore variables. It now writes the paths, on 4.1 and 5.0. The role also stops early
  when a PEM key or the trusted certificates are missing.

  On 4.1 with PEM, `cassandra_ssl_client_encryption_protocol` had no effect and is now used.
  A playbook that already sets it to something other than `TLS` changes `cassandra.yaml`,
  Cassandra restarts, and clients without that protocol cannot connect.

  With PEM and no inline key, `cassandra.yaml` also changes when TLS is off, and Cassandra
  restarts. If the key file exists, Cassandra then accepts encrypted connections next to
  unencrypted ones.

- **`cassandra` role ignored TLS settings on 5.0** (#219):
  `cassandra_ssl_internode_protocol`, `cassandra_cipher_suites_server_encryption` and
  `cassandra_ssl_internode_require_client_auth` had no effect on 5.0. With PEM,
  `cassandra_ssl_client_encryption_protocol` and `cassandra_cipher_suites_client_encryption`
  had no effect either. All of them are now used.

  **Check these variables before upgrading a 5.0 cluster that already sets them.**
  `cassandra.yaml` changes, Cassandra restarts, and values that were ignored before now
  decide who can connect. With `cassandra_ssl_internode_require_client_auth: true`, the
  certificate and truststore of every node must be valid for client authentication, or the
  nodes cannot connect to each other. `false` now turns the check off between nodes, even if
  `cassandra_ssl_client_require_client_auth` is `true`. Without it, 5.0 still uses the client
  setting.

  `cassandra_ssl_files` are now also copied when only client TLS is on. They replace files
  with the same name in `cassandra_ssl_path`, so the copies on the control node must be
  current.

  `cassandra_ssl_internode_require_client_auth` no longer has a default, and the unused
  variable `cassandra_server_encryption_options_require_client_auth` was removed. Playbooks
  that read them need their own default.
- **`axon-server.yml` was readable by every local user with access to its folder** (#204): the
  file holds the search database, CQL and LDAP passwords and the license key, and the
  `server` role wrote it with mode `0644`. The packages close the `/etc/axonops` folder to
  other users, but the `kafka` role opens it. The mode of the file is now `0640`, also for
  existing files after the next run. That run restarts `axon-server`. The role also no longer
  shows a diff for this file, because `--diff` printed the passwords. Replace these passwords
  if untrusted local users had access, or if the output of a run with `--diff` was shared or
  stored.
- **Special characters in passwords broke `axon-server.yml`** (#205): the `server` role wrote
  the search database user name and password without quotes. A password such as `!Abcdef123`
  made the file invalid, and others were cut short or read as a number. The search database
  and CQL credentials and the license key are now quoted and escaped, so every character is
  kept. Remove any quotes or escaping that were added inside these values as a workaround,
  such as `"'!Abcdef123'"` for the search database password or `\"` in a CQL password. Spaces
  at the start or end of the search database credentials are now kept too. If a search
  database user name or password is set, the file changes once, and `axon-server` restarts on
  the next run.
- **mTLS did not work with the `server` role** (#213): `skipVerify` in `axon-server.yml` was
  written as text, such as `'False'`, and axon-server 2.1.0 does not start with that. It is
  now a boolean. A missing `axon_server_tls_cafile` now stops the play with a clear message.
  With `axon_server_tls_mode: mTLS`, the file changes once, and `axon-server` restarts on the
  next run.
- **The nginx proxy of the `dash` role could not be installed, and its TLS settings were
  outdated** (#222): with `ssl_create: true`, the role installed packages that Debian, Ubuntu
  and Rocky Linux do not have. The proxy now allows TLS 1.2 and 1.3 instead of TLS 1.1 and
  1.2, and sends the `Host`, `X-Real-IP`, `X-Forwarded-For` and `X-Forwarded-Proto` headers.
  New optional keys of `axon_dash_nginx` set the ciphers, curves, HTTP redirect and HSTS.
  nginx starts at boot, and the role tests the configuration and reloads nginx instead of
  restarting it, except when `listen` changes. If the test fails, the old file is put back.
  The role no longer changes the permissions of other sites' files. On hosts with SELinux
  enabled, it sets `httpd_can_network_connect`. With `enabled: true`, the configuration file
  changes on the next run.
- **The SSL certificate check in the examples never checked OCSP and passed when the port was
  down** (#214): the check now covers only the expiry of the certificate, and says so. It
  gives a warning when the endpoint is unreachable or does not use TLS. Nodes that require
  client certificates are now checked too. Existing copies of the check do not change, so
  copy the new version or run the playbook with the updated example. Remove the check from
  clusters without TLS.
- **`preflight` memory check was reversed** (#206): it warned on hosts with 8 GB or more and
  said nothing on hosts with less. It now warns below `preflight_min_memory_mb`, which is
  `7500` by default, so that a server sold as 8 GB passes. The message has the detected and
  the recommended amount. The check still never fails a play.
- **`opensearch` role could not continue after an interrupted download** (#207): a first run
  that stopped between the download and the extraction made every later run fail, because the
  role installed only when the download changed something. It now looks at what is installed.
  It also no longer downloads the archive again when the same version is installed and `/tmp`
  was cleared.

- **`agent` role added the agent twice on method switch** (#148): the
  `Add AxonOps agent config to cassandra-env.sh` task appended `axon_agent_cassandra_config`
  with no `regexp`, so switching an existing install from the old raw `-javaagent` line to
  `. /usr/share/axonops/axonops-jvm.options` left both lines and loaded the agent twice. The
  task now matches any existing `axonops` agent line and replaces it in place.

- **`examples/self-hosted-example/` was not runnable as documented**: the playbooks referenced
  inventory groups that were never defined, so the quick starts failed on an undefined variable,
  and the AxonOps Server inventory was missing variables the `server` role requires. The three
  groups are now consistently named and, being valid Python identifiers, no longer trigger
  Ansible's `Invalid characters were found in group names` warning: `axonops_server`,
  `axonops_searchdb`, `axonops_cassandra` (role tag names are unchanged). Also fixed:
  - `axon_server_org_name` is now set in both server inventories — the `server` role asserts on it,
    so step 3 of both quick starts previously aborted.
  - The search backend connection settings, including the OpenSearch admin credentials, moved to
    the `axonops_server` group where the `server` role actually runs; they had worked only because
    one host was a member of both groups. The Cassandra metrics store settings
    (`axon_server_cql_hosts` and credentials) were absent entirely and have been added.
  - For Elasticsearch, `axon_server_searchdb_hosts` pointed at the server rather than the search
    nodes, and the hand-maintained `es_master_nodes` list named a single master-eligible node,
    leaving the cluster without a quorum and without `cluster.initial_master_nodes` so it never
    bootstrapped. All three nodes are now master-eligible and hold data, with the seed and
    bootstrap lists derived from the group.
  - `axon-cassandra.yml` documented itself as deploying the AxonOps Agent but omitted the `agent`
    role; it now includes it, and its host-specific variables moved to the inventory.
  - The dashboard was left on the `axon_dash_listen_address` default of `127.0.0.1` and so was
    unreachable; both inventories now bind it explicitly.
  - The README documents the group contract, the required variables, the Cassandra-before-server
    ordering, and how to reach the dashboard.

- **OpenSearch on aarch64**: the `opensearch` role hardcoded the `linux-x64` tarball, so on an
  arm64 host it installed the x86-64 bundle and the service died 70 ms after start with the
  bundled JDK reporting `Exec format error` — masked in the journal, because
  `install_demo_configuration.sh` discards stderr and `opensearch-tar-install.sh` prints an
  unrelated `OPENSEARCH_INITIAL_ADMIN_PASSWORD` banner unconditionally. The download URL now uses
  the new `opensearch_arch` variable, derived from `ansible_architecture` (`x64` / `arm64`) and
  overridable, and the cached tarball path is arch-qualified so a stale wrong-arch download is not
  reused. A preflight assert rejects other architectures with an actionable message instead of
  installing an unrunnable bundle. Fixes #140. Pre-existing since the role was added in #61; not
  a regression from the version bump above.

### Changed

- **Default Apache Cassandra version bumped to 5.0.9**: `cassandra_version` (already `5.0.9` in
  `roles/cassandra/defaults/main.yml`) is now consistent everywhere — `k8ssandra_cassandra_version`
  and `k8ssandra_image_tag` in `roles/k8ssandra/defaults/main.yml`, all `cassandra` and `k8ssandra`
  molecule scenarios, `examples/k8ssandra.yml`, `examples/full-example/`, and the docs. The
  `ghcr.io/axonops/k8ssandra/cassandra:5.0.9` image tag is published, so no k8ssandra pin is held back.

- **Default OpenSearch version bumped to 3.8.0**: `opensearch_version` in
  `roles/opensearch/defaults/main.yml`, both opensearch molecule scenarios,
  `examples/opensearch.yml`, and the docs. No `opensearch.yml` config keys, security-plugin
  settings, or `searchguard-tlstool` behaviour used by the role changed between 3.6.0 and 3.8.0,
  so the templates are unchanged. `devcluster_opensearch_version` stays on the 2.x line (`2.19.1`)
  by design.

- **cassandra role — OS and JVM tuning aligned with current guidance**: Transparent Huge Pages are
  now disabled at the operating-system level by a `cassandra-disable-thp.service` systemd unit
  (`cassandra_disable_thp`, default `true`), and `-XX:+UseTransparentHugePages` has been removed
  from the 4.1.x and 5.0.x JVM options templates. Swap is now disabled outright — `swapoff -a`
  plus commenting out swap entries in fstab (`cassandra_disable_swap`, default `true`) — instead
  of relying on `vm.swappiness=1`, which has been dropped from
  `/etc/sysctl.d/99-cassandra.conf`. Shenandoah keeps its default `adaptive` heuristic and emits
  no fixed young generation size, now asserted by molecule `verify.yml` playbooks for the
  `shenandoah` and `g1` scenarios. The host-level tuning tasks (sysctl, swap, THP) now detect
  container guests from `ansible_virtualization_tech_guest` as well as
  `ansible_virtualization_type`, so they no longer run — and tune the host kernel — inside
  containers that report a virtualization type other than `docker`, and `swapoff -a` is
  gated behind `cassandra_swapoff_active` so the fstab rewrite can be exercised on its own.
  Fixes
  [#142](https://github.com/axonops/axonops-ansible-collection/issues/142).

### Added

- **ansible-navigator example**: `examples/ansible-navigator.yml` runs the example playbooks inside
  `ghcr.io/axonops/axonops-ansible-ee`, so a control node needs only a container runtime and
  `ansible-navigator`. `examples/README.md` documents the interactive TUI, `--mode stdout` for CI,
  artifact replay, and the podman and `~/.ssh` mount gotchas.

### Fixed

- **`configurations` role: credentials, `cluster_type`, and DSE support**: task files for
  `alert_routes`, `adaptive_repair`, `dashboards`, `log_alerts`, `backups`, `metrics_alerts`,
  `slack_integration`, `human_readableid`, `logcollector`, `pagerduty_integration`,
  `teams_integration`, `agent_disconnection_tolerance`, `commitlogs_archive`, `service_checks`, and
  `info` no longer duplicate a partial, buggy `lookup('env', 'AXONOPS_TOKEN')` /
  `lookup('env', 'AXONOPS_API_TOKEN')` chain for `auth_token` (the second fallback incorrectly
  reused the `api_token` env var). They now pass `base_url`, `auth_token`, `api_token`, `username`,
  `password`, `override_saas`, `use_saml`, and `validate_certs` straight through with
  `default(omit)`, trusting the shared `env_fallback` already declared once in
  `plugins/module_utils/axonops_utils.py`, while still allowing a per-item override (e.g.
  `adaptive_repair.auth_token`) to take precedence over a role-level variable, which takes
  precedence over the environment variable.
  Seven of those files (`adaptive_repair`, `agent_disconnection_tolerance`, `human_readableid`,
  `logcollector`, `pagerduty_integration`, `slack_integration`, `teams_integration`) were also never
  passing `cluster_type` to their module call at all, silently defaulting to `cassandra` regardless
  of the role's actual `cluster_type` — this broke every one of these features against a Kafka or
  DSE cluster. All are fixed to forward `cluster_type` the same way the other task files already
  did.
  `roles/configurations/tasks/main.yml` now lowercases `cluster_type` unconditionally (AxonOps
  registers cluster types in lowercase, e.g. `dse`, not `DSE`), and the `cassandra`-only `when:`
  gates on `adaptive_repair`, `commitlogs_archive`, and `human_readableid` now also match `dse`,
  since DSE is Cassandra-based and was being incorrectly excluded.
  `docs/roles/configurations.md` documents the full variable resolution order (per-item → role
  variable → environment variable → module default) and the lowercase `cluster_type` requirement.

- **Execution Environment base image**: re-pinned the `centos:stream9` manifest-list digest in
  `ci/execution-environment/execution-environment.yml` to
  `sha256:64e5a212e4f2e7b706dbd822968914bb8def7de0a7fdfd3bf248241f8758101c`. The previous digest
  had been pruned from quay.io, so every EE build failed with
  `failed to resolve source metadata ... not found`.

- **Collection dependencies**: `galaxy.yml` now declares the collections the roles call
  (`ansible.posix`, `community.general`, `community.crypto`, `community.docker`,
  `kubernetes.core`) as `dependencies:`, so `ansible-galaxy collection install axonops.axonops`
  installs them automatically. They are also added to
  `ci/execution-environment/requirements.yml`, fixing execution-environment runs that failed with
  `couldn't resolve module/action 'ansible.posix.sysctl'` because the published
  `ghcr.io/axonops/axonops-ansible-ee` image contained only `axonops.axonops`. The
  self-containment check in `.github/workflows/execution-environment.yml` now asserts every
  collection is present and resolvable with networking disabled, so the regression cannot ship
  again. Fixes [#135](https://github.com/axonops/axonops-ansible-collection/issues/135).

### Changed

- **Release workflow**: tagging the repository now bumps the collection version
  automatically instead of failing when `galaxy.yml` was not updated by hand.
  `.github/workflows/release.yml` derives the version from the `v*` tag, writes it into
  `galaxy.yml` on the default branch and pushes that bump commit, and applies the same
  version to the tree used by the package and publish jobs so the artefact uploaded to the
  GitHub release and to Ansible Galaxy always carries the tagged version. The Execution
  Environment release build follows the same rule: it now bakes in the collection at the tag
  being built instead of failing when `ci/execution-environment/requirements.yml` still pinned
  the previous release, and the release workflow commits the matching pin back to the default
  branch alongside the `galaxy.yml` bump.

### Added

- **Ansible Execution Environment**: new `ci/execution-environment/`
  `ansible-builder` (v3) definition producing `ghcr.io/axonops/axonops-ansible-ee`,
  a self-contained image bundling `ansible-core` 2.18.4, this collection installed from an
  explicit git tag, and the Python dependencies the AxonOps modules need. The base image is
  pinned by manifest digest and nothing is downloaded from Galaxy or PyPI at container start. The
  image carries no entrypoint: consumers pass the playbook to run as the container command, so a
  single image serves every use of the collection from a container.
  `.github/workflows/execution-environment.yml` builds it for `linux/amd64` and `linux/arm64`,
  pushes a version tag plus `latest` on `v*` git tags, and builds without pushing on pull
  requests. `ci/execution-environment/README.md` documents the reproducible local build and
  the published tag scheme.

- **Configurations exporter**: new `configurations_exporter/` tool that exports the
  AxonOps configuration of a cluster as YAML. `configurations_exporter.py` is a thin
  front end over the new `src` package (`application.py`, `axonops.py`, `exporter.py`,
  `urls.py`, `utils.py`). The `export` command reads alert rules, dashboards,
  integrations, health checks, log collectors, silences, adaptive and scheduled
  repairs, backups, commitlog archiving, and agent disconnection tolerance, and writes
  one YAML file per section into `exports/<org>/<cluster>/<section>.yaml`;
  `--section` restricts the export. Sections the API rejects — a cluster with no
  commitlog archiving configured, say — are skipped and named in the summary;
  `--fail-on-error` stops at the first one instead. A `sections` command lists what
  can be exported. Every global option
  (`--org`, `--cluster`, `--cluster-type`, `--token`, `--username`, `--password`,
  `--url`) falls back to the matching `AXONOPS_*` environment variable. Only the org
  is required: without `--cluster` the cluster list is read from `/api/v1/orgs` and
  every cluster of the organisation is exported, each with the type the API reports
  for it; credentials are optional too, so a self-hosted instance with authentication
  disabled is exported without sending an `Authorization` header. Every export also
  writes the matching CLI settings into `exports/<org>/`: a `.env.axonops` with the
  connection variables (the token and the password are left as commented
  placeholders — no credential is written to disk) and an `<org>.sh` replaying the
  configuration through `axonopscli`. Sections the CLI cannot set yet are listed as a
  TODO comment in the script.

- **CLI `health` command**: reports the health of every cluster visible to the
  organisation. A new `Orgs` component queries `/api/v1/orgs` and flattens the
  returned org / type / cluster tree, mapping status `0`/`1`/`2` to
  `OK`/`Warning`/`Error` (anything else is `Unknown`). By default only the
  clusters that are not OK are printed; `--show-healthy` also lists the healthy
  clusters and the nodes of `--cluster`, and `--show-orgs` lists the visible
  organisations. The command exits `1` when any cluster is not OK, so it can be
  used as a check in a script or a CI job.

### Changed

- **CLI**: `--help` now describes the tool as the "AxonOps CLI" rather than the
  "AxonOps Adaptive Repair CLI", which no longer covered what it does.

- **CLI**: the `info` command is now `health`. The connection and authentication
  summary it used to print is shown only with `-v`; the default output is the
  cluster health report.

- **CLI**: all API endpoints are now declared in a single `axonopscli/urls.py`
  module instead of a per-component class attribute, so changing an endpoint is
  a one-line edit in one place.

### Fixed

- **CLI**: the nodes endpoint in `AxonOps.find_nodes_ids` was missing its
  leading slash, so it was concatenated onto the host with no separator.

- **configurations role**: opt-in health / config check via the `info` tag
  (tagged `info` + `never`, so it only runs with `--tags info`). It queries the
  AxonOps API for the target `org` and `cluster`, validates the `use_saml`
  setting by retrying once with the opposite value (failing with a clear message
  if the opposite value is the one that works), and fails the play if any
  monitored component reports a non-zero `status`, returning a structured
  `unhealthy` list.
- **info module**: `use_saml` documentation, SAML flip-retry health check, and
  component status validation (`unhealthy` return field).
- **chrony role**: installs and configures chrony (`chronyd`) for NTP time
  synchronization, critical for Cassandra (timestamp-based conflict
  resolution, LWTs), Kafka, and OpenSearch/Elasticsearch cluster health.
  Standalone role with no dependencies. NTP-related variable names
  (`ntp_prefered_server`, `ntp_secondary_server`, `ntp_third_server`,
  `ntp_fourth_server`, `ntp_servers`, `ntp_pool_hosts`,
  `ntp_allowed_clients`, `chrony_extra_options`) intentionally match the
  legacy Digitalis `ar-chrony` role for drop-in compatibility. Also stops,
  disables, and masks `systemd-timesyncd` when present by default
  (`chrony_disable_timesyncd: true`) to avoid two NTP clients fighting.
  ([#119](https://github.com/axonops/axonops-ansible-collection/issues/119))

### Changed

- **configurations role**: the preamble tasks (`org`/`cluster`/`cluster_type`
  resolution and the required-variable assertion) are now tagged `always`, so
  `--tags info` (and other tag selections) run the required setup standalone.
- **cassandra (BREAKING)**: `cassandra_data_directory` now defaults to
  `/var/lib/cassandra/data` (previously `/var/lib/cassandra`), matching the
  upstream Apache Cassandra layout. New installs are unaffected. Existing
  clusters that relied on the old default must either migrate keyspace data
  into the new path (see "Upgrade Notes" in `roles/cassandra/README.md`) or
  pin `cassandra_data_directory: /var/lib/cassandra`.
  ([#96](https://github.com/axonops/axonops-ansible-collection/pull/96))

### Fixed

- **alert_route module**: typo `type: srt` corrected to `type: str` in DOCUMENTATION block, fixing Galaxy importer parse failure.
- **cassandra role**: added a `[cassandra311]` yum repo stanza so `cassandra_install_format: pkg` works with `cassandra_version` 3.11.x on RedHat-family hosts (previously only 4.1.x/5.0.x had a repo, causing `No package cassandra-3.11.17-1 available.`). Override via `cassandra_redhat_repository_url_311x`. See `roles/cassandra/README.md` for details. ([#124](https://github.com/axonops/axonops-ansible-collection/issues/124))
- **cassandra role**: added the missing `gpgkey=` directive to all three RedHat yum repo stanzas (`cassandra311`, `cassandra41`, `cassandra50`). Without it, `repo_gpgcheck=1` failed signature verification on the repo metadata even though the GPG key was already imported into the RPM keyring, causing dnf to silently drop the repo and report the package as unavailable instead of surfacing the real GPG error. This was a pre-existing bug affecting all RedHat pkg installs (4.1.x/5.0.x too), not just 3.11.x. ([#124](https://github.com/axonops/axonops-ansible-collection/issues/124))
- **cassandra role**: fixed `ansible.builtin.rpm_key` crashing with `'utf-8' codec can't decode byte 0xe9 ... invalid continuation byte` when importing the Apache Cassandra GPG keys on RedHat-family hosts (ansible-core >= 2.18). Apache's `KEYS` file has one contributor's comment in Latin-1 instead of UTF-8, and `rpm_key` strict-decodes the whole file as text regardless of whether it's given a URL or a local path. The role now imports via `rpm --import` directly, which handles the raw bytes without decoding. ([#124](https://github.com/axonops/axonops-ansible-collection/issues/124))
- **cassandra role**: fixed `rpm --import` failing with `key 1 not an armored public key` on newer rpm (4.19+, e.g. Rocky/RHEL 10), and dnf's own `gpgkey=` handling failing with `Parsing armored OpenPGP packet(s) failed` for the same reason — Apache's `KEYS` file mixes ASCII-armored key blocks with plain-text fingerprint listings, which older rpm tolerated but newer rpm rejects outright. The role now extracts only the `BEGIN/END PGP PUBLIC KEY BLOCK` sections into a persistent local file (`/etc/pki/rpm-gpg/RPM-GPG-KEY-apache-cassandra`), which all three repo stanzas' `gpgkey=` now point at instead of the remote URL; that file's presence also serves as the idempotency marker for the import block. ([#124](https://github.com/axonops/axonops-ansible-collection/issues/124))

### Added

- **cassandra role**: cqlsh now works on hosts whose system Python is >= 3.12
  (Ubuntu 24.04, Debian 13), where the bundled cqlsh aborts on removed stdlib
  modules. The role provisions an isolated Python virtual environment with the
  maintained standalone `cqlsh` package and installs a wrapper at
  `/usr/local/bin/cqlsh` that launches it, shadowing the broken distribution
  `cqlsh` on `PATH` so the plain command works (configurable via
  `cassandra_cqlsh_wrapper_path`). New variables:
  `cassandra_cqlsh_venv_enabled`, `cassandra_cqlsh_venv_path`,
  `cassandra_cqlsh_python`, `cassandra_cqlsh_venv_packages`,
  `cassandra_cqlsh_wrapper_path` (see the cassandra role README for defaults).
  ([#116](https://github.com/axonops/axonops-ansible-collection/issues/116))

- **kafka role**: added `README.md` with full variable reference, quick start, and usage examples; fixes Galaxy publish failure caused by missing role readme.

- **cassandra**: preflight data-directory migration guard. The role now fails
  fast when `cassandra_data_directory` contains no `system` keyspace directory
  while its parent does — the signature of data still laid out with the
  pre-0.6.0 default — instead of rewriting `cassandra.yaml` and restarting
  Cassandra against an empty directory (which would bring the node up empty
  with a new host ID). Controlled by `cassandra_data_directory_check`
  (default `true`).
- **cassandra**: Apache Cassandra 3.11 support. The role now installs and
  configures Cassandra 3.11.x via tar, using a dedicated `templates/3.11.x/`
  set (legacy `cassandra.yaml` schema with `*_in_ms` / `*_in_mb` keys, single
  `jvm.options` file, no `auto_optimise_*` / `commitlog_sync_group_window`
  keys). The `java` role automatically picks Java 8 when `cassandra_version`
  starts with `3.11`. New molecule scenario `cassandra-3.11` and example
  playbook `examples/cassandra-3.11.yml`.
  ([#108](https://github.com/axonops/axonops-ansible-collection/issues/108))
- **preflight**: Amazon Linux added to the supported-OS allowlist
  (`Ubuntu, Debian, CentOS, RedHat, Rocky, Amazon`). All other roles
  already branch on `ansible_os_family`, which Amazon Linux reports
  as `RedHat`, so no further changes were required.
- **cassandra**: jemalloc install on Amazon Linux. The
  `epel-release` package is not available in the Amazon Linux
  repositories (`No package epel-release available.`); skip that
  task on Amazon Linux and install `jemalloc` directly from the
  distribution's own repos (where it is shipped by default on
  Amazon Linux 2023 and via `amazon-linux-extras` on AL2).

### Fixed

- **cassandra**: the role no longer auto-starts the node on first install
  when `cassandra_start_on_install: false`. The `Start cassandra` task's
  `state` expression had an `{% else %}started` fall-through, so on a fresh
  host — where `cassandra.service` is absent from `ansible_facts.services`
  or `inactive` — it started the node regardless of the flag. The service
  is now left untouched (`omit`) unless start is explicitly requested or the
  node is already running.
  ([#111](https://github.com/axonops/axonops-ansible-collection/issues/111))

- **cassandra**: `cassandra_jemalloc_enabled` default used Jinja
  statement syntax (`{% true if ... %}`) instead of an expression,
  causing `Encountered unknown tag 'true'` whenever the variable was
  evaluated (e.g. by the jemalloc install task's `when:`). Now an
  expression: `{{ ansible_facts['os_family'] == 'Debian' }}`.

- **cassandra 3.11 cassandra.yaml**: unit-aware conversion of friendly
  defaults to legacy `_in_ms` / `_in_kb` / `_in_mb` /
  `_megabits_per_sec` keys. The shared role defaults carry units
  (`"2s"`, `"30m"`, `"10MiB"`, `"24MiB/s"`); the previous 3.11 vars
  file stripped non-digits with `regex_replace`, so `"2s"` rendered as
  `write_request_timeout_in_ms: 2` (= 2 ms), `"30m"` as
  `roles_validity_in_ms: 30`, etc. This silently broke timeouts and
  triggered `Back-pressure window size must be >= 10` at boot because
  the back-pressure window derives from `write_request_timeout_in_ms`.
  The 3.11 vars file now multiplies each value by the unit's base
  count (`s=1000`, `m=60000`, `MiB=1`, `MiB/s -> *8` for the
  megabits-per-sec stream throughput vars) so user overrides in
  either form land on the correct integer 3.11 expects.

- **cassandra 3.11 cassandra.yaml**: stop seeding
  `cassandra_native_transport_port_ssl` with `9142` in the 3.11 vars
  file. Cassandra 3.11 refuses to start when the key is set unless
  `client_encryption_options.enabled: true` (`Encryption must be
  enabled in client_encryption_options for native_transport_port_ssl`).
  The variable is now undefined by default and must be opted into
  alongside client encryption.

- **cassandra 3.11 cassandra.yaml**: socket buffer + index summary keys no
  longer emit empty values that crash Cassandra at boot
  (`Can not set int field … to null value` /
  `internode_send_buff_size_in_bytes:`). The 3.11 vars file used to seed
  `cassandra_{rpc,internode}_{send,recv}_buff_size_in_bytes` and
  `cassandra_index_summary_capacity_in_mb` with `""`; the template's
  `is defined` guard then evaluated true and rendered the key with no
  value. The vars are now left undefined and the template guards also
  reject empty strings, so Cassandra falls back to its JVM defaults
  (or `net.ipv4.tcp_{r,w}mem` for the socket buffers). Also fixed two
  mismatched-variable bugs carried over from the reference template:
  `internode_recv_buff_size_in_bytes` was guarded by
  `cassandra_rpc_recv_buff_size_in_bytes`, and `broadcast_address` was
  guarded by `cassandra_memtable_broadcast_address`.

- **cassandra 3.11 cassandra.yaml**: `key_cache_save_period`,
  `row_cache_save_period`, and `counter_cache_save_period` are now
  rendered as integer seconds. The shared role defaults are duration
  strings (`"4h"` / `"0s"` / `"2h"`) accepted by 4.1.x / 5.0.x but
  rejected by 3.11 (`Cannot create property=key_cache_save_period …
  For input string: "4h"`). The 3.11 vars file converts the friendly
  defaults — and any user override in the same form — to seconds
  before the template renders them.

- **cassandra 3.11 jvm.options**: render `-XX:ParallelGCThreads` and
  `-XX:ConcGCThreads` only when set to a value `> 0`. Java 8's G1GC rejects
  `0` for these (`The flag -XX:+UseG1GC can not be combined with
  -XX:ParallelGCThreads=0`) and refuses to start. When unset (or `0`), the
  lines are emitted as comments so the JVM auto-picks based on core count.

- **cassandra**: `cassandra_use_password_files` no longer breaks Cassandra
  startup. The `keystore_password_file:` / `truststore_password_file:` keys it
  emitted were introduced in Apache Cassandra 6.0 (CASSANDRA-13428) and are
  not recognised by 3.11.x, 4.1.x, or 5.0.x — Cassandra rejected them with
  `Invalid yaml. Please remove properties [...]` and refused to boot. The
  feature now defaults to `false` and is force-disabled with a warning if
  enabled, falling back to inline `keystore_password:` / `truststore_password:`.
  ([#102](https://github.com/axonops/axonops-ansible-collection/issues/102))

- **cassandra**: `cassandra.yaml` template and the new password-file task have
  always read `cassandra_ssl_keystore_pass`, but the defaults file only
  declared `cassandra_ssl_internode_keystore_pass` — so the documented default
  had no effect on the rendered config. Both names are now declared:
  `cassandra_ssl_internode_keystore_pass` (legacy) holds the value;
  `cassandra_ssl_keystore_pass` defaults to it via Jinja indirection. Existing
  playbooks setting either variable continue to work without changes.
  ([#99](https://github.com/axonops/axonops-ansible-collection/issues/99))
- **cassandra 4.1.x template**: `server_encryption_options` now emits a
  `keystore_password:` (or `keystore_password_file:`) entry. The previous
  4.1.x template left the key commented out, so JKS internode TLS could not
  load the keystore. ([#99](https://github.com/axonops/axonops-ansible-collection/issues/99))
