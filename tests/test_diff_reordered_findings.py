"""Repeated references compare by state rather than their list position."""

import pytest

from rehearse.diff import DiffError, diff_reports


def _report(statuses):
    return {"runbooks": [{
        "id": "restore",
        "title": "Synthetic restore",
        "score": 80,
        "band": "drifting",
        "findings": [
            {"check": "file", "target": "shared.md", "status": status, "message": status}
            for status in statuses
        ],
    }]}


def test_reordered_repeated_reference_is_not_a_regression():
    diff = diff_reports(_report(["fail", "pass"]), _report(["pass", "fail"]))
    assert not diff.regressed
    assert not diff.new_failures
    assert not diff.fixed
    assert not diff.other_changes


def test_reorder_with_actual_new_failure_is_still_reported():
    diff = diff_reports(_report(["fail", "pass", "warn"]), _report(["warn", "fail", "fail"]))
    assert diff.regressed
    assert [(change.before, change.after) for change in diff.new_failures] == [("pass", "fail")]
    assert not diff.fixed


def test_reordered_pass_and_removed_failure_are_not_reclassified():
    diff = diff_reports(_report(["fail", "pass", "warn"]), _report(["warn", "pass"]))
    assert not diff.regressed
    assert [(change.before, change.after) for change in diff.fixed] == [("fail", None)]


@pytest.mark.parametrize("bad_status", [[], {"value": "pass"}, True, 1, None, "FAIL", "unknown", ""])
def test_invalid_status_is_rejected_with_report_context(bad_status):
    with pytest.raises(DiffError, match="After report runbook 1, finding 1: status must be pass, warn, fail or skip"):
        diff_reports(_report(["pass"]), _report([bad_status]))
