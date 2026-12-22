# -*- coding: utf-8 -*-
# Copyright: AxonOps Limited
# Apache License 2.0 (see LICENSE)
"""Version parsing, comparison and fetching for the latest version checks.

The rules match the "upgrade available" hints of the AxonOps dashboard.
This file runs on the control node and, with delegate_to, on managed hosts:
keep it to Python 3.6 syntax.
"""
from __future__ import absolute_import, division, print_function

__metaclass__ = type

import inspect
import json
import re
import socket
import threading

from ansible.module_utils.six import string_types
from ansible.module_utils.six.moves.urllib.error import HTTPError, URLError
from ansible.module_utils.urls import open_url

AXONOPS_VERSIONS_URL = "https://version.axonops.cloud/api/public/versions"
# The whole request, DNS included, gets this many seconds.
TIMEOUT = 5
AXONOPS_MAX_BYTES = 1024 * 1024
# The generic ansible-core default, set on purpose: nothing about the user or the hosts.
USER_AGENT = "ansible-httpget"

# Development builds carry these versions and never give a hint, as in the dashboard.
DEV_BUILDS = ((0, 0, 0), (1, 0, 0))

# Packages that follow the single version line of a service key. A package that
# is not listed gets no hint: 3.0, 2.2 and Kafka 2 agents stopped at 1.0.x.
CASSANDRA_AGENT_PACKAGES = (
    "axon-cassandra3.11-agent",
    "axon-cassandra4.0-agent",
    "axon-cassandra4.0-agent-jdk8",
    "axon-cassandra4.1-agent",
    "axon-cassandra4.1-agent-jdk8",
    "axon-cassandra5.0-agent-jdk11",
    "axon-cassandra5.0-agent-jdk17",
)
KAFKA_AGENT_PACKAGES = (
    "axon-kafka3-agent",
    "axon-kafka4-agent",
)
SERVICE_KEYS = {
    "axon-server": "axon-server",
    "axon-dash": "axon-dash",
    "axon-agent": "axon-agent",
}
SERVICE_KEYS.update((name, "cassandra-agent") for name in CASSANDRA_AGENT_PACKAGES)
SERVICE_KEYS.update((name, "kafka-agent") for name in KAFKA_AGENT_PACKAGES)

_VERSION = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")


def parse_version(value):
    """Return the leading x.y.z of a version string as a tuple of ints, or None.

    An optional leading "v" is dropped and anything after the third number is
    ignored, so "2.0.36-1", "v2.0.36" and "2.0.36-1.el9" all give (2, 0, 36).
    """
    if not isinstance(value, string_types):
        return None
    match = _VERSION.match(value.strip())
    if match is None:
        return None
    return tuple(int(part) for part in match.groups())


def format_version(parsed):
    """Return "x.y.z" for a parsed version, or "" for None."""
    if parsed is None:
        return ""
    return "%d.%d.%d" % parsed


def version_status(current, latest, dev_rule=True):
    """Return "upgrade_available", "up_to_date" or "unknown" for two version strings.

    It is unknown when either has no leading x.y.z, and, with dev_rule, when the
    current version is a development build (0.0.0 or 1.0.0).
    """
    current_parsed = parse_version(current)
    latest_parsed = parse_version(latest)
    if current_parsed is None or latest_parsed is None:
        return "unknown"
    if dev_rule and current_parsed in DEV_BUILDS:
        return "unknown"
    if latest_parsed > current_parsed:
        return "upgrade_available"
    return "up_to_date"


def upgrade_available(current, latest, dev_rule=True):
    """Return True when latest is newer than current, False when not, None when unknown.

    A development build never gives a hint, so it returns False, not None.
    """
    status = version_status(current, latest, dev_rule=False)
    if status == "unknown":
        return None
    if dev_rule and parse_version(current) in DEV_BUILDS:
        return False
    return status == "upgrade_available"


def service_key(package):
    """Return the version service key for a package name, or "" for no hint."""
    return SERVICE_KEYS.get(package or "", "")


def clean_versions(data):
    """Keep the string values of the service answer, trimmed. Other types are ignored."""
    if not isinstance(data, dict):
        return {}
    return dict((key, value.strip()) for key, value in data.items()
                if isinstance(key, string_types) and isinstance(value, string_types))


def _size_text(max_bytes):
    if max_bytes % (1024 * 1024) == 0:
        return "%d MB" % (max_bytes // (1024 * 1024))
    return "%d bytes" % max_bytes


def _timeout_text(timeout):
    return "no answer within %d seconds" % timeout


def _request(url, max_bytes, timeout, outcome):
    kwargs = dict(method="GET", timeout=timeout, validate_certs=True, http_agent=USER_AGENT,
                  follow_redirects="urllib2")
    # ansible-core 2.14 and later: do not add an Authorization header from ~/.netrc.
    if "use_netrc" in inspect.signature(open_url).parameters:
        kwargs["use_netrc"] = False
    response = None
    try:
        response = open_url(url, **kwargs)
        length = response.headers.get("Content-Length")
        if length is not None and length.isdigit() and int(length) > max_bytes:
            outcome["reason"] = "response is larger than %s" % _size_text(max_bytes)
            return
        body = response.read(max_bytes + 1)
    except HTTPError as error:
        outcome["reason"] = "HTTP %d" % error.code
        return
    except URLError as error:
        reason = getattr(error, "reason", error)
        if isinstance(reason, (socket.timeout, TimeoutError)):
            outcome["reason"] = _timeout_text(timeout)
        else:
            outcome["reason"] = str(reason)
        return
    except (socket.timeout, TimeoutError):
        outcome["reason"] = _timeout_text(timeout)
        return
    except Exception as error:  # pylint: disable=broad-except
        outcome["reason"] = str(error) or error.__class__.__name__
        return
    finally:
        if response is not None:
            response.close()
    if len(body) > max_bytes:
        outcome["reason"] = "response is larger than %s" % _size_text(max_bytes)
        return
    try:
        data = json.loads(body.decode("utf-8"))
    except ValueError:
        outcome["reason"] = "response is not JSON"
        return
    if not isinstance(data, dict):
        outcome["reason"] = "response is not a JSON object"
        return
    outcome["data"] = data


def fetch_json(url, max_bytes, timeout=TIMEOUT):
    """GET url and return (object, "") or (None, short reason).

    A bare request: no query, body, cookies or credentials, a generic User-Agent,
    certificates validated and the proxy environment variables honoured. The
    request runs in a thread so that DNS and a slow server count towards the limit.
    """
    outcome = {"data": None, "reason": _timeout_text(timeout)}
    worker = threading.Thread(target=_request, args=(url, max_bytes, timeout, outcome))
    worker.daemon = True
    worker.start()
    worker.join(timeout)
    if worker.is_alive():
        return None, _timeout_text(timeout)
    if outcome["data"] is None:
        return None, outcome["reason"]
    return outcome["data"], ""
