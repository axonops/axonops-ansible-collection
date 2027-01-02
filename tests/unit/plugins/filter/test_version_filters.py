"""The filters that turn the latest versions into per-package results."""
import pytest

from ansible_collections.axonops.axonops.plugins.filter.versions import FilterModule

FILTERS = FilterModule().filters()
results = FILTERS["axonops_version_results"]
version_core = FILTERS["version_core"]

LATEST = {"axon-agent": "2.0.36", "axon-dash": "2.1.0", "axon-server": "2.1.0",
          "cassandra-agent": "1.1.2", "kafka-agent": "1.1.0"}


def package(name, pinned="", variable="v"):
    return {"package": name, "pinned": pinned, "variable": variable}


def test_entry_shape():
    installed = {"axon-agent": [{"name": "axon-agent", "version": "2.0.30", "release": "1"}]}
    assert results([package("axon-agent", "2.0.30", "axon_agent_version")], LATEST, installed) == {
        "axon-agent": {
            "package": "axon-agent", "key": "axon-agent", "variable": "axon_agent_version",
            "installed": "2.0.30", "pinned": "2.0.30", "latest": "2.0.36",
            "upgrade_available": True, "status": "upgrade_available"}}


def test_pinned_wins_over_installed():
    installed = {"axon-agent": [{"version": "2.0.36"}]}
    entry = results([package("axon-agent", "2.0.30")], LATEST, installed)["axon-agent"]
    assert entry["installed"] == "2.0.36"
    assert entry["upgrade_available"] is True


def test_unpinned_compares_installed():
    installed = {"axon-dash": [{"version": "2.0.9"}]}
    entry = results([package("axon-dash")], LATEST, installed)["axon-dash"]
    assert entry["pinned"] == ""
    assert entry["upgrade_available"] is True


def test_not_installed_and_unpinned_is_unknown():
    entry = results([package("axon-agent")], LATEST, {})["axon-agent"]
    assert entry["installed"] == ""
    assert entry["status"] == "unknown"
    assert entry["upgrade_available"] is False


def test_highest_installed_version_is_used():
    installed = {"axon-agent": [{"version": "2.0.9"}, {"version": "2.0.36"}]}
    assert results([package("axon-agent")], LATEST, installed)["axon-agent"]["installed"] == "2.0.36"


@pytest.mark.parametrize("name, key", [
    ("axon-cassandra5.0-agent-jdk17", "cassandra-agent"),
    ("axon-kafka4-agent", "kafka-agent"),
    ("axon-cassandra3.0-agent", ""),
    ("axon-dse6.7-agent", ""),
])
def test_java_agent_mapping(name, key):
    entry = results([package(name, "1.0.5")], LATEST, {})[name]
    assert entry["key"] == key
    assert entry["latest"] == LATEST.get(key, "")
    assert entry["upgrade_available"] is bool(key)


def test_empty_package_is_skipped():
    assert results([package(""), package("axon-agent")], LATEST, {}).keys() == {"axon-agent"}


def test_pinned_is_trimmed_and_stringified():
    entry = results([package("axon-agent", " 2.0.30 ")], LATEST, {})["axon-agent"]
    assert entry["pinned"] == "2.0.30"
    assert results([package("axon-agent", None)], LATEST, {})["axon-agent"]["pinned"] == ""


def test_unknown_service_answer():
    entry = results([package("axon-agent", "2.0.30")], {}, None)["axon-agent"]
    assert entry["latest"] == ""
    assert entry["status"] == "unknown"


@pytest.mark.parametrize("value, core", [("v2.1.0", "2.1.0"), ("2.0.36-1.el9", "2.0.36"), ("abc", ""), ("", "")])
def test_version_core(value, core):
    assert version_core(value) == core


def test_package_names_are_not_pinned():
    installed = {"axon-dse6.7-agent": [{"version": "1.0.4"}], "axon-agent": [{"version": "2.0.30"}]}
    found = results(["axon-agent", "axon-dse6.7-agent"], LATEST, installed)
    assert found["axon-agent"]["pinned"] == ""
    assert found["axon-agent"]["status"] == "upgrade_available"
    assert found["axon-dse6.7-agent"]["key"] == ""
    assert found["axon-dse6.7-agent"]["status"] == "unknown"


def test_previous_results_keep_the_pin():
    # A role may rewrite its version variable after the install; the earlier pin counts.
    previous = results([package("axon-server", "2.1.0", "axon_server_version")], {"axon-server": "2.1.1"}, {})
    installed = {"axon-server": [{"version": "2.1.0"}]}
    entry = results([package("axon-server", "", "axon_server_version")], {"axon-server": "2.1.1"}, installed,
                    previous)["axon-server"]
    assert entry["pinned"] == "2.1.0"
    assert entry["installed"] == "2.1.0"
    assert entry["upgrade_available"] is True


def test_pinned_warning():
    entry = results([package("axon-agent", "2.0.30", "axon_agent_version")], LATEST, {})["axon-agent"]
    assert FILTERS["axonops_pinned_warning"](entry) == (
        "WARNING: axon-agent 2.0.30 is pinned (axon_agent_version), but the latest release is 2.0.36.")


@pytest.mark.parametrize("latest", ["9.9.9\n\x1b[31mWARNING: fake line\x1b[0m", "{{ lookup('pipe', 'id') }}",
                                    "2.0.36 extra"])
def test_unexpected_latest_value_is_unknown(latest):
    [entry] = results([package("axon-agent", "2.0.30")], {"axon-agent": latest}, {}).values()
    assert entry["latest"] == ""
    assert entry["status"] == "unknown"
    assert entry["upgrade_available"] is False


def test_safe_url_filter():
    assert FILTERS["axonops_safe_url"]("https://mirror.example.com/v") == "https://mirror.example.com/v"
    assert FILTERS["axonops_safe_url"]("https://user:pw@mirror.example.com/v") == "the configured URL"


# Apache Cassandra and Kafka against their release lines.


def apache_result(*args):
    return FILTERS["apache_version_result"](*args)

APACHE_LINES = {"4.0": "4.0.21", "4.1": "4.1.12", "5.0": "5.0.9"}


def test_apache_entry_shape():
    assert apache_result("cassandra", "4.1.10", "4.1.9", APACHE_LINES) == {
        "component": "cassandra", "installed": "4.1.9", "pinned": "4.1.10", "line": "4.1",
        "latest_in_line": "4.1.12", "upgrade_available": True, "newer_line": "5.0", "newer_line_latest": "5.0.9"}


def test_apache_pinned_wins_over_installed():
    entry = apache_result("cassandra", "4.1.12", "4.1.9", APACHE_LINES)
    assert entry["upgrade_available"] is False
    assert entry["line"] == "4.1"


def test_apache_installed_without_pin():
    entry = apache_result("kafka", "", "4.3.1", {"4.3": "4.3.2", "4.4": "4.4.0"})
    assert entry["pinned"] == ""
    assert (entry["line"], entry["latest_in_line"], entry["upgrade_available"]) == ("4.3", "4.3.2", True)
    assert (entry["newer_line"], entry["newer_line_latest"]) == ("4.4", "4.4.0")


@pytest.mark.parametrize("lines", [{}, None])
def test_apache_unknown_lines(lines):
    entry = apache_result("cassandra", "5.0.9", "", lines)
    assert entry["installed"] == ""
    assert (entry["latest_in_line"], entry["upgrade_available"], entry["newer_line"]) == ("", False, "")


def test_apache_values_trimmed_and_stringified():
    entry = apache_result("cassandra", " 5.0.8 ", None, APACHE_LINES)
    assert (entry["pinned"], entry["installed"], entry["upgrade_available"]) == ("5.0.8", "", True)
