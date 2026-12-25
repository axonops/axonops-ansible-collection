#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: AxonOps Limited
# Apache License 2.0 (see LICENSE)
from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
---
module: latest_versions
short_description: Get the latest AxonOps release versions
description:
  - Reads the latest release of each AxonOps component from the public AxonOps version service.
  - The request is a bare C(GET). It has no query string, body, cookies or C(Authorization) header,
    and nothing about the hosts or the organisation. The User-Agent is the generic C(ansible-httpget).
  - TLS certificates are always validated. Redirects are not followed. The C(http_proxy), C(https_proxy)
    and C(no_proxy) environment variables are honoured.
  - Only C(https) and C(http) URLs are used. A URL with a user name or password is refused and never shown.
    Any URL that holds C(@) is kept out of the module result.
  - The whole request, DNS included, is limited to 5 seconds. At most 1 MB of the answer is read.
  - A timeout, a DNS, connection or TLS error, a redirect or any status other than 200, an answer that is
    not JSON, or JSON that is not an object sets O(checked) to false with a short O(reason). The module never fails for these.
  - The module never reports a change and changes nothing on the host.
  - Compare versions with the P(axonops.axonops.axonops_version_results#filter) filter.
    The C(axonops.axonops.version_check) role does both and prints the hints.
  - On ansible-core 2.12 and 2.13, C(open_url) can add an C(Authorization) header from C(~/.netrc)
    when that file has an entry for the service host. ansible-core 2.14 and later do not, because the
    module turns netrc off.
author: AxonOps Limited
version_added: "0.9.0"
options:
  url:
    description:
      - The version service URL. Point it at an internal mirror that serves the same JSON object.
      - It must start with C(https://) or C(http://) and must not hold a user name or password.
      - Plain C(http) has no integrity protection. Anyone on the network path can change the answer.
    type: str
    default: https://version.axonops.cloud/api/public/versions
  enabled:
    description:
      - With V(false) no request is made, O(checked) is false and O(versions) is empty.
    type: bool
    default: true
attributes:
  check_mode:
    support: full
    details: The request is read-only, so it also runs in check mode.
  diff_mode:
    support: none
notes:
  - The fetch runs where the task runs. Use C(delegate_to) to run it from a managed host that can reach the service.
  - A managed host that runs the fetch needs Python 3.6 or later.
'''

EXAMPLES = r'''
- name: Get the latest AxonOps versions from the control node
  axonops.axonops.latest_versions:
  delegate_to: localhost
  become: false
  run_once: true
  register: latest

- name: Get them from a managed host, through an internal mirror
  axonops.axonops.latest_versions:
    url: https://mirror.example.com/axonops/versions.json
  delegate_to: jumphost.example.com
  become: false
  run_once: true
  register: latest

- name: Show whether axon-agent 2.0.30 is behind
  ansible.builtin.debug:
    msg: >-
      {{ ([{'package': 'axon-agent', 'pinned': '2.0.30', 'variable': 'axon_agent_version'}]
          | axonops.axonops.axonops_version_results(latest.versions, {}))['axon-agent'].status }}
  when: latest.checked
'''

RETURN = r'''
checked:
  description: Whether the service gave a usable answer.
  returned: always
  type: bool
  sample: true
reason:
  description:
    - Why the service could not be checked. Empty when O(checked) is true.
    - For example C(no answer within 5 seconds), C(HTTP 404), C(HTTP 302), C(response is not JSON),
      C(response is not a JSON object), C(response is larger than 1 MB), or the connection error.
  returned: always
  type: str
  sample: ""
elapsed:
  description:
    - Seconds the fetch took, measured in the module and rounded to 0.01. It is at most a little over 5.
    - V(0) when O(enabled) is false.
  returned: always
  type: float
  sample: 0.18
versions:
  description:
    - The latest version of each component, by service key. Only the keys below are kept, and only
      values that look like a version (such as C(2.0.36) or C(v2.0.36-1)), trimmed. Other values are dropped.
    - The keys are C(axon-server), C(axon-dash), C(axon-agent), C(cassandra-agent) and C(kafka-agent).
      A missing key means that component is unknown.
  returned: always
  type: dict
  sample: {"axon-agent": "2.0.36", "axon-dash": "2.1.0", "axon-server": "2.1.0",
           "cassandra-agent": "1.1.2", "kafka-agent": "1.1.0"}
'''

import time

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.axonops.axonops.plugins.module_utils.versions import (
    AXONOPS_MAX_BYTES,
    AXONOPS_VERSIONS_URL,
    clean_versions,
    fetch_json,
)


def main():
    module = AnsibleModule(
        argument_spec=dict(
            url=dict(type="str", default=AXONOPS_VERSIONS_URL),
            enabled=dict(type="bool", default=True),
        ),
        supports_check_mode=True,
    )
    if "@" in (module.params["url"] or ""):
        # It can hold a user name or password, whatever the scheme: keep it out of
        # the result and of the logged module arguments.
        module.no_log_values.add(module.params["url"])
    if not module.params["enabled"]:
        module.exit_json(changed=False, checked=False, reason="the check is turned off", versions={}, elapsed=0.0)
    started = time.monotonic()
    data, reason = fetch_json(module.params["url"], AXONOPS_MAX_BYTES)
    elapsed = round(time.monotonic() - started, 2)
    if data is None:
        module.exit_json(changed=False, checked=False, reason=reason, versions={}, elapsed=elapsed)
    module.exit_json(changed=False, checked=True, reason="", versions=clean_versions(data), elapsed=elapsed)


if __name__ == "__main__":
    main()
