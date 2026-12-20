"""Demo, CLI exit codes, and the tabletop record."""

import json
import socket
import pytest
import yaml
from pathlib import Path

from rehearse.cli import main
from rehearse.demo import load_demo_config, run_demo
from rehearse.runbook_load import load_runbook
from rehearse.tabletop import load_answers, run_tabletop, write_tabletop, TabletopError

ROOT = Path(__file__).resolve().parents[1]


def test_demo_is_offline_and_shows_planted_rot(monkeypatch):
    def boom(*_args, **_kwargs):
        raise AssertionError("demo opened a socket")

    monkeypatch.setattr(socket, "socket", boom)
    monkeypatch.setattr(socket, "getaddrinfo", boom)
    monkeypatch.setattr(socket, "create_connection", boom)

    config, paths = load_demo_config()
    assert config.mode == "offline"
    assert len(paths) == 3
    report = run_demo()
    by_id = {item.runbook.id: item for item in report.results}
    assert set(by_id) == {
        "restore-finance-share",
        "linux-disk-incident",
        "rebuild-backup-catalog",
    }
    finance = by_id["restore-finance-share"]
    linux = by_id["linux-disk-incident"]
    catalog = by_id["rebuild-backup-catalog"]
    assert finance.score.band == "stale"
    assert linux.score.value == 100.0
    assert linux.score.band == "maintained"
    assert catalog.score.band == "drifting"
    assert report.probes_sent is False
    assert report.directory_provider == "stub"
    assert report.clock_date == "2026-10-21"
    messages = " ".join(item.message for item in finance.findings)
    assert "maximum age" in messages
    assert any(item.status == "fail" and item.check == "tcp" for item in finance.findings)
    assert any(item.target.endswith("restore-finance-share.md") and item.status == "fail" for item in finance.findings)
    assert any(item.check == "script-syntax" and item.status == "fail" and item.target.endswith(".sh") for item in finance.findings)
    assert any("pager-desk" in item.message or item.target == "Legacy pager desk" for item in finance.findings if item.status == "fail")
    assert any(item.check == "group-exists" and item.status == "fail" for item in finance.findings)
    assert "stub" in report.directory_note.lower()


def test_cli_text_reports_actionable_warnings(tmp_path: Path, capsys):
    config = tmp_path / "rehearse.yaml"
    demo = ROOT / "examples" / "demo"
    config.write_text(
        (demo / "rehearse.yaml").read_text(encoding="utf-8").replace("2026-10-21", "2026-11-22", 1),
        encoding="utf-8",
    )
    args = ["check", str(demo / "runbooks"), "--config", str(config)]
    warning = "[linux-disk-incident] freshness 2026-09-01: review due in 8 days"

    assert main(args) == 0
    out = capsys.readouterr().out
    assert out.index("Failed checks:") < out.index("Warnings:") < out.index(warning)
    assert out.count(warning) == 1

    assert main([*args, "--stdout", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    linux = next(book for book in report["runbooks"] if book["id"] == "linux-disk-incident")
    freshness = next(finding for finding in linux["findings"] if finding["check"] == "freshness")
    assert freshness["status"] == "warn"
    assert freshness["message"] == "review due in 8 days"

    # An otherwise maintained runbook on the original clock needs no empty section.
    assert main([
        "check", str(demo / "runbooks" / "linux-disk-incident.yaml"),
        "--config", str(demo / "rehearse.yaml"),
    ]) == 0
    assert "Warnings:" not in capsys.readouterr().out


def test_cli_demo_validate_and_fail_under(tmp_path: Path, capsys):
    output = tmp_path / "demo-out"
    assert main(["demo", "--output", str(output)]) == 0
    captured = capsys.readouterr().out
    assert "Deliberate rot" in captured
    assert "restore-finance-share" in captured
    payload = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert payload["mode"] == "offline"
    assert (output / "report.html").is_file()
    assert (output / "report.md").is_file()

    assert main(["validate", str(ROOT / "examples" / "demo" / "runbooks")]) == 0
    assert main(["schema", "--output", str(tmp_path / "schema.json")]) == 0
    assert "observe-only" in (tmp_path / "schema.json").read_text(encoding="utf-8")
    capsys.readouterr()

    code = main(
        [
            "check",
            str(ROOT / "examples" / "demo" / "runbooks"),
            "--config",
            str(ROOT / "examples" / "demo" / "rehearse.yaml"),
            "--fail-under",
            "90",
            "--stdout",
            "json",
        ]
    )
    assert code == 1
    checked = json.loads(capsys.readouterr().out)
    assert checked["overall"]["score"] < 90

    strict = main(
        [
            "check",
            str(ROOT / "examples" / "demo" / "runbooks" / "linux-disk-incident.yaml"),
            "--config",
            str(ROOT / "examples" / "demo" / "rehearse.yaml"),
            "--strict",
        ]
    )
    assert strict == 0


def test_tabletop_answers_record_timings(tmp_path: Path, capsys):
    runbook = load_runbook(ROOT / "examples" / "demo" / "runbooks" / "restore-finance-share.yaml")
    answers = {
        "participant": "Sam Ortega",
        "notes": "Classroom exercise. No production changes.",
        "preconditions": {
            "backup-fresh": {"outcome": "met", "notes": "Snapshot snap-2026-10-20 is listed."}
        },
        "steps": {
            "declare-incident": {
                "action": "Posted in the incident channel and paged Priya.",
                "outcome": "met",
                "notes": "Acknowledged in four minutes.",
                "elapsedSeconds": 240,
                "prompts": [
                    {"prompt": "What time did the commander acknowledge?", "response": "02:14 UTC"}
                ],
            },
            "check-file-server": {
                "action": "Recorded that TCP 445 is closed in the fixture.",
                "outcome": "not_met",
                "notes": "Did not restart the server.",
                "elapsedSeconds": 90,
            },
        },
    }
    path = tmp_path / "answers.yaml"
    import yaml

    path.write_text(yaml.safe_dump(answers), encoding="utf-8")
    loaded = load_answers(path)
    report = run_tabletop(runbook, answers=loaded)
    by_step = {item.step_id: item for item in report.steps}
    assert report.participant == "Sam Ortega"
    assert by_step["declare-incident"].recorded_seconds == 240
    assert by_step["declare-incident"].timing_source == "participant"
    assert by_step["declare-incident"].prompts[0].response == "02:14 UTC"
    assert by_step["check-file-server"].outcome == "not_met"
    assert by_step["restore-copy"].outcome == "skipped"
    assert by_step["restore-copy"].notes == "no answer supplied"
    written = write_tabletop(report, tmp_path / "tabletop")
    body = json.loads(written["json"].read_text(encoding="utf-8"))
    assert body["kind"] == "tabletop"
    assert "does not show that the technical steps would succeed" in body["disclaimer"]
    assert "240" in written["md"].read_text(encoding="utf-8")

    assert main(
        [
            "tabletop",
            str(ROOT / "examples" / "demo" / "runbooks" / "restore-finance-share.yaml"),
            "--answers",
            str(path),
            "--output",
            str(tmp_path / "from-cli"),
        ]
    ) == 0
    assert list((tmp_path / "from-cli").glob("tabletop-*.json"))

    missing = dict(answers)
    missing["steps"] = dict(answers["steps"])
    missing["steps"]["not-a-step"] = {"outcome": "met"}
    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump(missing), encoding="utf-8")
    assert main(
        [
            "tabletop",
            str(ROOT / "examples" / "demo" / "runbooks" / "restore-finance-share.yaml"),
            "--answers",
            str(bad),
        ]
    ) == 2


def test_interactive_tabletop_uses_the_wall_clock():
    runbook = load_runbook(ROOT / "examples" / "demo" / "runbooks" / "restore-finance-share.yaml")
    replies = iter(
        [
            "met",
            "Snapshot is listed.",
            "02:14 UTC",
            "Paged Priya.",
            "met",
            "Acknowledged.",
            "no",
            "Recorded the closed port.",
            "not_met",
            "Did not restart anything.",
            "Waited.",
            "partial",
            "Copy was not started.",
            "Exercise closed.",
        ]
    )

    def fake_input(_prompt: str) -> str:
        return next(replies)

    lines: list[str] = []
    report = run_tabletop(
        runbook,
        participant="Sam Ortega",
        input_fn=fake_input,
        output_fn=lines.append,
        is_tty=True,
    )
    assert report.participant == "Sam Ortega"
    assert report.steps[0].timing_source == "wall-clock"
    assert report.steps[0].prompts[0].response == "02:14 UTC"
    assert report.steps[1].outcome == "not_met"
    assert report.steps[2].outcome == "partial"
    assert report.notes == "Exercise closed."
    assert any("Declare the incident" in line for line in lines)


def test_tabletop_refuses_a_non_interactive_terminal(monkeypatch):
    runbook = load_runbook(ROOT / "examples" / "demo" / "runbooks" / "linux-disk-incident.yaml")
    from rehearse.tabletop import TabletopError

    try:
        run_tabletop(runbook, answers=None, is_tty=False)
    except TabletopError as exc:
        assert "answers" in str(exc)
    else:
        raise AssertionError("non-interactive tabletop should fail")


def test_cli_tabletop_requires_answers_without_a_terminal(monkeypatch, capsys):
    runbook_path = ROOT / "examples" / "demo" / "runbooks" / "linux-disk-incident.yaml"
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)

    assert main(["tabletop", str(runbook_path)]) == 2

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.strip() == "tabletop needs a terminal or --answers FILE"
    assert "Traceback" not in captured.out
    assert "Traceback" not in captured.err


def test_cli_tabletop_reports_a_missing_runbook(tmp_path, capsys):
    runbook_path = tmp_path / "missing-runbook.yaml"

    assert main(["tabletop", str(runbook_path)]) == 2

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.strip() == f"runbook file not found: {runbook_path}"
    assert "Traceback" not in captured.out
    assert "Traceback" not in captured.err


@pytest.mark.parametrize("section", ["steps", "preconditions"])
@pytest.mark.parametrize("value", [False, 0, "", [], True, 1, "invalid", ["invalid"]])
def test_tabletop_rejects_non_mapping_sections(section, value, tmp_path, capsys):
    runbook_path = ROOT / "examples" / "demo" / "runbooks" / "restore-finance-share.yaml"
    runbook = load_runbook(runbook_path)
    answers = {"participant": "Sam Ortega", section: value}
    message = f"answers {section} must be a mapping"

    with pytest.raises(TabletopError) as exc:
        run_tabletop(runbook, answers=answers)
    assert str(exc.value) == message

    answers_path = tmp_path / "answers.yaml"
    answers_path.write_text(yaml.safe_dump(answers), encoding="utf-8")
    output = tmp_path / "tabletop"
    assert main([
        "tabletop", str(runbook_path),
        "--answers", str(answers_path),
        "--output", str(output),
    ]) == 2
    assert capsys.readouterr().err.strip() == message
    assert not output.exists()


@pytest.mark.parametrize("section", ["steps", "preconditions"])
@pytest.mark.parametrize("value", [None, {}])
def test_tabletop_accepts_empty_sections(section, value):
    runbook = load_runbook(
        ROOT / "examples" / "demo" / "runbooks" / "restore-finance-share.yaml"
    )
    for answers in (
        {"participant": "Sam Ortega"},
        {"participant": "Sam Ortega", section: value},
    ):
        report = run_tabletop(runbook, answers=answers)
        assert all(item.outcome == "skipped" for item in report.steps)
        assert all(item.outcome == "skipped" for item in report.preconditions)


@pytest.mark.parametrize(
    "section,item_id,label",
    [
        ("steps", "declare-incident", "step"),
        ("preconditions", "backup-fresh", "precondition"),
    ],
)
@pytest.mark.parametrize("value", [False, 0, "", [], True, 1, "invalid", ["invalid"]])
def test_tabletop_rejects_non_mapping_answer_blocks(
    section, item_id, label, value, tmp_path, capsys
):
    runbook_path = ROOT / "examples" / "demo" / "runbooks" / "restore-finance-share.yaml"
    runbook = load_runbook(runbook_path)
    answers = {"participant": "Sam Ortega", section: {item_id: value}}
    message = f"{label} {item_id} answers must be a mapping"

    with pytest.raises(TabletopError) as exc:
        run_tabletop(runbook, answers=answers)
    assert str(exc.value) == message

    answers_path = tmp_path / "answers.yaml"
    answers_path.write_text(yaml.safe_dump(answers), encoding="utf-8")
    output = tmp_path / "tabletop"
    assert main([
        "tabletop", str(runbook_path),
        "--answers", str(answers_path),
        "--output", str(output),
    ]) == 2
    assert capsys.readouterr().err.strip() == message
    assert not output.exists()


@pytest.mark.parametrize(
    "section,item_id",
    [
        ("steps", "declare-incident"),
        ("preconditions", "backup-fresh"),
    ],
)
@pytest.mark.parametrize("block", [None, {}])
def test_tabletop_accepts_empty_answer_blocks(section, item_id, block):
    runbook = load_runbook(
        ROOT / "examples" / "demo" / "runbooks" / "restore-finance-share.yaml"
    )
    for entries in ({}, {item_id: block}):
        report = run_tabletop(
            runbook,
            answers={"participant": "Sam Ortega", section: entries},
        )
        assert all(item.outcome == "skipped" for item in report.steps)
        assert all(item.outcome == "skipped" for item in report.preconditions)


@pytest.mark.parametrize(
    "section,item_id,label",
    [
        ("steps", "declare-incident", "step"),
        ("preconditions", "backup-fresh", "precondition"),
    ],
)
@pytest.mark.parametrize(
    "outcome",
    [[], ["met"], {}, {"value": "met"}, None, False, True, 0, 1.5, "", "invalid"],
)
def test_tabletop_rejects_invalid_outcomes(
    section, item_id, label, outcome, tmp_path, capsys
):
    runbook_path = ROOT / "examples" / "demo" / "runbooks" / "restore-finance-share.yaml"
    runbook = load_runbook(runbook_path)
    answers = {
        "participant": "Sam Ortega",
        section: {item_id: {"outcome": outcome}},
    }
    message = (
        f"{label} {item_id} outcome must be one of "
        "['met', 'not_met', 'partial', 'skipped']"
    )

    with pytest.raises(TabletopError) as exc:
        run_tabletop(runbook, answers=answers)
    assert str(exc.value) == message

    answers_path = tmp_path / "answers.yaml"
    answers_path.write_text(yaml.safe_dump(answers), encoding="utf-8")
    output = tmp_path / "tabletop"
    assert main([
        "tabletop", str(runbook_path),
        "--answers", str(answers_path),
        "--output", str(output),
    ]) == 2
    assert capsys.readouterr().err.strip() == message
    assert not output.exists()


@pytest.mark.parametrize(
    "value",
    [
        True, False, -1, -0.5,
        float("nan"), float("inf"), float("-inf"),
        10**400, -(10**400),
        "240", "", [], {},
    ],
)
def test_tabletop_rejects_invalid_durations(value, tmp_path, capsys):
    runbook_path = ROOT / "examples" / "demo" / "runbooks" / "restore-finance-share.yaml"
    runbook = load_runbook(runbook_path)
    answers = {
        "participant": "Sam Ortega",
        "steps": {"declare-incident": {"elapsedSeconds": value}},
    }
    message = (
        "step declare-incident elapsedSeconds must be a finite non-negative number"
    )

    with pytest.raises(TabletopError) as exc:
        run_tabletop(runbook, answers=answers)
    assert str(exc.value) == message

    answers_path = tmp_path / "answers.yaml"
    answers_path.write_text(yaml.safe_dump(answers), encoding="utf-8")
    output = tmp_path / "tabletop"
    assert main([
        "tabletop", str(runbook_path),
        "--answers", str(answers_path),
        "--output", str(output),
    ]) == 2
    assert capsys.readouterr().err.strip() == message
    assert not output.exists()


@pytest.mark.parametrize(
    "block,expected",
    [
        ({}, None),
        ({"elapsedSeconds": None}, None),
        ({"elapsedSeconds": 0}, 0.0),
        ({"elapsedSeconds": 240}, 240.0),
        ({"elapsedSeconds": 0.25}, 0.25),
    ],
)
def test_tabletop_preserves_valid_durations(block, expected):
    runbook = load_runbook(
        ROOT / "examples" / "demo" / "runbooks" / "restore-finance-share.yaml"
    )
    report = run_tabletop(
        runbook,
        answers={
            "participant": "Sam Ortega",
            "steps": {"declare-incident": block},
        },
    )
    record = next(item for item in report.steps if item.step_id == "declare-incident")
    assert record.recorded_seconds == expected
    assert record.timing_source == (
        "unspecified" if expected is None else "participant"
    )


@pytest.mark.parametrize("all_met", [False, True])
def test_cli_tabletop_highlights_follow_up_without_changing_json(tmp_path, capsys, all_met):
    runbook = ROOT / "examples" / "demo" / "runbooks" / "restore-finance-share.yaml"
    answers = {
        "participant": "Example participant",
        "preconditions": {
            "backup-fresh": {"outcome": "met" if all_met else "not_met"},
        },
        "steps": {
            "declare-incident": {"outcome": "met" if all_met else "partial"},
            "check-file-server": {"outcome": "met"},
        },
    }
    if all_met:
        answers["steps"]["restore-copy"] = {"outcome": "met"}
    source = tmp_path / "answers.yaml"
    source.write_text(yaml.safe_dump(answers), encoding="utf-8")
    out = tmp_path / "record"
    assert main(["tabletop", str(runbook), "--answers", str(source), "--output", str(out)]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""

    md = (out / "tabletop-restore-finance-share.md").read_text(encoding="utf-8")
    follow_up = md.split("## Follow-up\n", 1)[1].split("## Preconditions\n", 1)[0]
    assert "steps would succeed" in md
    if all_met:
        assert "No follow-up items in the recorded outcomes." in follow_up
        assert "Skipped" not in follow_up
    else:
        assert "Not met (1): Precondition `backup-fresh`" in follow_up
        assert "Partial (1): Step `declare-incident`" in follow_up
        assert "Skipped (1): Step `restore-copy`" in follow_up
        assert "check-file-server" not in follow_up
        assert follow_up.index("Not met") < follow_up.index("Partial") < follow_up.index("Skipped")

    data = json.loads((out / "tabletop-restore-finance-share.json").read_text(encoding="utf-8"))
    assert "followUp" not in data
    assert {step["id"]: step["outcome"] for step in data["steps"]} == {
        "declare-incident": "met" if all_met else "partial",
        "check-file-server": "met",
        "restore-copy": "met" if all_met else "skipped",
    }


@pytest.mark.parametrize("existing", ["md", "json"])
def test_cli_tabletop_preserves_an_existing_record_before_starting(tmp_path, capsys, monkeypatch, existing):
    runbook = ROOT / "examples" / "demo" / "runbooks" / "restore-finance-share.yaml"
    record = tmp_path / f"tabletop-restore-finance-share.{existing}"
    original = b"previous walkthrough bytes\n"
    record.write_bytes(original)

    def unexpected_input(_prompt):
        raise AssertionError("an output collision must be reported before the first question")

    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("builtins.input", unexpected_input)
    assert main(["tabletop", str(runbook), "--output", str(tmp_path)]) == 2
    assert "choose a new --output directory" in capsys.readouterr().err
    assert record.read_bytes() == original
    assert list(tmp_path.iterdir()) == [record]


def test_cli_tabletop_new_directory_keeps_previous_exercise(tmp_path, capsys):
    runbook = ROOT / "examples" / "demo" / "runbooks" / "restore-finance-share.yaml"
    answers = tmp_path / "answers.yaml"
    answers.write_text("participant: First team\n", encoding="utf-8")
    first = tmp_path / "first"
    second = tmp_path / "second"
    args = ["tabletop", str(runbook), "--answers", str(answers), "--output"]
    assert main([*args, str(first)]) == 0
    before = {path.name: path.read_bytes() for path in first.iterdir()}
    assert len(before) == 2

    answers.write_text("participant: Second team\n", encoding="utf-8")
    assert main([*args, str(first)]) == 2
    assert "already exists" in capsys.readouterr().err
    assert main([*args, str(second)]) == 0
    assert {path.name: path.read_bytes() for path in first.iterdir()} == before
    assert json.loads((second / "tabletop-restore-finance-share.json").read_text(
        encoding="utf-8"
    ))["participant"] == "Second team"

@pytest.mark.parametrize(
    "extra,context,field",
    [
        ({"step": {"declare-incident": {"outcome": "met"}}}, "answers", "step"),
        ({"preconditions": {"backup-fresh": {"outome": "met"}}}, "precondition backup-fresh answers", "outome"),
        ({"steps": {"declare-incident": {"elapsed_seconds": 240}}}, "step declare-incident answers", "elapsed_seconds"),
        (
            {"steps": {"declare-incident": {"prompts": [{"prompt": "When?", "reponse": "02:14 UTC"}]}}},
            "step declare-incident prompt 1",
            "reponse",
        ),
    ],
)
def test_tabletop_rejects_misspelled_answer_fields(extra, context, field, tmp_path, capsys):
    runbook_path = ROOT / "examples" / "demo" / "runbooks" / "restore-finance-share.yaml"
    answers = tmp_path / "answers.yaml"
    answers.write_text(yaml.safe_dump({"participant": "Sam Ortega", **extra}), encoding="utf-8")
    output = tmp_path / "tabletop"

    assert main([
        "tabletop", str(runbook_path),
        "--answers", str(answers),
        "--output", str(output),
    ]) == 2

    captured = capsys.readouterr()
    assert captured.out == ""
    assert f"{context}: unknown field {field!r}; expected " in captured.err
    assert "Traceback" not in captured.err
    assert not output.exists()


@pytest.mark.parametrize("value", ["nan", "inf", "-inf", "-0.1", "100.1", "invalid"])
def test_check_invalid_score_threshold_fails_before_writing_reports(tmp_path, capsys, value):
    output = tmp_path / "out"
    with pytest.raises(SystemExit) as exc:
        main(["check", "not-read.yaml", "--offline", "--output", str(output), f"--fail-under={value}"])
    assert exc.value.code == 2
    assert "--fail-under: expected a score from 0 to 100" in capsys.readouterr().err
    assert not output.exists()
