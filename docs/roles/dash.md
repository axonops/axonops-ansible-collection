# AxonOps Dashboard Role

## Overview

The `dash` role installs and configures the AxonOps Dashboard (axon-dash), which provides the web-based user interface for monitoring and managing your Cassandra clusters through AxonOps.

## Requirements

- Ansible 2.9 or higher
- Target system running a supported Linux distribution (RHEL, CentOS, Ubuntu, Debian)
- AxonOps Server installed and accessible
- `axon-server` 2.1.0 or later requires `axon-dash` 2.1.0 or later. The role fails when the installed `axon-dash` is older than that and `axon-server` is on the same host, or `axon_server_version` is set.
- Network connectivity between the dashboard and AxonOps Server

## Role Variables

### Basic Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_dash_state` | `present` | State of the dashboard: `present` or `absent` |
| `axon_dash_start_at_boot` | `true` | Enable the dashboard to start at boot |
| `axon_dash_version` | `""` (latest) | Specific version to install, or empty for latest |
| `axon_dash_download_path` | _unset_ | Offline install (`has_internet_access: false`): path on the control node to the `axon-dash` `.rpm`. Requires `axon_dash_version` |

### Network Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_dash_listen_address` | `127.0.0.1` | IP address the dashboard listens on |
| `axon_dash_listen_port` | `3000` | Port the dashboard listens on |
| `axon_dash_server_endpoint` | `http://127.0.0.1:8080` | URL of the AxonOps Server |

### Reporting Service Configuration (Reports v2)

From Reports v2, the `axon-reporting` package replaces the deprecated `axon-dash-pdf` /
`axon-dash-pdf2` packages. It installs the reporting service and the dependencies `axon-dash`
needs to generate reports, and **must run on the same host as `axon-dash`** — so the `dash` role
installs and starts it. The AxonOps Server reaches the reporting service via
`axon_server_reporting_url` in the `server` role.

When upgrading from Reports v1, the role installs `axon-reporting` alongside any existing
`axon-dash-pdf` / `axon-dash-pdf2` packages; it does **not** remove them. Uninstall the old
packages manually once Reports v2 is confirmed working.

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_dash_reporting_enabled` | `true` | Install and run the `axon-reporting` service alongside `axon-dash` |
| `axon_dash_reporting_url` | `http://127.0.0.1:8081` | `AXON_REPORTING_URL`; where `axon-dash` reaches the reporting service. Required for reporting; written as `axon-dash.reporting_url` |
| `axon_reporting_state` | `present` | State of the reporting package: `present`, `latest` or `absent`. `present` and `latest` start the service and enable it at boot when `axon_reporting_start_at_boot` is true. |
| `axon_reporting_version` | `""` (latest) | Specific `axon-reporting` version to install, or empty for latest |
| `axon_reporting_start_at_boot` | `true` | Enable the reporting service to start at boot |
| `axon_reporting_download_path` | _unset_ | Offline install: path on the control node to the `axon-reporting` `.rpm` |

### Nginx Reverse Proxy Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_dash_nginx.enabled` | `false` | Enable Nginx reverse proxy configuration |
| `axon_dash_nginx.hostname` | `{{ ansible_fqdn }}` | Hostname for the Nginx server |
| `axon_dash_nginx.listen` | `{{ ansible_default_ipv4.address }}:443` | Address and port for Nginx to listen on |
| `axon_dash_nginx.ssl_cert` | `/etc/nginx/axon_dash.crt` | Path to SSL certificate |
| `axon_dash_nginx.ssl_key` | `/etc/nginx/axon_dash.key` | Path to SSL private key |
| `axon_dash_nginx.ssl_csr` | `/etc/nginx/axon_dash.csr` | Path to SSL certificate signing request |
| `axon_dash_nginx.ssl_create` | `true` | Automatically create self-signed certificates |
| `axon_dash_nginx.upstream` | `http://localhost:3000` | Upstream backend URL |
| `axon_dash_nginx.ssl_protocols` | `TLSv1.2 TLSv1.3` | Allowed TLS versions |
| `axon_dash_nginx.ssl_ciphers` | - | Cipher list for TLS 1.2 and older |
| `axon_dash_nginx.ssl_ecdh_curve` | - | Curves for the key exchange |
| `axon_dash_nginx.ssl_conf_command` | - | List of OpenSSL settings, for example the TLS 1.3 cipher suites. Needs nginx 1.19.4 or later. Ubuntu 22.04 has 1.18.0 |
| `axon_dash_nginx.redirect` | `false` | Redirect HTTP to HTTPS. nginx then listens on port 80 of the address in `listen`, which must be a port or `address:port` |
| `axon_dash_nginx.hsts` | - | Value of the `Strict-Transport-Security` header. Replaces the header that axon-dash sends |
| `axon_dash_nginx.proxy_headers` | `true` | Send `Host`, `X-Real-IP`, `X-Forwarded-For` and `X-Forwarded-Proto` to the dashboard |

`axon_dash_nginx` is a single dictionary variable: setting it in your inventory or play replaces the whole default, it is not merged. Always set every key you need (`ssl_csr` is required when `ssl_create` is `true`, and `ssl_cert`, `ssl_key`, `listen` and `upstream` are always required). The role installs nginx itself.

The role tests the configuration of all sites and then reloads nginx. If the test fails, the role puts its old file back
and stops, and the running nginx does not change. A new `listen` value restarts nginx. On hosts with SELinux enabled, the role sets `httpd_can_network_connect`, so that nginx can
connect to the dashboard.

### Log Rotation

The dashboard writes its log to `/var/log/axonops`. Version 2.1.0 names the file after the day of the last start, for example `axon-dash_2026-12-20.log`. The role can rotate this log with `logrotate`. This is off by default.

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_dash_logrotate_enabled` | `false` | Install `logrotate` and rotate the dashboard log |
| `axon_dash_logrotate_log_path` | `/var/log/axonops/axon-dash*.log` | Log files to rotate. Wildcards are allowed |
| `axon_dash_logrotate_frequency` | `daily` | `daily`, `weekly` or `monthly` |
| `axon_dash_logrotate_keep` | `14` | Number of rotated files to keep for each log file |
| `axon_dash_logrotate_compress` | `true` | Compress rotated files |
| `axon_dash_logrotate_maxsize` | - | Also rotate earlier when the log is larger than this, for example `100M`. `logrotate` checks the size only when it runs, normally once a day |

```yaml
axon_dash_logrotate_enabled: true
axon_dash_logrotate_keep: 30
```

The role writes `/etc/logrotate.d/axonops-ansible-axon-dash`. The log is copied and then emptied (`copytruncate`), so the dashboard does not restart. Lines written between these two steps can be lost.

If another `logrotate` file already covers the dashboard log, the role stops and names the log. `logrotate` reports this only for log files that exist, so on a new host the next run can be the first to find it.

The number of files to keep applies to each log file. After a restart on a later day the dashboard writes to a new file, and the log of the earlier start and its last rotated copies stay until they are deleted by hand.

With another `axon_dash_logrotate_log_path`, `logrotate` uses the owner and group of that folder.

Set `axon_dash_logrotate_enabled` back to `false` to remove the file. The logs and the `logrotate` package stay.

### Repository Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `axon_agent_public_repository` | `present` | Enable public repository |
| `axon_agent_beta_repository` | `absent` | Enable beta repository |
| `axonops_debian_repository` | `deb https://packages.axonops.com/apt axonops-apt main` | Debian repository as `deb URI SUITE COMPONENT`, without options (e.g. an internal mirror) |
| `axonops_debian_repository_key_url` | `https://packages.axonops.com/apt/repo-signing-key.gpg` | URL of the Debian repository signing key. Hosts that already have the key keep it: if the mirror signs with another key, delete `/tmp/axonops-repo-signing-key.gpg` and `/usr/share/keyrings/axonops-archive-keyring.gpg` on them |
| `has_internet_access` | `true` | Whether the system has internet access |

## Latest version check

Before the package install, the role compares `axon-dash` with the latest release from the public AxonOps version service, through the [version_check](version_check.md) role. The request runs from the control node by default, at most once per run. The request itself gives up after 5 seconds, and the check never stops the install on its own.

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `axonops_version_check_enabled` | bool | `true` | `false` makes no request and shows no hints |
| `axonops_version_check_url` | str | `https://version.axonops.cloud/api/public/versions` | The version service, or an internal mirror that serves the same JSON object |
| `axonops_version_check_host` | str | `localhost` | The host the request runs from. A managed host needs Python 3.6 or later |
| `axonops_version_check_fail_on_outdated` | bool | `false` | `true` fails on a pinned version older than the latest release, before any package changes |

`axon_dash_version` is a pin when it is not empty. A pinned version older than the latest release prints:

```text
WARNING: axon-dash 2.1.0 is pinned (axon_dash_version), but the latest release is 2.1.1.
```

With `axonops_version_check_fail_on_outdated: true` the play fails with the same line, followed by `Set axonops_version_check_fail_on_outdated: false to allow it.` It never fails when the service could not be checked.

A version that is not pinned gives no warning. After the install the role prints:

```text
axon-dash 2.1.1 installed (latest release: 2.1.1).
```

When the service cannot be checked, the play prints `Could not check the latest AxonOps versions at <url>: <reason>. No version hints are shown.` once and goes on.

To turn the check off, set `axonops_version_check_enabled: false`, or skip it for one run with `--skip-tags version_check`. The results are kept in the `axonops_version_check_results` fact. `ansible-playbook axonops.axonops.check_versions` reports the installed versions and installs nothing.

## Dependencies

- AxonOps Server must be installed and running
- (Optional) Nginx if using reverse proxy configuration

## Example Playbooks

### Basic Dashboard Installation (Same Host as Server)

```yaml
- name: Install AxonOps Dashboard
  hosts: axon-server
  become: true

  roles:
    - role: axonops.axonops.dash
```

### Dashboard with Custom Listen Address

```yaml
- name: Install Dashboard Listening on All Interfaces
  hosts: axon-server
  become: true
  vars:
    axon_dash_listen_address: 0.0.0.0
    axon_dash_listen_port: 3000

  roles:
    - role: axonops.axonops.dash
```

### Dashboard with Custom Server Endpoint

```yaml
- name: Install Dashboard with Remote Server
  hosts: dashboard-server
  become: true
  vars:
    axon_dash_server_endpoint: http://axon-server.example.com:8080
    axon_dash_listen_address: 127.0.0.1
    axon_dash_listen_port: 3000

  roles:
    - role: axonops.axonops.dash
```

### Dashboard with Nginx Reverse Proxy

```yaml
- name: Install Dashboard with Nginx SSL Proxy
  hosts: axon-server
  become: true
  vars:
    axon_dash_listen_address: 127.0.0.1
    axon_dash_listen_port: 3000
    axon_dash_nginx:
      enabled: true
      hostname: axonops.example.com
      listen: "{{ ansible_default_ipv4.address }}:443"
      ssl_cert: /etc/nginx/ssl/axonops.crt
      ssl_key: /etc/nginx/ssl/axonops.key
      ssl_csr: /etc/nginx/ssl/axonops.csr
      ssl_create: true
      upstream: http://localhost:3000

  roles:
    - role: axonops.axonops.dash
```

### Complete Server Stack

```yaml
- name: Deploy AxonOps Server and Dashboard
  hosts: axon-server
  become: true
  vars:
    # Server configuration
    axon_server_listen_address: 0.0.0.0
    axon_server_listen_port: 8080

    # Dashboard configuration
    axon_dash_listen_address: 0.0.0.0
    axon_dash_listen_port: 3000
    axon_dash_server_endpoint: http://127.0.0.1:8080

  roles:
    - role: axonops.axonops.elastic
      tags: elastic

    - role: axonops.axonops.cassandra
      tags: cassandra
      when: install_cassandra | default(false)

    - role: axonops.axonops.server
      tags: server

    - role: axonops.axonops.dash
      tags: dash
```

### Dashboard with Specific Version

```yaml
- name: Install Specific Dashboard Version
  hosts: axon-server
  become: true
  vars:
    axon_dash_version: "2.0.4"

  roles:
    - role: axonops.axonops.dash
```

To upgrade an installed dashboard, use the `upgrade_dash` playbook described in [Upgrading Existing Deployments](../upgrading.md#axonops-dashboard).

## Recommended Configuration

### Production Setup with Nginx

For production deployments, it's recommended to use a reverse proxy like Nginx in front of the dashboard:

```yaml
- name: Production Dashboard Setup
  hosts: axon-server
  become: true
  vars:
    # Dashboard listens only on localhost
    axon_dash_listen_address: 127.0.0.1
    axon_dash_listen_port: 3000

    # Nginx provides SSL termination
    axon_dash_nginx:
      enabled: true
      hostname: axonops.company.com
      listen: "0.0.0.0:443"
      ssl_cert: /etc/ssl/certs/axonops.crt
      ssl_key: /etc/ssl/private/axonops.key
      ssl_create: false  # Use real certificates
      upstream: http://localhost:3000

  roles:
    - role: axonops.axonops.dash
```

To allow only TLS 1.3 with a small set of algorithms, add these keys to `axon_dash_nginx`. Browsers and tools without
TLS 1.3 can no longer connect. If another site in the same nginx uses the same address and port, set its TLS versions
too, because nginx can use the settings of the default site. With `redirect`, other sites that listen on port 80 of all
addresses no longer get HTTP requests for the address in `listen`.

```yaml
      ssl_protocols: TLSv1.3
      ssl_ecdh_curve: secp384r1
      ssl_conf_command:
        - Ciphersuites TLS_AES_256_GCM_SHA384
      redirect: true
      hsts: max-age=31536000
```

Use `hsts` only with a certificate that browsers trust. After a browser has received the header, it refuses the
dashboard when the certificate is not valid.

### Renew the Certificate

nginx reads the certificate only when it starts or reloads. After a certificate is renewed outside Ansible, reload nginx:

```bash
sudo nginx -t && sudo systemctl reload nginx
```

## Access the Dashboard

After installation, access the dashboard at:
- Direct access: `http://<server_ip>:3000` (if listening on 0.0.0.0)
- Via Nginx: `https://<hostname>` (if Nginx reverse proxy is configured)

Default credentials are configured during the AxonOps Server setup.

## Tags

The role defines no `dash` tag. Add a tag to the role in the playbook (for example `tags: axonops-dashboard`) to run it selectively. The repository tasks carry the `axon_dash_repo` tag. The latest version check carries the `version_check` tag.

## Notes

- **Reverse Proxy**: It's recommended to set up a reverse proxy (like Nginx) in front of the dashboard for production deployments
- **Firewall**: Ensure the dashboard port (default 3000) is accessible from your network if not using a reverse proxy
- **SSL/TLS**: For production, use proper SSL certificates instead of self-signed certificates
- **Same Host**: The dashboard and server are typically installed on the same host, but can be separated if needed
- **Network Access**: Ensure network connectivity between the dashboard and AxonOps Server

## Additional Resources

For Nginx configuration, consider using a community role like:
- [geerlingguy.nginx](https://github.com/geerlingguy/ansible-role-nginx)

## License

See the main collection LICENSE file.

## Author

AxonOps Limited
