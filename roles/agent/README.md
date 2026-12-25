# AxonOps Agent Ansible Role

## Configuration

There are a few configuration options you'll need to update to match your environment:

```yaml
# Server name or IP where the AxonOps server is running
# Leave as the default (agents.axonops.cloud) to connect to the SaaS service
axon_agent_server_host: agents.axonops.cloud
# This is used to identify your Organization
axon_agent_customer_name: mycompany
# The default is to use the server hostname, override if needed
axon_agent_host_name: "{{ ansible_hostname }}"
```

The AxonOps agent supports DSE and Apache Cassandra. Select your version below. If you leave it empty the Java agent won't be installed.

```yaml
# Possible options: axon-cassandra3.11-agent, axon-cassandra4.0-agent, axon-cassandra4.1-agent,
#                   axon-cassandra5.0-agent-jdk17, axon-dse5.1-agent, axon-dse6.0-agent,
#                   axon-dse6.7-agent, or ""
axon_java_agent: "axon-cassandra5.0-agent-jdk17"
```

`TLS` needs no client certificate. Set `axon_agent_tls_cafile` if axon-server uses a certificate from a private CA. `mTLS` also needs a client certificate in `axon_agent_tls_certfile` and its key in `axon_agent_tls_keyfile`.

The role does not create or copy these files. They must be on the host where the agent runs before the role runs.

```yaml
# Possible values: disabled, TLS or mTLS
axon_agent_tls_mode: "disabled"
axon_agent_tls_cafile: /path/to/ca.crt
# mTLS only
axon_agent_tls_certfile: /path/to/cert.crt
axon_agent_tls_keyfile: /path/to/cert.key
```

## Latest version check

Before the package install the role compares pinned and installed versions with the latest AxonOps releases.
A pinned version older than the latest release prints a `WARNING:` line. See
[Latest version check](../../docs/roles/agent.md#latest-version-check).

```yaml
axonops_version_check_enabled: true            # false: no request, no hints
axonops_version_check_url: https://version.axonops.cloud/api/public/versions  # or an internal mirror
axonops_version_check_host: localhost          # host the request runs from
axonops_version_check_fail_on_outdated: false  # true: fail on an old pin before the role changes any package
```

## Sudo rule

The role writes `axon_agent_sudoers` to `/etc/sudoers.d/axonops`. The default lets the `axonops` user run `systemctl start`, `restart`, `stop` and `status` for `cassandra` without a password. The content is checked with `visudo -cf` before the file is written: an invalid rule fails the run and the existing file stays as it was. If `/usr/sbin/visudo` is missing (sudo not installed), the file is written as before without a syntax check, and the role prints a message saying so. Set `axon_agent_sudoers: ""` to skip the file.

## Running

```yaml
- hosts: cassandra
  gather_facts: true
  vars:
    axon_agent_customer_name: mycompany
  roles:
    - role: axonops.axonops.agent
      tags: axonops-agent
```
