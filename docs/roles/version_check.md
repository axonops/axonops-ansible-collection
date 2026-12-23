# Version Check Role

## Overview

The `version_check` role compares installed and pinned AxonOps versions with the latest releases. It reads them from the public AxonOps version service.

The `agent`, `server` and `dash` roles include this role before their package install task. The `kafka` role installs the agent through the `agent` role, so its Java agent is checked too. The role also runs on its own, as a read-only report.

The check never stops an install unless `axonops_version_check_fail_on_outdated` is `true`. A failed or slow request prints one message and the play goes on.

## Requirements

- The check host (`localhost` by default) needs Python and HTTPS access to the version service, directly or through a proxy. A check host other than the control node needs Python 3.6 or later.
- On Debian and Ubuntu, the installed versions come from `package_facts`, which needs `python3-apt` on the managed host. Without it the pinned versions are still compared.

## Role Variables

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `axonops_version_check_enabled` | bool | `true` | `false` makes no request and shows no hints |
| `axonops_version_check_url` | str | `https://version.axonops.cloud/api/public/versions` | The version service, or an internal mirror that serves the same JSON object. It must start with `https://` or `http://` and must not hold a user name or password |
| `axonops_version_check_host` | str | `localhost` | The host the request runs from: `localhost` or a host in the inventory. It needs Python (3.6 or later on a managed host) and access to the URL |
| `axonops_version_check_fail_on_outdated` | bool | `false` | `true` fails on a pinned version older than the latest release, before the calling role changes any package. It never fails when the service could not be checked |

Set these in inventory or play variables, so every role that runs the check sees them.

`playbooks/check_versions.yml` also reads `axonops_version_check_hosts` (default `all`), the hosts to report on.

## Turning the check off

```yaml
axonops_version_check_enabled: false
```

No request is made and the `agent`, `server` and `dash` roles print nothing. The report playbook prints one line, `The latest version check is turned off (axonops_version_check_enabled is false).`, and no package lines. The roles also tag the check `version_check`, so `--skip-tags version_check` skips it for one run.

## The request

- A bare `GET` to `axonops_version_check_url`. No query string, body, cookies or `Authorization` header, and nothing about the hosts or the organisation. The User-Agent is the generic `ansible-httpget`.
- TLS certificates are always validated. Redirects are not followed: a `3xx` answer counts as "could not check" with the reason `HTTP 301`, `HTTP 302` and so on. The `http_proxy`, `https_proxy` and `no_proxy` environment variables of the check host are honoured.
- Only `https://` and `http://` URLs are used. Plain `http` has no integrity protection: anyone on the network path can change the answer, for example on the way to an internal mirror. Prefer `https` for a mirror too.
- A URL with a user name or password (`https://user:password@host/...`) is refused with the reason `the URL must not hold a user name or password`. No request is made, and messages and results show `the configured URL` in place of the URL. The same applies to any other URL the check refuses.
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

Only the keys `axon-server`, `axon-dash`, `axon-agent`, `cassandra-agent` and `kafka-agent` are used. A value is kept only when it looks like a version: up to three numbers of at most 6 digits, an optional leading `v`, and at most 32 more letters, digits or `.`, `+`, `~`, `-` (for example `2.0.36` or `v2.0.36-1.el9`), after leading and trailing spaces are trimmed. Any other value is dropped, so no newline, terminal escape or template text from the answer reaches a message. A missing or dropped key means that component is unknown.

## Comparison rules

- Only the leading `x.y.z` counts. A leading `v` is dropped and anything after the third number is ignored (`-1`, `.el9`, `-beta+abc`).
- A version without a leading `x.y.z` is unknown and gives no hint.
- Each part is compared as a number, so `2.0.10` is newer than `2.0.9`.
- A hint needs a newer latest release. An older one gives no hint.
- An installed or pinned `0.0.0` or `1.0.0` marks a development build and never gives a hint. This also applies to a Java agent at a real `1.0.0` release.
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

With `axonops_version_check_fail_on_outdated: true` the play fails instead, before the calling role changes any package. The `kafka` role installs Java and Kafka before it runs the `agent` role, so there the failure comes after those changes:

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
  elapsed: 0.18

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

`elapsed` is the time the request took in seconds, measured on the check host, and `0` when no request ran. `installed` is empty when the package is not installed. `pinned` is empty when the package is not pinned. `latest` is empty when it is unknown. Results from several roles on one host add up. With the check off, `axonops_version_check_results` is not changed.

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

- With `strategy: free` the other hosts wait up to 7 seconds for the host that fetches, one second at a time. A host that is still waiting after that reports `unknown`.
- The check host must be `localhost` or a host in the inventory. Any other name gives the reason `axonops_version_check_host <name> is not in the inventory`, with no request. A check host that cannot run the request counts as "could not check".
- `meta: clear_facts` drops the kept result, so the next check makes a new request.
- On ansible-core 2.12 and 2.13 the request can carry an `Authorization` header from `~/.netrc` on the check host, if that file has an entry for the service host. ansible-core 2.14 and later turn netrc off for this request.
- The service lists only the latest release of each component. A hint does not say whether the newer release is a major upgrade.

## Apache Cassandra and Kafka

The role also compares Apache Cassandra and Kafka versions with the newest release of their `major.minor` line. The `cassandra` and `kafka` roles run this check before their install, with `tasks_from: apache`. The data is the public release list of the Apache projects, `releases.json`. This check has its own variables, so it can be switched off or pointed at a mirror apart from the AxonOps check.

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `apache_version_check_enabled` | bool | `true` | `false` makes no request and shows no hints |
| `apache_version_check_url` | str | `https://projects.apache.org/json/foundation/releases.json` | The release list, or a mirror that serves the same JSON object: a full copy, or one trimmed to the `cassandra` and `kafka` keys |
| `apache_version_check_host` | str | `localhost` | The host the request runs from. It needs Python (3.6 or later on a managed host) and access to the URL |
| `apache_version_check_fail_on_outdated` | bool | `false` | `true` fails on a pin behind the latest release of its line, before any download or package change. It never fails when the list could not be read, or for a newer line alone |

`playbooks/check_apache_versions.yml` also reads `apache_version_check_hosts` (default `all`).

### Rules

- Only names that are exactly `Cassandra-x.y.z` or `Kafka-x.y.z` count. Pre-releases, drivers and other artefacts, and names with fewer or more than three numbers are ignored. The dates are not used.
- The line of a version is its first two numbers. A version is behind when the newest release of its line is newer, part by part as numbers.
- The highest line above the version's line is reported as a newer line. It is information only.
- A version with no leading `x.y.z`, or whose line is not in the list, gives no hint. The development build rule of the AxonOps check does not apply.
- The request follows the same rules as the AxonOps check: a bare `GET`, at most 5 seconds, at most one request per run for each URL and check host, `https` and `http` URLs only, no user name or password in the URL, and no redirects. The check host must be `localhost` or a host in the inventory. With `strategy: free` the other hosts wait up to 7 seconds for the host that fetches. A refused URL shows as `the configured URL`. At most 10 MB of the answer is read. One request covers both projects.
- Only release lines `x.y` with a newest release `x.y.z` reach the results, so no newline, terminal escape or template text from the answer reaches a message.

### Messages

```text
WARNING: Apache Cassandra 4.1.10 is pinned (cassandra_version), but the latest 4.1 release is 4.1.12.
INFO: A newer Apache Cassandra release line exists: 5.0 (latest 5.0.9).
Could not check the latest Apache releases at <url>: <reason>. No Apache version hints are shown.
```

With `apache_version_check_fail_on_outdated: true`, the warning ends with `Set apache_version_check_fail_on_outdated: false to allow it.` and the play fails. The could-not-check line is printed once per run.

### Report

```bash
ansible-playbook -i inventory axonops.axonops.check_apache_versions
```

The playbook changes nothing and never fails. It prints one line per component installed on each host:

```text
Apache Cassandra 4.1.10: latest 4.1 release 4.1.12: upgrade available; newer line 5.0 (5.0.9)
Apache Kafka 4.4.0: latest 4.4 release 4.4.0: up to date
```

Cassandra is read from the `cassandra` package, otherwise from the target of the `<cassandra_install_root>/cassandra` symlink (default `/opt`). Kafka is read from the target of the `<kafka_install_root>/kafka` symlink. Folders are never picked by name, so older install folders do not count. A host with neither prints nothing. With the check off, the playbook prints `The latest Apache release check is turned off (apache_version_check_enabled is false).`

### Results

- `apache_latest_releases`: `checked`, `reason`, `url`, `releases`, the newest release of each line per project, and `elapsed`, the seconds the request took (`0` when no request ran), for example `{cassandra: {"4.1": "4.1.12", "5.0": "5.0.9"}, kafka: {"4.4": "4.4.0"}}`.
- `apache_version_check_results`: keyed by component, with `component`, `installed`, `pinned`, `line`, `latest_in_line`, `upgrade_available`, `newer_line` and `newer_line_latest`. With the check off, it is not changed.

### Entry points

| `tasks_from` | Purpose |
|--------------|---------|
| `apache` | Before an install: compare `version_check_pinned` for `version_check_component` (`cassandra` or `kafka`), warn and, when asked, fail |
| `apache_report` | Report the installed Cassandra and Kafka versions |
| `fetch_apache` | Only fetch the latest releases |
| `apache_installed` | Only read the installed versions |

```yaml
- name: Check cassandra_version against the latest Apache release
  ansible.builtin.include_role:
    name: axonops.axonops.version_check
    tasks_from: apache
  vars:
    version_check_component: cassandra
    version_check_pinned: "{{ cassandra_version }}"
```

The `axonops.axonops.apache_releases` module does the request and the `axonops.axonops.apache_version_result` filter does the comparison.

## Dependencies

None

## License

Apache 2.0

## Author

AxonOps Limited
