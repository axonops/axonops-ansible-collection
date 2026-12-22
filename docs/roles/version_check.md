# Version Check Role

## Overview

The `version_check` role compares installed and pinned AxonOps versions with the latest releases. It reads them from the public AxonOps version service, the same service behind the "upgrade available" hints in the AxonOps dashboard, and applies the same rules. A play and the dashboard therefore agree.

The `agent`, `server` and `dash` roles include this role before their package install task. The `kafka` role installs the agent through the `agent` role, so its Java agent is checked too. The role also runs on its own, as a read-only report.

The check never stops an install unless `axonops_version_check_fail_on_outdated` is `true`. A failed or slow request prints one message and the play goes on.

## Requirements

- The check host (`localhost` by default) needs Python and HTTPS access to the version service, directly or through a proxy.
- On Debian and Ubuntu, the installed versions come from `package_facts`, which needs `python3-apt` on the managed host. Without it the pinned versions are still compared.

## Role Variables

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `axonops_version_check_enabled` | bool | `true` | `false` makes no request and shows no hints |
| `axonops_version_check_url` | str | `https://version.axonops.cloud/api/public/versions` | The version service, or an internal mirror that serves the same JSON object |
| `axonops_version_check_host` | str | `localhost` | The host the request runs from. It needs Python and access to the URL |
| `axonops_version_check_fail_on_outdated` | bool | `false` | `true` fails on a pinned version older than the latest release, before any package changes. It never fails when the service could not be checked |

Set these in inventory or play variables, so every role that runs the check sees them.

`playbooks/check_versions.yml` also reads `axonops_version_check_hosts` (default `all`), the hosts to report on.

## Turning the check off

```yaml
axonops_version_check_enabled: false
```

No request is made and the `agent`, `server` and `dash` roles print nothing. The report playbook prints one line, `The latest version check is turned off (axonops_version_check_enabled is false).`, and no package lines. The roles also tag the check `version_check`, so `--skip-tags version_check` skips it for one run.

## The request

- A bare `GET` to `axonops_version_check_url`. No query string, body, cookies or `Authorization` header, and nothing about the hosts or the organisation. The User-Agent is the generic `ansible-httpget`.
- TLS certificates are always validated. The `http_proxy`, `https_proxy` and `no_proxy` environment variables of the check host are honoured.
- At most 5 seconds in total, DNS included. At most 1 MB of the answer is read.
- At most one request per run for each URL and check host. With `serial`, later batches reuse the first result. Later plays in the same `ansible-playbook` run reuse it too. Nothing is kept for the next run.
- The request runs from the check host with `become: false`.

The service answers with one JSON object of component to latest version:

```json
{"axon-agent":"2.0.36","axon-dash":"2.1.0","axon-server":"2.1.0","cassandra-agent":"1.1.2","kafka-agent":"1.1.0"}
```

A timeout, a DNS, connection or TLS error, a status other than 200, an answer that is not JSON, or JSON that is not an object prints this once and gives no hints:

```text
Could not check the latest AxonOps versions at <url>: <reason>. No version hints are shown.
```

Only string values are used, trimmed. A missing key means that component is unknown.

## Comparison rules

- Only the leading `x.y.z` counts. A leading `v` is dropped and anything after the third number is ignored (`-1`, `.el9`, `-beta+abc`).
- A version without a leading `x.y.z` is unknown and gives no hint.
- Each part is compared as a number, so `2.0.10` is newer than `2.0.9`.
- A hint needs a newer latest release. An older one gives no hint.
- An installed or pinned `0.0.0` or `1.0.0` marks a development build and never gives a hint. `1.0.0` is also a real past release of some Java agents (for example `axon-cassandra4.1-agent` and `axon-kafka3-agent`); those never get a hint at `1.0.0` either, as in the dashboard.
- The pinned version is compared when set, otherwise the installed one.

## Packages and service keys

| Package | Service key |
|---------|-------------|
| `axon-server` | `axon-server` |
| `axon-dash` | `axon-dash` |
| `axon-agent` | `axon-agent` |
| `axon-cassandra3.11-agent`, `axon-cassandra4.0-agent`, `axon-cassandra4.0-agent-jdk8`, `axon-cassandra4.1-agent`, `axon-cassandra4.1-agent-jdk8`, `axon-cassandra5.0-agent-jdk11`, `axon-cassandra5.0-agent-jdk17` | `cassandra-agent` |
| `axon-kafka3-agent`, `axon-kafka4-agent` | `kafka-agent` |

Every other package gets no hint and reports `unknown`. That covers `axon-cassandra3.0-agent`, `axon-cassandra2.2-agent` and `axon-kafka2-agent`, whose releases stopped at 1.0.x, the DSE Java agents (`axon-dse*`), `axon-reporting` and `cqlai`. A new Java agent package gets no hint until it is added to the list.

## Messages during an install

Pinned versions are `axon_server_version` when it is not `latest`, and `axon_dash_version`, `axon_agent_version` and `axon_java_agent_version` when they are not empty.

A pinned version older than the latest release:

```text
WARNING: axon-agent 2.0.30 is pinned (axon_agent_version), but the latest release is 2.0.36.
```

With `axonops_version_check_fail_on_outdated: true` the play fails instead, before any package changes:

```text
WARNING: axon-agent 2.0.30 is pinned (axon_agent_version), but the latest release is 2.0.36. Set axonops_version_check_fail_on_outdated: false to allow it.
```

A package that is not pinned gives no warning. After the install it prints:

```text
axon-agent 2.0.36 installed (latest release: 2.0.36).
```

## Report

```bash
ansible-playbook -i inventory axonops.axonops.check_versions
```

The playbook changes nothing and never fails, also with `axonops_version_check_fail_on_outdated: true`. It reads `package_facts`, finds the AxonOps packages on each host (`axon-server`, `axon-dash`, `axon-agent` and Java agents named `axon-cassandra*`, `axon-kafka*` or `axon-dse*`) and prints one line for each:

```text
axon-agent 2.0.30, latest 2.0.36: upgrade available
axon-cassandra5.0-agent-jdk17 1.1.2, latest 1.1.2: up to date
axon-dse6.7-agent 1.0.4, latest unknown: unknown
```

A host with no AxonOps package prints nothing.

## Results

Each host gets two facts. Later tasks and playbooks can read them, for example to gate CI:

```yaml
axonops_latest_versions:
  checked: true
  reason: ""
  url: https://version.axonops.cloud/api/public/versions
  versions: {axon-agent: "2.0.36", axon-dash: "2.1.0", axon-server: "2.1.0", cassandra-agent: "1.1.2", kafka-agent: "1.1.0"}

axonops_version_check_results:
  axon-agent:
    package: axon-agent
    key: axon-agent
    variable: axon_agent_version
    installed: "2.0.30"
    pinned: "2.0.30"
    latest: "2.0.36"
    upgrade_available: true
    status: upgrade_available
```

`installed` is empty when the package is not installed. `pinned` is empty when the package is not pinned. `latest` is empty when it is unknown. Results from several roles on one host add up. With the check off, `axonops_version_check_results` is not changed.

## Entry points

| `tasks_from` | Purpose |
|--------------|---------|
| `axonops` | Before an install: compare `version_check_packages`, warn and, when asked, fail |
| `axonops_installed` | After an install: refresh the results and print the installed version of each unpinned package |
| `axonops_report` | Report every installed AxonOps package. `main` does the same |
| `fetch_axonops` | Only fetch the latest versions |

`axonops` and `axonops_installed` take `version_check_packages`, a list of `{package, pinned, variable}`. An entry with an empty package is skipped:

```yaml
- name: Check the agent versions
  ansible.builtin.include_role:
    name: axonops.axonops.version_check
    tasks_from: axonops
  vars:
    version_check_packages:
      - {package: axon-agent, pinned: "{{ axon_agent_version }}", variable: axon_agent_version}
      - {package: "{{ axon_java_agent }}", pinned: "{{ axon_java_agent_version }}", variable: axon_java_agent_version}
```

The `axonops.axonops.latest_versions` module does the request and the `axonops.axonops.axonops_version_results` filter does the comparison, for playbooks that need them directly.

## Limits

- With `strategy: free` the hosts do not wait for the request. Hosts that reach the comparison before the first host has fetched report `unknown`.
- The check host must be `localhost` or a host in the inventory. A check host that cannot run the request counts as "could not check".
- `meta: clear_facts` drops the kept result, so the next check makes a new request.
- On ansible-core 2.12 and 2.13 the request can carry an `Authorization` header from `~/.netrc` on the check host, if that file has an entry for the service host. ansible-core 2.14 and later turn netrc off for this request.
- The service lists only the latest release of each component. A hint does not say whether the newer release is a major upgrade.

## Dependencies

None

## License

Apache 2.0

## Author

AxonOps Limited
