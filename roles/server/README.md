# AxonOps Server Ansible Role

Installs and configures the AxonOps server (`axon-server`).

See [docs/roles/server.md](../../docs/roles/server.md) for full variable reference and example playbooks.

## Configuration

```yaml
axon_server_state: present   # present or absent
axon_server_version: "2.1.0"  # version to install, or latest
axon_server_hum: false       # enable human-readable metrics
axon_server_org_name: mycompany  # required
```

### Configuration file permissions

`/etc/axonops/axon-server.yml` holds passwords and the license key. The role writes it with mode `0640`, owner and
group `axonops`, so only root and members of the `axonops` group can read it. The role does not show a diff for this
file.

## Latest version check

Before the package install the role compares pinned and installed versions with the latest AxonOps releases.
A pinned version older than the latest release prints a `WARNING:` line. See
[Latest version check](../../docs/roles/server.md#latest-version-check).

```yaml
axonops_version_check_enabled: true            # false: no request, no hints
axonops_version_check_url: https://version.axonops.cloud/api/public/versions  # or an internal mirror
axonops_version_check_host: localhost          # host the request runs from
axonops_version_check_fail_on_outdated: false  # true: fail on an old pin before any package changes
```

## Example Playbook

```yaml
- hosts: axonops_server
  roles:
    - role: axonops.axonops.server
      vars:
        axon_server_org_name: mycompany
        axon_server_version: "2.1.0"
        axon_server_cql_hosts:
          - localhost:9042
        axon_server_searchdb_hosts:
          - http://127.0.0.1:9200
```

## Reporting service (Reports v2)

From Reports v2, the `axon_dash` config block and `axon_dash_url` option are removed from the
AxonOps Server config. This role only ever templated the scalar `axon_dash_url` (never an
`axon_dash:` block), and now gates it to `axon_server_version < 2.0.39`. For `latest` or `>= 2.0.39`
it instead templates `axon_reporting_url` from `axon_server_reporting_url` (env `AXON_REPORTING_URL`),
telling the server where to reach the reporting service.

```yaml
axon_server_reporting_url: "http://127.0.0.1:8081"  # default; where axon-server reaches axon-reporting
```

The reporting service (`axon-reporting`) is installed and run by the `dash` role, since it must
be co-located with `axon-dash`. Override `axon_server_reporting_url` when `axon-dash` runs on a
different host to `axon-server`. For `axon-server < 2.0.39`, the legacy `axon_dash_url` variable is
still templated when set.

## LDAP Authentication

To enable LDAP, set `axon_server_ldap_enabled: true` and supply `axon_server_ldap_setting`. [axon-server-ldap.yml](../../examples/axon-server-ldap.yml) is a complete playbook.
**Key names are camelCase** — `bindDN` and `bindPassword`, not `bind_dn` / `bind_password`.
When `axon_server_ldap_enabled` is true, `axon_server_ldap_setting.port` is required and must be an integer between 1 and 65535. A numeric string such as `"636"` is converted to an integer when rendered; anything else fails the preflight check.

```yaml
axon_server_ldap_enabled: true
axon_server_ldap_setting:
  host: ldap.example.com
  port: 636
  useSSL: true
  startTLS: false
  insecureSkipVerify: false
  # serverName: ldap.example.com  # optional: override TLS SNI hostname (defaults to host)
  base: "dc=example,dc=com"
  bindDN: "cn=axonops-bind,ou=Services,dc=example,dc=com"
  bindPassword: "{{ vault_ldap_bind_password }}"
  userFilter: "(uid=%s)"  # Active Directory (not tested): (sAMAccountName=%s)
  rolesAttribute: memberOf
  callAttempts: 3
  rolesMapping:
    _global_:
      superUserRole: "cn=axonops_superuser,ou=Groups,dc=example,dc=com"
      adminRole: none
      readOnlyRole: "cn=axonops_readonly,ou=Groups,dc=example,dc=com"
      backupAdminRole: none
```

> **Common mistake**: Using `bind_dn` or `bind_password` (snake_case) will produce invalid
> configuration. The AxonOps server requires `bindDN` and `bindPassword` exactly.

## SAML Authentication

Set `axon_server_saml_enabled: true` and supply `axon_server_saml_setting`. The role can also copy the certificate, key and identity provider metadata from the control node. LDAP and SAML cannot be enabled together. See [SAML Configuration](../../docs/roles/server.md#saml-configuration) for the variables and an example.
