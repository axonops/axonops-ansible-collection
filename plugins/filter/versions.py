# -*- coding: utf-8 -*-
# Copyright: AxonOps Limited
# Apache License 2.0 (see LICENSE)
"""Filters that compare AxonOps package versions with the latest releases."""
from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
  name: axonops_version_results
  short_description: Compare AxonOps package versions with the latest releases
  description:
    - Builds one entry per package from the answer of the M(axonops.axonops.latest_versions) module.
    - Each entry has C(package), C(key), C(variable), C(installed), C(pinned), C(latest),
      C(upgrade_available) and C(status) (C(upgrade_available), C(up_to_date) or C(unknown)).
    - The pinned version is compared when set, otherwise the installed one.
    - Only the leading x.y.z counts. A development build (0.0.0 or 1.0.0) is never reported as behind.
    - A latest version that does not look like a version (for example with spaces, newlines or template markup)
      is dropped, so that package is unknown.
    - The file also holds C(version_core), which returns the leading x.y.z of a version string, or an empty string,
      C(axonops_pinned_warning), which returns the warning line for one entry,
      and C(axonops_safe_url), which returns the URL, or C(the configured URL) for a URL the check refuses.
    - It also holds C(apache_version_result), which compares an Apache Cassandra or Kafka version with the
      C(releases) of the M(axonops.axonops.apache_releases) module. Its arguments are the component, the pinned
      version, the installed version and the release lines of that component. It returns C(component), C(installed),
      C(pinned), C(line), C(latest_in_line), C(upgrade_available), C(newer_line) and C(newer_line_latest).
  options:
    _input:
      description:
        - A list of C({package, pinned, variable}), or of package names (not pinned).
        - Entries with an empty package are skipped.
      type: list
      elements: raw
      required: true
    versions:
      description: The C(versions) returned by M(axonops.axonops.latest_versions).
      type: dict
      required: true
    installed_packages:
      description: C(ansible_facts.packages) from M(ansible.builtin.package_facts), or an empty dict.
      type: dict
      required: true
    previous:
      description:
        - Earlier results. When a package is in them, its C(pinned) and C(variable) are taken from there.
        - Used after an install, because a role may rewrite its version variable.
      type: dict
      required: false
  author: AxonOps Limited
"""

EXAMPLES = r"""
- name: Compare the pinned agent version
  ansible.builtin.set_fact:
    results: >-
      {{ [{'package': 'axon-agent', 'pinned': axon_agent_version, 'variable': 'axon_agent_version'}]
         | axonops.axonops.axonops_version_results(latest.versions, ansible_facts.packages | default({})) }}
"""

RETURN = r"""
  _value:
    description: A dict of package name to its entry.
    type: dict
"""

from ansible_collections.axonops.axonops.plugins.module_utils.versions import (
    apache_hint,
    format_version,
    is_version_value,
    parse_version,
    safe_url,
    service_key,
    version_status,
)


def _text(value):
    if value is None:
        return ""
    return str(value).strip()


def _installed_version(entries):
    """Return the highest version string among the package_facts entries of a package."""
    found = [_text(entry.get("version")) for entry in entries or [] if isinstance(entry, dict)]
    found = [version for version in found if version]
    if not found:
        return ""
    return max(found, key=lambda version: parse_version(version) or (-1, -1, -1))


def axonops_version_results(packages, versions, installed_packages, previous=None):
    """Return {package: entry} for each requested package with a name."""
    versions = versions or {}
    installed_packages = installed_packages or {}
    previous = previous or {}
    results = {}
    for item in packages or []:
        if not isinstance(item, dict):
            item = {"package": item}
        name = _text(item.get("package"))
        if not name:
            continue
        if isinstance(previous.get(name), dict):
            item = previous[name]
        key = service_key(name)
        latest = _text(versions.get(key)) if key else ""
        if not is_version_value(latest):
            latest = ""
        installed = _installed_version(installed_packages.get(name))
        pinned = _text(item.get("pinned"))
        status = version_status(pinned or installed, latest)
        results[name] = {
            "package": name,
            "key": key,
            "variable": _text(item.get("variable")),
            "installed": installed,
            "pinned": pinned,
            "latest": latest,
            "upgrade_available": status == "upgrade_available",
            "status": status,
        }
    return results


def version_core(value):
    """Return the leading x.y.z of a version string, or "" when it has none."""
    return format_version(parse_version(value))


def axonops_pinned_warning(entry):
    """Return the warning line for a pinned version older than the latest release."""
    return "WARNING: %s %s is pinned (%s), but the latest release is %s." % (
        entry["package"], entry["pinned"], entry["variable"], entry["latest"])


def apache_version_result(component, pinned, installed, project_lines):
    """Return the Apache check entry for one component (cassandra or kafka).

    The pinned version is compared when set, otherwise the installed one.
    project_lines is the component's entry of the apache_releases module result.
    """
    entry = {"component": _text(component), "installed": _text(installed), "pinned": _text(pinned)}
    entry.update(apache_hint(entry["pinned"] or entry["installed"], project_lines))
    return entry


class FilterModule(object):
    def filters(self):
        return {
            "apache_version_result": apache_version_result,
            "axonops_version_results": axonops_version_results,
            "axonops_pinned_warning": axonops_pinned_warning,
            "version_core": version_core,
            "axonops_safe_url": safe_url,
        }
