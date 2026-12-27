"""v0.2: report diff, check --baseline, and init."""

from __future__ import annotations

import copy
import json
from datetime import date
from pathlib import Path

import pytest

from rehearse.cli import main
from rehearse.checks import default_checks
from rehearse.checks.base import CheckContext
from rehearse.config import Config
from rehearse.diff import DiffError, diff_reports, load_report, render_diff_markdown, render_diff_text
from rehearse.directory import build_directory
from rehearse.engine import Clock
from rehearse.runbook_load import load_runbook
from rehearse.scaffold import ScaffoldError, render_scaffold, ScaffoldOwner

ROOT = Path(__file__).resolve().parents[1]
DEMO_RUNBOOKS = ROOT / "examples" / "demo" / "runbooks"
DEMO_CONFIG = ROOT / "examples" / "demo" / "rehearse.yaml"


@pytest.fixture(scope="module")
def demo_report(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("demo")
    assert main(["check", str(DEMO_RUNBOOKS), "--config", str(DEMO_CONFIG), "--output", str(out)]) in (0, 1)
    return out / "report.json"


@pytest.mark.parametrize("filename", ["report.json", "diff.md"])
def test_check_preserves_existing_baseline_in_output(demo_report, tmp_path, capsys, filename):
    baseline = tmp_path / filename
    original = demo_report.read_bytes()
    baseline.write_bytes(original)

    assert main([
        "check", str(DEMO_RUNBOOKS), "--config", str(DEMO_CONFIG), "--offline",
        "--baseline", str(baseline), "--output", str(tmp_path),
    ]) == 2

    assert "--baseline must not point to a generated output file" in capsys.readouterr().err
    assert baseline.read_bytes() == original
    assert list(tmp_path.iterdir()) == [baseline]


@pytest.mark.parametrize("alias", ["symlink", "hardlink"])
def test_check_preserves_existing_baseline_in_output_alias(demo_report, tmp_path, capsys, alias):
    baseline = tmp_path / "historical.json"
    original = demo_report.read_bytes()
    baseline.write_bytes(original)
    target = tmp_path / "diff.md"
    if alias == "symlink":
        target.symlink_to(baseline)
    else:
        target.hardlink_to(baseline)
    assert main([
        "check", str(DEMO_RUNBOOKS), "--config", str(DEMO_CONFIG), "--offline",
        "--baseline", str(baseline), "--output", str(tmp_path),
    ]) == 2
    assert "--baseline must not point to a generated output file" in capsys.readouterr().err
    assert baseline.read_bytes() == original
    assert set(tmp_path.iterdir()) == {baseline, target}


def _runbook(report: dict, runbook_id: str) -> dict:
    return next(item for item in report["runbooks"] if item["id"] == runbook_id)


def test_identical_reports_have_no_changes(demo_report):
    data = load_report(demo_report)
    result = diff_reports(data, copy.deepcopy(data))
    assert not result.regressed
    assert not result.new_failures and not result.fixed and not result.other_changes
    assert all(item.delta == 0 for item in result.runbooks)


def test_new_failure_fix_and_band_drop_are_reported(demo_report):
    before = load_report(demo_report)
    after = copy.deepcopy(before)
    healthy = _runbook(after, "linux-disk-incident")
    dns = next(item for item in healthy["findings"] if item["check"] == "dns")
    dns["status"] = "fail"
    dns["message"] = "name does not resolve"
    healthy["score"] = 70.0
    healthy["band"] = "drifting"
    stale = _runbook(after, "restore-finance-share")
    fixed = next(item for item in stale["findings"] if item["status"] == "fail" and item["check"] != "freshness")
    fixed["status"] = "pass"
    result = diff_reports(before, after)
    assert result.regressed
    assert [(item.runbook_id, item.check) for item in result.new_failures] == [("linux-disk-incident", "dns")]
    assert any(item.runbook_id == "restore-finance-share" for item in result.fixed)
    change = next(item for item in result.runbooks if item.runbook_id == "linux-disk-incident")
    assert change.band_dropped and change.delta == -30.0
    markdown = render_diff_markdown(result)
    assert "**Regression**" in markdown and "name does not resolve" in markdown


def test_freshness_is_matched_even_when_the_review_date_changes(demo_report):
    before = load_report(demo_report)
    after = copy.deepcopy(before)
    runbook = _runbook(after, "rebuild-backup-catalog")
    fresh = next(item for item in runbook["findings"] if item["check"] == "freshness")
    fresh["target"] = "2026-10-20"
    fresh["status"] = "pass"
    result = diff_reports(before, after)
    assert [(item.check, item.before, item.after) for item in result.fixed] == [("freshness", "fail", "pass")]
    assert not result.new_failures


def test_added_and_removed_runbooks(demo_report):
    before = load_report(demo_report)
    after = copy.deepcopy(before)
    removed = after["runbooks"].pop(0)
    extra = copy.deepcopy(removed)
    extra["id"] = "brand-new"
    after["runbooks"].append(extra)
    result = diff_reports(before, after)
    assert result.added_runbooks == ["brand-new"]
    assert result.removed_runbooks == [removed["id"]]


def test_diff_cli_formats_and_exit_codes(demo_report, tmp_path, capsys):
    before = load_report(demo_report)
    after = copy.deepcopy(before)
    finding = next(item for item in _runbook(after, "linux-disk-incident")["findings"] if item["check"] == "tcp")
    finding["status"] = "fail"
    regressed = tmp_path / "after.json"
    regressed.write_text(json.dumps(after), encoding="utf-8")
    assert main(["diff", str(demo_report), str(demo_report), "--fail-on-regression"]) == 0
    assert "no regression" in capsys.readouterr().out
    assert main(["diff", str(demo_report), str(regressed)]) == 0
    assert main(["diff", str(demo_report), str(regressed), "--fail-on-regression"]) == 1
    capsys.readouterr()
    assert main(["diff", str(demo_report), str(regressed), "--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["regressed"] is True and data["newFailures"][0]["check"] == "tcp"
    bogus = tmp_path / "bogus.json"
    bogus.write_text('{"tool": "other"}', encoding="utf-8")
    assert main(["diff", str(bogus), str(demo_report)]) == 2
    with pytest.raises(DiffError):
        load_report(tmp_path / "missing.json")


def test_only_failures_hides_score_and_fixed(demo_report, tmp_path, capsys):
    before = load_report(demo_report)
    after = copy.deepcopy(before)
    finding = next(item for item in _runbook(after, "linux-disk-incident")["findings"] if item["check"] == "tcp")
    finding["status"] = "fail"
    finding["message"] = "connection refused"
    regressed = tmp_path / "after.json"
    regressed.write_text(json.dumps(after), encoding="utf-8")
    assert main(["diff", str(demo_report), str(regressed), "--only-failures"]) == 0
    text = capsys.readouterr().out
    assert "Overall" not in text
    assert "Fixed" not in text
    assert "Other changes" not in text
    assert "linux-disk-incident tcp" in text
    assert "connection refused" in text
    assert main(["diff", str(demo_report), str(regressed), "--only-failures", "--fail-on-regression"]) == 1
    capsys.readouterr()
    assert main(["diff", str(demo_report), str(demo_report), "--only-failures", "--fail-on-regression"]) == 0
    assert capsys.readouterr().out == ""
    assert main(["diff", str(demo_report), str(regressed), "--only-failures", "--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["regressed"] is True and data["newFailures"][0]["check"] == "tcp"
    assert main(["diff", str(demo_report), str(regressed), "--only-failures", "--format", "markdown"]) == 0
    assert "## Runbook rehearsal: changes" in capsys.readouterr().out
    assert render_diff_text(diff_reports(before, after), only_failures=True) == (
        "linux-disk-incident tcp log01.ops.harborpine.example:22: pass -> fail (connection refused)\n"
    )
    assert render_diff_text(diff_reports(before, before), only_failures=True) == ""


def test_check_with_baseline_writes_diff_and_gates(demo_report, tmp_path, capsys):
    out = tmp_path / "out"
    code = main([
        "check", str(DEMO_RUNBOOKS), "--config", str(DEMO_CONFIG),
        "--output", str(out), "--baseline", str(demo_report), "--fail-on-regression",
    ])
    assert code == 0
    diff_text = (out / "diff.md").read_text(encoding="utf-8")
    assert diff_text.startswith("## Runbook rehearsal: changes")
    html = (out / "report.html").read_text(encoding="utf-8")
    assert 'id="baseline-comparison"' in html
    assert "Baseline comparison" in html
    assert "Overall" in html
    assert "linux-disk-incident" in html
    assert "No regression." in html
    assert "<pre class=\"diff\">" in html
    md = (out / "report.md").read_text(encoding="utf-8")
    assert "## Baseline comparison" in md
    assert "No regression." in md
    assert "Compared with" in capsys.readouterr().out

    worse = load_report(demo_report)
    healthy = _runbook(worse, "linux-disk-incident")
    dns = next(item for item in healthy["findings"] if item["check"] == "dns")
    dns["status"] = "fail"
    healthy["score"] = 70.0
    healthy["band"] = "drifting"
    fixed_book = _runbook(worse, "restore-finance-share")
    fixed = next(item for item in fixed_book["findings"] if item["status"] == "fail" and item["check"] != "freshness")
    fixed["status"] = "pass"
    worse_path = tmp_path / "worse.json"
    worse_path.write_text(json.dumps(worse), encoding="utf-8")
    out2 = tmp_path / "out2"
    code = main([
        "check", str(DEMO_RUNBOOKS), "--config", str(DEMO_CONFIG),
        "--output", str(out2), "--baseline", str(worse_path), "--fail-on-regression",
    ])
    assert code == 1
    diff2 = (out2 / "diff.md").read_text(encoding="utf-8")
    assert "New failures" in diff2 and "Fixed" in diff2 and "drifting" in diff2 and "maintained" in diff2
    html2 = (out2 / "report.html").read_text(encoding="utf-8")
    assert "New failures" in html2 and "Fixed" in html2 and "drifting → maintained" in html2

    better = load_report(demo_report)
    for runbook in better["runbooks"]:
        for finding in runbook["findings"]:
            finding["status"] = "pass"
        runbook["band"] = "maintained"
    optimistic = tmp_path / "optimistic.json"
    optimistic.write_text(json.dumps(better), encoding="utf-8")
    code = main([
        "check", str(DEMO_RUNBOOKS), "--config", str(DEMO_CONFIG),
        "--baseline", str(optimistic), "--fail-on-regression",
    ])
    assert code == 1
    assert main(["check", str(DEMO_RUNBOOKS), "--config", str(DEMO_CONFIG), "--fail-on-regression"]) == 2


def test_init_writes_a_valid_runbook(tmp_path, capsys):
    target = tmp_path / "runbooks" / "restore-erp.yaml"
    assert main(["init", "restore-erp", "--title", "Restore the ERP database: \"primary\"", "--output", str(target)]) == 0
    runbook = load_runbook(target)
    assert runbook.id == "restore-erp"
    assert runbook.title == 'Restore the ERP database: "primary"'
    assert runbook.execution == "observe-only"
    assert main(["validate", str(target)]) == 0
    assert main(["init", "restore-erp", "--output", str(target)]) == 2
    assert "exists" in capsys.readouterr().err
    assert main(["init", "restore-erp", "--output", str(target), "--force", "--severity", "low"]) == 0
    assert load_runbook(target).review.interval_days == 180


def test_init_scaffold_reports_only_data_placeholders(tmp_path):
    target = tmp_path / "runbook.yaml"
    target.write_text(render_scaffold("sample-runbook", today=date(2026, 10, 21)), encoding="utf-8")
    runbook = load_runbook(target)
    config = Config(mode="offline")
    ctx = CheckContext(config, Clock(date(2026, 10, 21)), None, build_directory(config))

    check = next(item for item in default_checks() if item.name == "placeholders")
    findings = check.run(runbook, ctx)

    assert [item.evidence["field"] for item in findings] == [
        "contacts[0].name",
        "contacts[0].email",
        "contacts[0].phone",
        "owner.email",
    ]

    cleaned = target.read_text(encoding="utf-8")
    cleaned = cleaned.replace("operations@example.org", "owner@service.example")
    cleaned = cleaned.replace("Incident commander (replace)", "Incident commander")
    cleaned = cleaned.replace("commander@example.org", "commander@service.example")
    cleaned = cleaned.replace("+1-555-010-0000", "+1-555-014-0000")
    target.write_text(cleaned, encoding="utf-8")

    clean_findings = check.run(load_runbook(target), ctx)
    assert len(clean_findings) == 1
    assert clean_findings[0].status == "pass"


def test_init_rejects_bad_ids_and_prints_to_stdout(capsys):
    with pytest.raises(ScaffoldError):
        render_scaffold("Bad ID")
    text = render_scaffold("db-restore", today=date(2026, 10, 1))
    assert 'lastReviewed: "2026-10-01"' in text
    assert main(["init", "db-restore", "--output", "-"]) == 0
    assert "id: db-restore" in capsys.readouterr().out


def test_init_from_copies_owner_and_contacts(tmp_path, capsys):
    source = Path("examples/runbook.example.yaml")
    target = tmp_path / "new-runbook.yaml"
    assert main(["init", "new-runbook", "--from", str(source), "--output", str(target)]) == 0
    runbook = load_runbook(target)
    assert runbook.id == "new-runbook"
    assert runbook.owner.name == "Harbor and Pine Operations"
    assert runbook.owner.email == "ops@harborpine.example"
    assert runbook.owner.team == "operations"
    assert len(runbook.contacts) == 1
    assert runbook.contacts[0].name == "Priya Nandakumar"
    assert runbook.contacts[0].role == "Incident commander"
    assert runbook.contacts[0].email == "priya.nandakumar@harborpine.example"
    assert runbook.contacts[0].phone == "+1-555-014-2281"
    assert runbook.contacts[0].escalation_order == 1
    assert main(["validate", str(target)]) == 0


def test_init_from_missing_file_exits_with_error(tmp_path, capsys):
    target = tmp_path / "new-runbook.yaml"
    code = main(["init", "new-runbook", "--from", "/nonexistent/path.yaml", "--output", str(target)])
    assert code == 2
    assert "not found" in capsys.readouterr().err
    assert not target.exists()


def test_init_from_invalid_yaml_exits_with_error(tmp_path, capsys):
    bad = tmp_path / "bad.yaml"
    bad.write_text("invalid: [", encoding="utf-8")
    target = tmp_path / "new-runbook.yaml"
    code = main(["init", "new-runbook", "--from", str(bad), "--output", str(target)])
    assert code == 2
    assert "invalid source runbook" in capsys.readouterr().err
    assert not target.exists()


def test_init_from_preserves_other_scaffold_defaults(tmp_path):
    source = Path("examples/runbook.example.yaml")
    target = tmp_path / "new-runbook.yaml"
    assert main(["init", "new-runbook", "--from", str(source), "--output", str(target)]) == 0
    runbook = load_runbook(target)
    assert runbook.id == "new-runbook"
    assert runbook.title == "New runbook"
    assert runbook.execution == "observe-only"
    assert runbook.service == "new-runbook"
    assert runbook.severity == "high"
    assert runbook.review.interval_days == 90
    assert runbook.review.max_age_days == 180
    assert len(runbook.preconditions) == 1
    assert runbook.preconditions[0].id == "backup-known"
    assert len(runbook.steps) == 2


def test_render_scaffold_with_owner_and_contacts():
    owner = ScaffoldOwner(name="Test Team", email="test@example.org", team="test-team")
    contacts = [
        type("Contact", (), {"name": "Alice", "role": "Lead", "email": "alice@example.org", "phone": "+1-555-010-0001", "escalation_order": 1})(),
        type("Contact", (), {"name": "Bob", "role": "Backup", "email": "bob@example.org", "phone": None, "escalation_order": 2})(),
    ]
    text = render_scaffold(
        "test-id",
        owner=owner,
        contacts=contacts,
        today=date(2026, 1, 15),
    )
    assert "name: Test Team" in text
    assert 'email: "test@example.org"' in text
    assert "team: test-team" in text
    assert "name: Alice" in text
    assert "role: Lead" in text
    assert 'email: "alice@example.org"' in text
    assert 'phone: "+1-555-010-0001"' in text
    assert "escalationOrder: 1" in text
    assert "name: Bob" in text
    assert "phone" not in text.split("name: Bob")[1].split("\n  -")[0]
    assert "escalationOrder: 2" in text

@pytest.mark.parametrize("side", ["before", "after"])
def test_diff_cli_refuses_duplicate_ids_that_hide_results(demo_report, tmp_path, capsys, side):
    report = load_report(demo_report)
    healthy = _runbook(report, "linux-disk-incident")
    worse = copy.deepcopy(healthy)
    next(f for f in worse["findings"] if f["check"] == "tcp")["status"] = "fail"
    # The healthy last entry used to silently overwrite the worse result.
    report["runbooks"].insert(0, worse)
    ambiguous = tmp_path / "ambiguous.json"
    ambiguous.write_text(json.dumps(report), encoding="utf-8")
    before, after = (ambiguous, demo_report) if side == "before" else (demo_report, ambiguous)
    assert main(["diff", str(before), str(after), "--fail-on-regression"]) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert "ambiguous.json" in output.err
    assert "duplicate id (also used by runbook 1)" in output.err


@pytest.mark.parametrize("bad_id", [None, "", "   ", 1, ["restore"]])
def test_diff_rejects_missing_or_invalid_runbook_identity(demo_report, bad_id):
    report = load_report(demo_report)
    after = copy.deepcopy(report)
    if bad_id is None:
        del after["runbooks"][0]["id"]
    else:
        after["runbooks"][0]["id"] = bad_id
    with pytest.raises(DiffError, match="After report runbook 1: id must be a non-empty string"):
        diff_reports(report, after)


def test_check_refuses_ambiguous_baseline_before_checking(demo_report, tmp_path, capsys):
    report = load_report(demo_report)
    report["runbooks"].append(copy.deepcopy(report["runbooks"][0]))
    baseline = tmp_path / "ambiguous.json"
    baseline.write_text(json.dumps(report), encoding="utf-8")
    out = tmp_path / "reports"
    assert main([
        "check", str(tmp_path / "nonexistent"), "--offline", "--baseline", str(baseline),
        "--fail-on-regression", "--output", str(out),
    ]) == 2
    output = capsys.readouterr()
    assert "duplicate id" in output.err
    assert output.out == ""
    assert not out.exists()

@pytest.mark.parametrize("runbook_id", ["123", "0x1", "null", "yes", "2026-12-11"])
def test_init_preserves_id_that_yaml_would_coerce(runbook_id, tmp_path, capsys):
    target = tmp_path / "runbook.yaml"
    assert main(["init", runbook_id, "--output", str(target)]) == 0
    assert load_runbook(target).id == runbook_id
    capsys.readouterr()
    assert main(["init", runbook_id, "--output", "-"]) == 0
    rendered = capsys.readouterr().out
    target.write_text(rendered, encoding="utf-8")
    assert load_runbook(target).id == runbook_id


@pytest.mark.parametrize(("flag", "value", "field"), [
    ("--title", "x", "title"),
    ("--service", "x" * 121, "service"),
])
def test_init_invalid_candidate_never_writes(flag, value, field, tmp_path, capsys):
    existing = tmp_path / "existing.yaml"
    original = b"# existing runbook\r\n"
    existing.write_bytes(original)
    missing = tmp_path / "new-folder" / "new.yaml"
    for target in (str(existing), str(missing), "-"):
        assert main(["init", "restore-demo", flag, value, "--output", target, "--force"]) == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        assert f"$.{field}:" in captured.err
        assert existing.read_bytes() == original
        assert not missing.parent.exists()


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (b"\xff", "report is not valid UTF-8"),
        (None, "report is not a regular file"),
        (
            b'{"tool":"runbookrehearsal","overall":{"score":0,"score":100},"runbooks":[]}',
            "report JSON contains duplicate object fields",
        ),
    ],
)
def test_diff_rejects_unreadable_or_ambiguous_reports(tmp_path, capsys, payload, message):
    good = tmp_path / "good.json"
    good.write_text('{"tool":"runbookrehearsal","runbooks":[]}', encoding="utf-8")
    bad = tmp_path / "bad-report"
    if payload is None:
        bad.mkdir()
    else:
        bad.write_bytes(payload)

    assert main(["diff", str(good), str(bad), "--format", "json"]) == 2

    output = capsys.readouterr()
    assert output.out == ""
    assert message in output.err
    assert str(bad) in output.err
    assert "Traceback" not in output.err


@pytest.mark.parametrize("section", ["overall", "runbook"])
@pytest.mark.parametrize("bad_score", [float("nan"), float("inf"), float("-inf"), True, "80", [], {}, -1, 101, 10**400])
def test_diff_rejects_invalid_scores(demo_report, tmp_path, capsys, section, bad_score):
    report = load_report(demo_report)
    location = report["overall"] if section == "overall" else report["runbooks"][0]
    location["score"] = bad_score
    bad = tmp_path / "invalid-score.json"
    bad.write_text(json.dumps(report), encoding="utf-8")
    assert main(["diff", str(demo_report), str(bad), "--format", "json", "--fail-on-regression"]) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert f"report {section}" in output.err
    assert "score must be a finite number between 0 and 100 or null" in output.err
    assert str(bad) in output.err
    assert "Traceback" not in output.err


@pytest.mark.parametrize("overall", [[], "", True, 1])
def test_diff_rejects_invalid_overall(demo_report, tmp_path, capsys, overall):
    report = load_report(demo_report)
    report["overall"] = overall
    bad = tmp_path / "invalid-overall.json"
    bad.write_text(json.dumps(report), encoding="utf-8")
    assert main(["diff", str(bad), str(demo_report)]) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert "report overall: expected an object or null" in output.err


def test_check_refuses_invalid_score_before_checking(demo_report, tmp_path, capsys):
    report = load_report(demo_report)
    report["runbooks"][0]["score"] = float("nan")
    baseline = tmp_path / "invalid-baseline.json"
    baseline.write_text(json.dumps(report), encoding="utf-8")
    out = tmp_path / "reports"
    assert main([
        "check", str(tmp_path / "nonexistent"), "--offline", "--baseline", str(baseline),
        "--fail-on-regression", "--output", str(out),
    ]) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert "score must be a finite number" in output.err
    assert not out.exists()


@pytest.mark.parametrize("valid_score", [None, 0, 100, 79.5])
def test_diff_accepts_valid_scores(demo_report, valid_score):
    report = load_report(demo_report)
    report["overall"]["score"] = valid_score
    report["runbooks"][0]["score"] = valid_score
    result = diff_reports(report, report)
    assert not result.regressed
    assert result.overall_before == valid_score
    assert result.overall_after == valid_score


@pytest.mark.parametrize(("field", "value", "message"), [
    ("status", "FAIL", "status must be pass, warn, fail or skip"),
    ("status", None, "status must be pass, warn, fail or skip"),
    ("band", 123, "band must be a known maturity band"),
    ("band", "unknown", "band must be a known maturity band"),
])
def test_diff_and_check_refuse_invalid_report_labels(demo_report, tmp_path, capsys, field, value, message):
    report = load_report(demo_report)
    runbook = report["runbooks"][0]
    target = runbook["findings"][0] if field == "status" else runbook
    target[field] = value
    bad = tmp_path / "bad-report.json"
    bad.write_text(json.dumps(report), encoding="utf-8")
    out = tmp_path / "reports"
    for args in (
        ["diff", str(demo_report), str(bad), "--format", "json", "--fail-on-regression"],
        ["diff", str(bad), str(demo_report), "--format", "json", "--fail-on-regression"],
        ["check", str(DEMO_RUNBOOKS), "--offline", "--baseline", str(bad), "--output", str(out),
         "--fail-on-regression"],
    ):
        assert main(args) == 2
        output = capsys.readouterr()
        assert output.out == ""
        assert message in output.err
        assert str(bad) in output.err
        assert "Traceback" not in output.err
        assert not out.exists()


def test_diff_accepts_absent_band_and_case_normalized_band(demo_report):
    report = load_report(demo_report)
    report["runbooks"][0]["band"] = " USABLE "
    assert not diff_reports(report, report).regressed
    report["runbooks"][0].pop("band")
    assert not diff_reports(report, report).regressed
