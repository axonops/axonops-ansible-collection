#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: AxonOps Limited
# Apache License 2.0 (see LICENSE)
from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
---
module: apache_releases
short_description: Get the latest Apache Cassandra and Kafka release of each line
description:
  - Reads the public release list of the Apache projects, C(releases.json) on projects.apache.org,
    and returns the newest server release of each C(major.minor) line of Apache Cassandra and Apache Kafka.
  - Only names that are exactly C(Cassandra-x.y.z) or C(Kafka-x.y.z) count. Pre-releases (C(alpha), C(beta), C(rc)),
    other artefacts such as drivers, Analytics or the Sidecar, and names with fewer or more than three numbers are ignored.
    The release dates are not used.
  - The request is a bare C(GET). It has no query string, body, cookies or C(Authorization) header,
    and nothing about the hosts or the organisation. The User-Agent is the generic C(ansible-httpget).
  - TLS certificates are always validated. Redirects are not followed. The C(http_proxy), C(https_proxy)
    and C(no_proxy) environment variables are honoured.
  - Only C(https) and C(http) URLs are used. A URL with a user name or password is refused and never shown.
    Any URL that holds C(@) is kept out of the module result.
  - The whole request, DNS included, is limited to 5 seconds. At most 10 MB of the answer is read.
  - A timeout, a DNS, connection or TLS error, a redirect or any status other than 200, an answer that is
    not JSON, or JSON that is not an object sets RV(checked) to false with a short RV(reason). The module never fails for these.
  - A project that is missing from the answer, or whose value is not an object, gets an empty dict.
  - The module never reports a change and changes nothing on the host. The answer itself is never returned.
  - Compare versions with the P(axonops.axonops.apache_version_result#filter) filter.
    The C(axonops.axonops.version_check) role does both and prints the hints.
author: AxonOps Limited
version_added: "0.9.0"
options:
  url:
    description:
      - The release list URL. Point it at an internal mirror that serves the same JSON object,
        a full copy or one trimmed to the C(cassandra) and C(kafka) keys.
      - It must start with C(https://) or C(http://) and must not hold a user name or password.
      - Plain C(http) has no integrity protection. Anyone on the network path can change the answer.
    type: str
    default: https://projects.apache.org/json/foundation/releases.json
  enabled:
    description:
      - With V(false) no request is made, RV(checked) is false and RV(releases) is empty.
    type: bool
    default: true
  projects:
    description:
      - The projects to return.
    type: list
    elements: str
    choices: [cassandra, kafka]
    default: [cassandra, kafka]
attributes:
  check_mode:
    support: full
    details: The request is read-only, so it also runs in check mode.
  diff_mode:
    support: none
notes:
  - The fetch runs where the task runs. Use C(delegate_to) to run it from a managed host that can reach the URL.
  - The request rules are those of M(axonops.axonops.latest_versions).
  - A managed host that runs the fetch needs Python 3.6 or later.
'''

EXAMPLES = r'''
- name: Get the latest Apache releases from the control node
  axonops.axonops.apache_releases:
  delegate_to: localhost
  become: false
  run_once: true
  register: apache

- name: Get them from a managed host, through an internal mirror
  axonops.axonops.apache_releases:
    url: https://mirror.example.com/apache/releases.json
    projects: [kafka]
  delegate_to: jumphost.example.com
  become: false
  run_once: true
  register: apache

- name: Show whether Cassandra 4.1.10 is behind the latest 4.1 release
  ansible.builtin.debug:
    msg: "{{ ('cassandra' | axonops.axonops.apache_version_result('4.1.10', '', apache.releases.cassandra)).upgrade_available }}"
  when: apache.checked
'''

RETURN = r'''
checked:
  description: Whether the release list gave a usable answer.
  returned: always
  type: bool
  sample: true
reason:
  description:
    - Why the release list could not be checked. Empty when RV(checked) is true.
    - For example C(no answer within 5 seconds), C(HTTP 404), C(response is not JSON),
      C(response is not a JSON object), C(response is larger than 10 MB), C(HTTP 302), or the connection error.
  returned: always
  type: str
  sample: ""
elapsed:
  description:
    - Seconds the fetch took, measured in the module and rounded to 0.01. It is at most a little over 5.
    - V(0) when O(enabled) is false.
  returned: always
  type: float
  sample: 0.42
releases:
  description:
    - For each requested project, the newest server release of each C(major.minor) line.
    - A project that is missing from the answer, or whose value is not an object, has an empty dict.
    - Empty when RV(checked) is false.
  returned: always
  type: dict
  sample: {"cassandra": {"3.11": "3.11.19", "4.0": "4.0.21", "4.1": "4.1.12", "5.0": "5.0.9"},
           "kafka": {"4.1": "4.1.2", "4.2": "4.2.2", "4.3": "4.3.2", "4.4": "4.4.0"}}
'''

import time

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.axonops.axonops.plugins.module_utils.versions import (
    APACHE_MAX_BYTES,
    APACHE_PREFIXES,
    APACHE_RELEASES_URL,
    apache_release_lines,
    fetch_json,
)


def main():
    module = AnsibleModule(
        argument_spec=dict(
            url=dict(type="str", default=APACHE_RELEASES_URL),
            enabled=dict(type="bool", default=True),
            projects=dict(type="list", elements="str", choices=sorted(APACHE_PREFIXES),
                          default=sorted(APACHE_PREFIXES)),
        ),
        supports_check_mode=True,
    )
    if "@" in (module.params["url"] or ""):
        # It can hold a user name or password, whatever the scheme: keep it out of
        # the result and of the logged module arguments.
        module.no_log_values.add(module.params["url"])
    if not module.params["enabled"]:
        module.exit_json(changed=False, checked=False, reason="the check is turned off", releases={}, elapsed=0.0)
    started = time.monotonic()
    data, reason = fetch_json(module.params["url"], APACHE_MAX_BYTES)
    elapsed = round(time.monotonic() - started, 2)
    if data is None:
        module.exit_json(changed=False, checked=False, reason=reason, releases={}, elapsed=elapsed)
    releases = dict((project, apache_release_lines(data.get(project), APACHE_PREFIXES[project]))
                    for project in module.params["projects"])
    module.exit_json(changed=False, checked=True, reason="", releases=releases, elapsed=elapsed)


if __name__ == "__main__":
    main()
