"""A diff shows that a secret changed, but not its value."""
from ansible_collections.axonops.axonops.plugins.module_utils.axonops_utils import diff_without_secrets


def test_changed_secret_is_marked():
    before = {"name": "n", "opsgenie_key": "old"}
    after = {"name": "n", "opsgenie_key": "new"}
    assert diff_without_secrets(before, after) == {
        "before": {"name": "n", "opsgenie_key": "********"},
        "after": {"name": "n", "opsgenie_key": "******** (changed)"},
    }
    assert before["opsgenie_key"] == "old" and after["opsgenie_key"] == "new"


def test_same_secret_has_no_mark():
    assert diff_without_secrets({"opsgenie_key": "same"}, {"opsgenie_key": "same"}) == {
        "before": {"opsgenie_key": "********"}, "after": {"opsgenie_key": "********"}}


def test_missing_and_empty_secrets_stay_visible():
    assert diff_without_secrets({"present": False}, {"opsgenie_key": ""}) == {
        "before": {"present": False}, "after": {"opsgenie_key": ""}}


def test_new_secret_is_marked():
    assert diff_without_secrets({}, {"opsgenie_key": "new"})["after"] == {"opsgenie_key": "******** (changed)"}
