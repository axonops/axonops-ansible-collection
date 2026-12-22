# openldap

Optional. Installs an OpenLDAP (`slapd`) directory with users and groups, for people who want to log in to AxonOps with LDAP and have no directory yet. With an existing LDAP server or Active Directory, only the [server](../../docs/roles/server.md#ldap-configuration) role is needed.

OpenLDAP is a community directory server. It is not part of AxonOps.

Full documentation: [docs/roles/openldap.md](../../docs/roles/openldap.md).

## Quick start

```yaml
- name: Local LDAP directory
  hosts: ldap
  become: true
  vars:
    # vault_* variables come from an ansible-vault encrypted vars file,
    # e.g. group_vars/ldap/vault.yml (run with --ask-vault-pass).
    openldap_admin_password: "{{ vault_openldap_admin_password }}"
    openldap_users:
      - uid: alice
        password: "{{ vault_alice_password }}"
        groups: [axonops_admin]
  roles:
    - axonops.axonops.openldap
```

[openldap.yml](../../examples/openldap.yml) is a full playbook. It prints the values for [axon-server-ldap.yml](../../examples/axon-server-ldap.yml), which connects AxonOps Server.

## Requirements

- `community.general` collection
- systemd on the target host
- Rocky Linux / RHEL 9 or 10 (packages from EPEL), Ubuntu 22.04 / 24.04 / 26.04, Debian 12 / 13

## Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `openldap_admin_password` | *(required)* | Admin (root DN) password. No default. |
| `openldap_base_dn` | `dc=axonops,dc=local` | Directory suffix. Must start with `dc=`. |
| `openldap_organization` | `AxonOps` | `o` attribute of the base entry. |
| `openldap_admin_dn` | `cn=admin,{{ openldap_base_dn }}` | Root DN. |
| `openldap_users_ou` | `ou=People` | Users OU. |
| `openldap_groups_ou` | `ou=Groups` | Groups OU. |
| `openldap_groups` | `axonops_super`, `axonops_admin`, `axonops_readonly`, `axonops_backup` | List of `{name, description, axon_role}`. `axon_role` is the axon-server `rolesMapping` key: `superUserRole`, `adminRole`, `readOnlyRole` or `backupAdminRole`. See [full docs](../../docs/roles/openldap.md#directory). |
| `openldap_users` | `[]` | Users: `{uid, password, cn, sn, mail, groups}`. |
| `openldap_bind_user`, `openldap_bind_password` | unset | Account that axon-server uses to look up people. It can only search. Set both. |
| `openldap_services_ou` | `ou=Services` | OU of the bind account. |
| `openldap_enable_memberof` | `true` | Load the `memberof` and `refint` overlays. |
| `openldap_listen_ldap` | `true` | Listen on `openldap_ldap_port` (389). |
| `openldap_listen_ldaps` | `false` | Listen on `openldap_ldaps_port` (636). Needs TLS. |
| `openldap_tls_mode` | `disabled` | `disabled`, `generate` or `custom`. |
| `openldap_tls_remote_src` | `false` | Read the three files below from the directory server instead of the control node (`custom` only). |
| `openldap_tls_cert` | `""` | Path to the PEM certificate (`custom` only). |
| `openldap_tls_key` | `""` | Path to the PEM private key (`custom` only). |
| `openldap_tls_ca` | `""` | Path to the PEM CA bundle (`custom`, optional). |
| `openldap_tls_generate_days` | `825` | Validity of the `generate` certificate, in days. |
| `openldap_tls_common_name` | host FQDN | Certificate CN for `generate`. |
| `openldap_tls_extra_sans` | `[]` | Extra subjectAltNames for `generate`. |
| `openldap_tls_protocol_min` | `"3.3"` | Minimum TLS version (`3.3` = TLS 1.2, `3.4` = TLS 1.3). |
| `openldap_install_epel` | `true` | Install `epel-release` on the RHEL family. |
| `openldap_start_on_install` | `true` | Start `slapd`. Configuration and seeding need it. |
| `openldap_start_on_boot` | `true` | Enable `slapd` at boot. |
| `openldap_data_dir` | `/var/lib/ldap` | MDB database directory. |
| `openldap_db_max_size` | `1073741824` | MDB map size in bytes (1 GiB). |
| `openldap_log_level` | `stats` | `olcLogLevel`. |
| `openldap_axon_server_host` | `openldap_tls_common_name` | Host name in the published axon-server setting. |
| `openldap_axon_server_insecure_skip_verify` | `true` for `generate` | `insecureSkipVerify` in the published setting. |

## Security

With `openldap_tls_mode: disabled`, passwords cross the network in cleartext. Use `generate` or `custom` TLS for anything beyond local testing. Anonymous clients can read only the root DSE and schema.

## Testing

```sh
cd roles/openldap
MOLECULE_DISTRO=rockylinux9 molecule test -s default   # also: tls, no-password
```

## License

Apache-2.0

## Contact

Maintained by [AxonOps](https://axonops.com). Support at [axonops.com/contact](https://axonops.com/contact).
