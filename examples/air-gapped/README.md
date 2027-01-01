<p align="center">
  <a href="https://axonops.com">
    <img src="https://digitalis-marketplace-assets.s3.us-east-1.amazonaws.com/AxonopsDigitalMaster_AxonopsFullLogoBlue.jpg" alt="AxonOps" width="300">
  </a>
</p>

# Air-Gapped AxonOps Server

Deploy a single-host AxonOps Server stack on a RHEL-family, Debian or Ubuntu host that has no internet access.

All AxonOps packages and third-party downloads are gathered into a **bundle** on a connected machine. The playbook then installs from that bundle. The target only needs your internal OS package mirror.

| Component | Version in this example | Comes from |
|-----------|-------------------------|------------|
| AxonOps Server | 2.1.0 | bundle (local yum or apt repository) |
| AxonOps Dashboard + reporting | 2.1.0 / 1.0.6 | bundle |
| AxonOps Agent + Cassandra 5.0 Java agent | 2.0.36 / 1.1.3 | bundle |
| cqlai | 0.4.4 | bundle |
| Apache Cassandra (metrics store) | 5.0.9 | bundle (tarball) |
| OpenSearch (search backend) | 3.8.0 | bundle (tarball) |
| OpenLDAP (optional, off by default) | distro | internal mirror (EPEL on RHEL) |
| Java 17 | Zulu 17 or distro OpenJDK 17 | bundle on EL10, Debian 13+ and Ubuntu; internal mirror on EL8/9 and Debian 12 |

Tested on Rocky Linux 10, CentOS Stream 10 and Debian 13 with outbound traffic blocked.

## Quick Start

```bash
# 1. On a machine with internet access: download and verify the bundle
./fetch-bundle.sh --os el        # RHEL family (~1.4 GB)
./fetch-bundle.sh --os debian    # Debian/Ubuntu (~1.4 GB)

# 2. Copy this directory, bundle included, to the control node in the air-gapped network.
#    On the control node, check that the copy is intact:
(cd bundle && sha256sum -c SHA256SUMS)

# 3. Set the host in ./inventory, then deploy
export AXON_SERVER_LICENSE_KEY='<your license key>'
export OPENSEARCH_ADMIN_PASSWORD
ansible-playbook -i inventory axon-server.yml
```

The dashboard listens on `http://<host>:3000`. It has no login yet, so everyone who can reach this port can use it. Limit access to the port until login is set up.

### Login

To log in with an existing LDAP server or Active Directory:

1. In `axon-server.yml`, set `axon_server_ldap_enabled: true` and change the values in `ldap_directory`.
2. Make the target host trust the certificate authority of the directory. On RHEL, copy it to `/etc/pki/ca-trust/source/anchors/` and run `update-ca-trust`. On Debian and Ubuntu, copy it to `/usr/local/share/ca-certificates/` with the extension `.crt` and run `update-ca-certificates`. If axon-server is already running, restart it.
3. Export `LDAP_BIND_PASSWORD`, the password of the account in `bindDN`, and run the playbook again.

If there is no directory yet, set both `axon_server_ldap_enabled: true` and `install_openldap: true`. The playbook then installs OpenLDAP with four sample users (`superuser`, `admin`, `readonly` and `backup`) and connects AxonOps Server to it. Export these passwords first:

```bash
export OPENLDAP_ADMIN_PASSWORD LDAP_SUPERUSER_PASSWORD LDAP_ADMIN_USER_PASSWORD \
  LDAP_READONLY_PASSWORD LDAP_BACKUP_PASSWORD LDAP_BIND_PASSWORD
```

## Files

| File | Purpose |
|------|---------|
| [`axon-server.yml`](axon-server.yml) | The playbook. It installs the whole stack from the bundle |
| [`vars/RedHat.yml`](vars/RedHat.yml), [`vars/Debian.yml`](vars/Debian.yml) | OS family settings, loaded by the playbook |
| [`fetch-bundle.sh`](fetch-bundle.sh) | Run on a connected machine. Downloads every artifact, checks it against the publisher's checksum and signature and writes `SHA256SUMS` |
| [`keys/`](keys) | The Search Guard public key, read by `fetch-bundle.sh`. See [The Search Guard Key](#the-search-guard-key) |
| [`simulate-airgap.sh`](simulate-airgap.sh) | Testing only. Blocks outbound traffic on a disposable host so you can prove the install works offline |
| [`inventory`](inventory) | Sample inventory with one `axonops_server` host |

## Requirements

**Target host**

- x86_64, running one of:
  - RHEL, Rocky, AlmaLinux, Oracle Linux or CentOS Stream 8, 9 or 10
  - Debian 12 or 13
  - Ubuntu
- An internal mirror of the OS repositories: BaseOS, AppStream and EPEL on RHEL, or the distribution archive on Debian/Ubuntu. The roles still install OS packages such as `unzip`, `tar`, `gnupg`, `fuse`, the OpenLDAP server and `python3-ldap`.
- At least 4 GB of RAM; 8 GB is recommended. With 4 GB, lower the heaps as shown in [Small hosts](#small-hosts).

**Control node**

- Ansible with the `axonops.axonops`, `community.general`, `ansible.posix` and `community.crypto` collections. If the control node is also air-gapped, download the collections where you have internet access and install them from the tarballs:

  ```bash
  # connected machine
  ansible-galaxy collection download -p collections/ \
    axonops.axonops community.general ansible.posix community.crypto
  # air-gapped control node
  ansible-galaxy collection install -r collections/requirements.yml
  ```

- On macOS control nodes, check the bundle with `shasum -a 256 -c SHA256SUMS` instead of `sha256sum -c`.

**Bundle machine**

- `bash`, `curl`, `python3` and `sha256sum`, `sha512sum` or `shasum`. Linux and macOS both work.
- `gpgv` or `gpg` from GnuPG. The script uses `gpgv` when it is installed and falls back to `gpg`. It runs both with an empty temporary home directory, so settings in `~/.gnupg`, such as `use-keyboxd`, have no effect. Debian and Ubuntu ship `gpgv`. On RHEL, install `gnupg2`. On macOS, install `gnupg` with Homebrew.
- Without `gpgv` or `gpg`, the script stops. `--skip-signatures` checks the checksums only and prints a warning at the start and at the end. It also skips the key checks. The signatures and keys are still saved in the bundle, so they can be checked later. See [Re-check Signatures Offline](#re-check-signatures-offline).

## Examples

### Use different versions

The versions passed to `fetch-bundle.sh` and the playbook variables must match, because the playbook finds files by version:

```bash
./fetch-bundle.sh --os debian --opensearch-version 3.9.0 --dash-version 2.1.0
ansible-playbook -i inventory axon-server.yml -e opensearch_version=3.9.0 -e offline_dash_version=2.1.0
```

Run `./fetch-bundle.sh --help` for every option. If a version does not exist in the AxonOps repository, the script stops with an error.

### One bundle for a mixed estate

`--os all` downloads both the RPMs and the debs into one bundle (~1.8 GB). The playbook picks the right half for each host.

```bash
./fetch-bundle.sh --os all
```

### Rehearse on a disposable test host

`simulate-airgap.sh` turns a throwaway host into an air-gapped one. It adds an nftables table that rejects all outbound traffic except:

- DNS
- replies on established connections, such as your SSH session
- the package mirrors you allow

Inbound traffic is untouched. The table is not saved, so a reboot removes it.

```bash
# Debian/Ubuntu: allow every mirror in the apt sources and cut egress
ssh root@test-host 'bash -s -- --apt-sources' < simulate-airgap.sh

# RHEL family: install EPEL first, then pin each repository to the mirror dnf uses now
ssh root@test-host 'dnf -y install epel-release'
ssh root@test-host 'bash -s -- --dnf-repos' < simulate-airgap.sh

# Any other host: allow your own mirror
ssh root@test-host 'bash -s -- --allow mirror.example.internal' < simulate-airgap.sh

# Deploy, then restore network access
ansible-playbook -i inventory axon-server.yml
ssh root@test-host 'bash -s -- --undo' < simulate-airgap.sh
```

Do not run `simulate-airgap.sh` on production hosts.

### Install from the bundle on a host that can reach the internet

The playbook stops if the target can reach `packages.axonops.com`, because such a run does not prove that an offline install works. To use the bundle anyway, for example to pin exact versions:

```bash
ansible-playbook -i inventory axon-server.yml -e offline_assert_no_internet=false
```

### Small hosts

The roles default to a 1 GB heap each for Cassandra and OpenSearch. On a 4 GB host, OpenSearch is killed by the OOM killer while the stack starts:

```bash
ansible-playbook -i inventory axon-server.yml -e cassandra_max_heap_size=768M -e opensearch_heap_size=512m
```

## How It Works

Each role gets its packages in a different way. This is how the playbook keeps each one off the internet.

### AxonOps packages

| Role | RHEL family ([`vars/RedHat.yml`](vars/RedHat.yml)) | Debian/Ubuntu ([`vars/Debian.yml`](vars/Debian.yml)) |
|------|----------------------------------------------------|------------------------------------------------------|
| `server` | The role has no option to install from a file. `bundle/repo` holds the real yum metadata and only the packages needed. It is used as a `file://` repository through `axonops_redhat_repository` | `bundle/apt` holds the real apt metadata, still signed by AxonOps, and only the packages needed. It is used as a `file:` repository through `axonops_debian_repository` |
| `agent` | Offline path: `has_internet_access: false` plus `axon_java_agent_force_offline_install: true`. The agent installs only when both are set | The offline path only handles `.rpm` files. The role installs with apt from the local repository, set through `axonops_debian_repository` |
| `dash` | Offline path: `axon_dash_download_path` and `axon_reporting_download_path` | apt from the local repository. The role would install `axon-dash-<version>`, which apt cannot resolve, so `axon_dash_version` is empty and an apt pin selects `offline_dash_version` |

Each OS family needs one more workaround:

- **RHEL:** the AxonOps RPMs are not GPG-signed. The online install works because the repository files set `gpgcheck=0`. The offline paths of the `agent` and `dash` roles install local RPM files without `disable_gpg_check`, so `dnf` rejects them. The playbook sets `disable_gpg_check: true` through `module_defaults` on those two roles only. This also applies to the OS packages those roles install. `fetch-bundle.sh` checks every RPM against the checksum in the signed AxonOps repository metadata. See [What the Bundle Script Verifies](#what-the-bundle-script-verifies).
- **Debian/Ubuntu:** the `agent`, `server` and `dash` roles always download the AxonOps signing key with `get_url`. Even when the file is already there, `get_url` makes a conditional request unless it has a checksum. The playbook copies the key from the bundle to the path the roles use. It then sets that key's checksum through `module_defaults` on those three roles, so `get_url` keeps the file and makes no request.

### Third-party components

| Role | Online source | Offline approach |
|------|---------------|------------------|
| `cassandra` | `downloads.apache.org`, cqlai from GitHub, cqlsh virtualenv from PyPI | The tarball and its `.sha512` are copied to the host and `cassandra_download_url: file://...` points at the tarball. `cassandra_cqlai_binary` points at the cqlai package in the bundle. `cassandra_cqlsh_venv_enabled: false`. `cassandra_jemalloc_source: os` (the default) installs jemalloc from the OS mirror (EPEL on RHEL) |
| `opensearch` | `artifacts.opensearch.org`, tlstool from Maven Central | The tarball and its `.sha512` are copied to the host. `opensearch_download_url: file://...` and `opensearch_tlstool_local_archive` point at the copies |
| `java` | OS repositories, or Zulu from Azul | The role always adds Azul's online repository on EL10, on Debian 13+ and on Ubuntu, so there the playbook skips it and installs the bundled Zulu 17 package. Debian 13 has no OpenJDK 17. EL8/9 and Debian 12 use the distro OpenJDK 17 through the role |
| `openldap` | OS repositories (+ `epel-release` on RHEL) | `openldap_install_epel: false`. EPEL must already be configured on RHEL |

## What the Bundle Script Verifies

`fetch-bundle.sh` checks every download against the checksum and the OpenPGP signature its publisher provides. A signature counts only when GnuPG reports it as valid and the primary key fingerprint of the signer matches the pinned fingerprint. A key that comes from the same server as the file is not trusted on its own. Apache Cassandra is the one exception, as described below.

| Artifact | Checksum | Signature | Key source | Pinned primary key fingerprint |
|----------|----------|-----------|------------|--------------------------------|
| AxonOps yum metadata (`repomd.xml`) | Covered by the signature | `repomd.xml.asc` | `repomd.xml.key` in the repository | `35BAA0B33E9EB396F59CA838C0BA5CE6DC6315A3` |
| AxonOps yum metadata files and RPMs | sha256 from the signed `repomd.xml`, then from `primary.xml.gz` | None, the RPMs are not signed | Chain from the signed `repomd.xml` | As above |
| AxonOps apt metadata (`Release`, `InRelease`) | Covered by the signatures | `Release.gpg`, and `InRelease` is signed inline | `repo-signing-key.gpg` in the repository | `35BAA0B33E9EB396F59CA838C0BA5CE6DC6315A3` |
| AxonOps apt `Packages` indexes and debs | sha256 from the signed `Release`, then from `Packages` | None, apt checks the chain | Chain from the signed `Release` | As above |
| Apache Cassandra tarball | `.sha512` from the Apache server | `.asc` from the Apache server | `KEYS` from the same base URL (`downloads.apache.org` or `archive.apache.org`) | None. Any key in `KEYS` is accepted, and the script logs the signer |
| OpenSearch tarball | `.sha512` from `artifacts.opensearch.org` | `.sig` from `artifacts.opensearch.org` | `https://artifacts.opensearch.org/publickeys/opensearch-release.pgp` | `A8B2D9E04CD51FEF6AA2DB53BA81D99981191457` |
| Search Guard TLS tool | sha256 pinned in the script | `.asc` from Maven Central | [`keys/search-guard-31DD60A4C9762C29D2C85407750268B651EDB2FE.asc`](keys) in this directory | `31DD60A4C9762C29D2C85407750268B651EDB2FE` |
| Zulu 17 JRE | sha256 from the Azul package metadata | `signatures[0].url` in the Azul package metadata | `https://repos.azul.com/azul-repo.key` | `27BC0C8CB3D81623F59BDADCB1998361219BD9C9` |

Notes:

- **Key files hold only the pinned key.** The script stops if a downloaded key file holds any other primary key. The playbook installs the AxonOps apt key on every target, so an extra key there would be trusted on every host. Cassandra `KEYS` is the exception: it holds the keys of all release managers by design.
- **AxonOps RPMs are not signed.** The chain from the signed `repomd.xml` to the sha256 of each RPM still holds.
- **apt reads `InRelease` first.** The script checks that `InRelease` and `Release` list the same package indexes.
- **Cassandra `KEYS` comes from the same server as the tarball.** The signature catches a broken mirror or a corrupt download. It does not protect against a compromise of the Apache server.
- **Expired keys.** A signature from an expired key counts only if it was made before the key expired. The script reads the expiry of the subkey that made the signature from the key file, so an older subkey that expired earlier does not matter. The OpenSearch signing subkey expires on 2027-03-06. Releases signed before that date still pass. If the script stops because a key expired, check the publisher for a new key, or rerun with `--skip-signatures`.
- **Azul metadata is not signed.** The script accepts a Zulu package name only if it matches `zulu17[A-Za-z0-9._-]+.rpm` or `.deb`, and a URL only if it starts with `https://`.
- **https only.** Every download uses https, also after a redirect. curl retries a timeout, an HTTP 429 or a 5xx error 3 times.
- **Failures.** The script stops at the first failed check and names the file. A file enters the bundle only after its checksum and signature checks pass. A file already in the bundle that fails its signature check is deleted. The script writes `SHA256SUMS` only at the end of a complete run.
- **What `SHA256SUMS` lists.** It lists only the files that this run downloaded and checked, or found in the bundle with the right checksum. The script prints a warning that names every other file in the bundle, for example a package from an earlier run with other versions. Use a new output directory for a clean bundle.
- **Mirrors and other keys.** Every download URL and every pin can be overridden with an environment variable: `AXONOPS_YUM`, `AXONOPS_APT`, `AXONOPS_APT_SUITE`, `APACHE_DOWNLOADS`, `APACHE_ARCHIVE`, `OPENSEARCH_DOWNLOADS`, `TLSTOOL_URL`, `TLSTOOL_SHA256`, `AZUL_API`, `AXONOPS_KEY_FINGERPRINT`, `OPENSEARCH_KEY_URL`, `OPENSEARCH_KEY_FINGERPRINT`, `TLSTOOL_KEY_FILE`, `TLSTOOL_KEY_URL`, `TLSTOOL_KEY_FINGERPRINT`, `AZUL_KEY_URL` and `AZUL_KEY_FINGERPRINT`. The defaults are at the top of `fetch-bundle.sh`. A pin must be a fingerprint of 40 upper-case hex digits. The script logs every pin that is set from the environment.

### The Search Guard Key

`keys/search-guard-31DD60A4C9762C29D2C85407750268B651EDB2FE.asc` is the Search Guard public key. It was downloaded from `https://keys.openpgp.org/vks/v1/by-fingerprint/31DD60A4C9762C29D2C85407750268B651EDB2FE` on 2026-12-23. The script ships it because keys.openpgp.org rate-limits shared addresses, such as CI runners, with HTTP 429. The pin still applies to the file.

To refresh the key, download it again and check that the primary key fingerprint is still the pin:

```bash
cd examples/air-gapped
curl -fsSL -o keys/search-guard-31DD60A4C9762C29D2C85407750268B651EDB2FE.asc \
  https://keys.openpgp.org/vks/v1/by-fingerprint/31DD60A4C9762C29D2C85407750268B651EDB2FE
gpg --show-keys --with-colons keys/search-guard-31DD60A4C9762C29D2C85407750268B651EDB2FE.asc | grep -A1 '^pub' | grep '^fpr'
```

To download the key on every run instead, set `TLSTOOL_KEY_URL` to that URL. To use another file, set `TLSTOOL_KEY_FILE`.

## Bundle Layout

```text
bundle/
├── SHA256SUMS                                  checksum of every file, for transfer checks
├── repo/                                       --os el: partial copy of https://packages.axonops.com/yum
│   ├── repodata/                               repomd.xml, repomd.xml.asc, repomd.xml.key, primary/filelists/other.xml.gz
│   └── Packages/                               <sha256>-axon-server-2.1.0-1.x86_64.rpm, ...
├── apt/                                        --os debian: partial copy of https://packages.axonops.com/apt
│   ├── repo-signing-key.gpg                    AxonOps repository key
│   ├── dists/axonops-apt/                      InRelease, Release, Release.gpg, main/binary-{amd64,all}/Packages
│   └── pool/axonops-apt/                       axon-server_2.1.0_amd64_<hash>.deb, ...
├── signatures/                                 third-party signatures and keys
│   ├── apache-cassandra-5.0.9-bin.tar.gz.asc   signature
│   ├── apache-cassandra-KEYS                   Apache Cassandra release keys
│   ├── opensearch-3.8.0-linux-x64.tar.gz.sig   signature
│   ├── opensearch-release.pgp                  OpenSearch release key
│   ├── search-guard-tlstool-1.5.tar.gz.asc     signature
│   ├── search-guard-tlstool-key.asc            Search Guard key
│   ├── zulu17.<build>-...rpm.sig, .deb.sig     signatures; the Azul package metadata (.json) next to them
│   └── azul-repo.key                           Azul key
├── apache-cassandra-5.0.9-bin.tar.gz
├── apache-cassandra-5.0.9-bin.tar.gz.sha512     the roles check the tarballs against these
├── opensearch-3.8.0-linux-x64.tar.gz
├── opensearch-3.8.0-linux-x64.tar.gz.sha512
├── search-guard-tlstool-1.5.tar.gz
├── zulu17.<build>-ca-jre17.<version>-linux.x86_64.rpm   --os el (skip with --no-zulu)
└── zulu17.<build>-ca-jre17.<version>-linux_amd64.deb    --os debian (skip with --no-zulu)
```

## Re-check Signatures Offline

Every signature and key stays in the bundle. Run these commands in `bundle/` to check the signatures again, for example on the control node or after a run with `--skip-signatures`. `gpgv` only reads binary keyrings, so `gpg --dearmor` converts each key first.

```bash
cd bundle
k=$(mktemp -d)

# AxonOps apt and yum metadata
gpg --dearmor < apt/repo-signing-key.gpg > "$k/axonops.gpg"
gpgv --status-fd 1 --keyring "$k/axonops.gpg" apt/dists/axonops-apt/Release.gpg apt/dists/axonops-apt/Release | grep VALIDSIG
gpgv --status-fd 1 --keyring "$k/axonops.gpg" apt/dists/axonops-apt/InRelease | grep VALIDSIG
gpg --dearmor < repo/repodata/repomd.xml.key > "$k/axonops-yum.gpg"
gpgv --status-fd 1 --keyring "$k/axonops-yum.gpg" repo/repodata/repomd.xml.asc repo/repodata/repomd.xml | grep VALIDSIG

# Apache Cassandra
gpg --dearmor < signatures/apache-cassandra-KEYS > "$k/cassandra.gpg"
gpgv --status-fd 1 --keyring "$k/cassandra.gpg" \
  signatures/apache-cassandra-5.0.9-bin.tar.gz.asc apache-cassandra-5.0.9-bin.tar.gz | grep VALIDSIG

# OpenSearch
gpg --dearmor < signatures/opensearch-release.pgp > "$k/opensearch.gpg"
gpgv --status-fd 1 --keyring "$k/opensearch.gpg" \
  signatures/opensearch-3.8.0-linux-x64.tar.gz.sig opensearch-3.8.0-linux-x64.tar.gz | grep VALIDSIG

# Search Guard TLS tool
gpg --dearmor < signatures/search-guard-tlstool-key.asc > "$k/tlstool.gpg"
gpgv --status-fd 1 --keyring "$k/tlstool.gpg" \
  signatures/search-guard-tlstool-1.5.tar.gz.asc search-guard-tlstool-1.5.tar.gz | grep VALIDSIG

# Zulu 17 JRE
gpg --dearmor < signatures/azul-repo.key > "$k/azul.gpg"
for f in zulu17*.rpm zulu17*.deb; do
  [ -f "$f" ] && gpgv --status-fd 1 --keyring "$k/azul.gpg" "signatures/$f.sig" "$f" | grep VALIDSIG
done
```

Each check prints one `VALIDSIG` line. The last field of that line is the primary key fingerprint. Compare it with the pinned fingerprint in [What the Bundle Script Verifies](#what-the-bundle-script-verifies). For Cassandra, the key only has to be in `KEYS`. `gpgv` prints `BAD signature` and exits with a non-zero status when a file does not match its signature. On the target, dnf and apt check the package checksums against the signed metadata.

## Variables

These variables are specific to this example. The usual role variables, such as `opensearch_admin_password` and `openldap_users`, work as described in the documentation of each role.

| Variable | Type | Default | Example |
|----------|------|---------|---------|
| `offline_bundle_dir` | path (control node) | `{{ playbook_dir }}/bundle` | `/srv/axonops-bundle` |
| `offline_target_dir` | path (target) | `/opt/axonops-offline` | `/var/lib/axonops-offline` |
| `offline_assert_no_internet` | bool | `true` | `false` |
| `axon_server_version` | string | `2.1.0` | `2.1.0` |
| `axon_agent_version` | string | `2.0.36` | `2.0.36` |
| `axon_java_agent` | string | `axon-cassandra5.0-agent-jdk17` | `axon-cassandra5.0-agent-jdk17` |
| `axon_java_agent_version` | string | `1.1.3` | `1.1.3` |
| `offline_dash_version` | string | `2.1.0` | `2.1.0` |
| `axon_reporting_version` | string | `1.0.6` | `1.0.6` |
| `cassandra_version` | string | `5.0.9` | `5.0.9` |
| `cassandra_cqlai_version` | string | `0.4.4` | `0.4.4` |
| `opensearch_version` | string | `3.8.0` | `3.9.0` |
| `axon_agent_ntp_server` | string | unset (`pool.ntp.org`) | `ntp.example.internal` |
| `axonops_version_check_enabled` | bool | `false` in this playbook (`true` in the roles) | `true` |
| `axonops_version_check_url` | string | `https://version.axonops.cloud/api/public/versions` | `https://mirror.example.internal/axonops/versions.json` |
| `apache_version_check_enabled` | bool | `false` in this playbook (`true` in the roles) | `true` |
| `apache_version_check_url` | string | `https://projects.apache.org/json/foundation/releases.json` | `https://mirror.example.internal/apache/releases.json` |
| `AXON_SERVER_LICENSE_KEY` | environment variable | none, required | `export AXON_SERVER_LICENSE_KEY=...` |
| `OPENSEARCH_ADMIN_PASSWORD` | environment variable | none, required | `export OPENSEARCH_ADMIN_PASSWORD=...` |
| `ldap_directory` | dict | sample values | see [Login](#login) |
| `LDAP_BIND_PASSWORD` | environment variable | none, required for login | `export LDAP_BIND_PASSWORD=...` |
| `OPENLDAP_ADMIN_PASSWORD` | environment variable | none, required with `install_openldap` | `export OPENLDAP_ADMIN_PASSWORD=...` |
| `LDAP_SUPERUSER_PASSWORD`, `LDAP_ADMIN_USER_PASSWORD`, `LDAP_READONLY_PASSWORD`, `LDAP_BACKUP_PASSWORD` | environment variables | none, required with `install_openldap` | `export LDAP_ADMIN_USER_PASSWORD=...` |

Set the dashboard version with `offline_dash_version`, not `axon_dash_version`. The OS family files derive `axon_dash_version` from it: on Debian it must stay empty, as explained in [How It Works](#how-it-works). The playbook also builds the package paths (`axon_agent_download_path`, `cassandra_cqlai_binary` and the rest) from these versions. You do not need to set them.

The agent, server and dash roles compare the pinned versions with the latest AxonOps releases from the public AxonOps version service. The request runs from the control node. In an air-gapped network it gives up after at most 5 seconds, prints `Could not check the latest AxonOps versions at <url>: <reason>. No version hints are shown.` and the play goes on. This playbook sets `axonops_version_check_enabled: false`, so no request is made. To get the hints from an internal mirror that serves the same JSON object, set `axonops_version_check_enabled: true` and `axonops_version_check_url` to the mirror. See [version_check](../../docs/roles/version_check.md).

The cassandra role also compares `cassandra_version` with the latest Apache Cassandra releases, from the public `releases.json` of the Apache projects. Without access it also gives up after at most 5 seconds, prints `Could not check the latest Apache releases at <url>: <reason>. No Apache version hints are shown.` and the play goes on. This playbook sets `apache_version_check_enabled: false`, so no request is made. To get the hints, host a copy of `releases.json` (the full file, or one trimmed to the `cassandra` and `kafka` keys), then set `apache_version_check_enabled: true` and `apache_version_check_url` to the copy. The `kafka` role runs the same check.

## Verification

At the end of a run, the playbook checks that every AxonOps package is installed at its pinned version. To check by hand:

```bash
systemctl is-active axon-server axon-dash axon-reporting axon-agent cassandra opensearch slapd
rpm -q axon-server axon-agent axon-dash axon-reporting                 # RHEL
dpkg-query -W axon-server axon-agent axon-dash axon-reporting          # Debian/Ubuntu
grep 'Successfully subscribed' /var/log/axonops/axon-agent.log
```

## Troubleshooting

| Symptom | Cause and fix |
|---------|---------------|
| `bad signature on <file>` | The file does not match its signature. The script removed it. Run the script again. If the error persists, do not use the file |
| `<file> is signed by key <id>, which is not in the publisher's key file` | The signing key is missing from the downloaded key file. Check the publisher for a new key file, or set the matching `*_KEY_URL` variable |
| `<file> is signed by <fingerprint>, not by the pinned key <pin>` | The file is signed by a different key. Check with the publisher whether the key changed. To use another key, set the matching `*_KEY_FINGERPRINT` variable, as described in [What the Bundle Script Verifies](#what-the-bundle-script-verifies) |
| `... that key expired on <date>, before the file was signed` | The publisher signed the file with an expired key. Check the publisher for a new key, or rerun with `--skip-signatures` |
| `gpgv or gpg is required to check signatures` | Install GnuPG on the bundle machine, or rerun with `--skip-signatures` |
| `<file> holds keys other than the pinned key <pin>: <fingerprints>` | A downloaded key file holds an extra key. Do not use it. Check with the publisher |
| `download failed: <url>` | curl could not download the URL. An HTTP 429 means the server rate-limits this address: wait and run the script again |
| `this run did not download or check these files` | A warning. The files are left over from an earlier run and are not in `SHA256SUMS`. Remove them, or use a new output directory |
| `Missing from .../bundle: [...]` | The bundle does not match the playbook versions or the OS family. Rerun `fetch-bundle.sh` with the same versions and the right `--os` |
| `... reached packages.axonops.com` | The host is not air-gapped. Block egress, or set `offline_assert_no_internet=false` |
| `Failed to validate GPG signature for axon-...` | RHEL: a role installed a local RPM without the `module_defaults` from this playbook. Keep the `module_defaults` blocks when you copy the roles section |
| `Request failed` on `Download AxonOps apt repository key` | Debian: `get_url` ran without the checksum from `module_defaults`. Keep the `module_defaults` blocks and the pre_tasks that copy the key |
| `securityadmin.sh ... Connection refused` | OpenSearch was killed by the OOM killer (`systemctl status opensearch`). See [Small hosts](#small-hosts) |
| `No route to host` while downloading from Azul or `github.com` | A role variable still points online. Check that the `java` role is skipped where the bundled Zulu is used, and that `cassandra_cqlai_binary` is set |
| NTP warnings in `axon-agent.log` | Set `axon_agent_ntp_server` to an internal NTP server |

## Limitations

- **Tested platforms.** Rocky Linux 10, CentOS Stream 10 and Debian 13 were tested with egress blocked. EL8/9, Debian 12 and Ubuntu follow the same code paths but have not been run.
- **x86_64 only.** The bundle holds amd64 packages and the x64 OpenSearch tarball.
- **Single host.** For a multi-host layout, copy the bundle repository to each AxonOps host and reuse the same variables. See [`../self-hosted-example`](../self-hosted-example) for the inventory groups.
- **Elasticsearch is not covered.** Its role only installs from the Elastic repository.

## Security Notes

- The playbook reads every password from the environment and stops if one is missing. If you move them into an inventory, store them in [Ansible Vault](https://docs.ansible.com/ansible/latest/vault_guide/).
- The `firewalld` stop task is only there so the example works out of the box. Remove it and configure proper firewall rules in production.
- `axon_server_searchdb_tls_skip_verify: true` suits the self-signed OpenSearch certificates on a single host. Use `opensearch_tls_mode: custom` with CA-issued certificates in production.

## Related Documentation

- [AxonOps Server role](../../docs/roles/server.md)
- [OpenSearch role](../../docs/roles/opensearch.md)
- [Role documentation index](../../docs/roles/README.md)

***

This project is maintained by [AxonOps](https://axonops.com). For support, visit [axonops.com/contact](https://axonops.com/contact).
