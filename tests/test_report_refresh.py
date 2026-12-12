import pytest

from rehearse import report


def test_render_failure_leaves_all_formats_intact(tmp_path, monkeypatch):
    def fail(_):
        raise ValueError("invalid input")

    previous = tmp_path / "report.html"
    previous.write_text("last report", encoding="utf-8")
    monkeypatch.setattr(report, "render_html", lambda _: "updated")
    monkeypatch.setattr(report, "render_markdown", fail)
    with pytest.raises(ValueError):
        report.write_reports(None, tmp_path)
    assert previous.read_text(encoding="utf-8") == "last report"
    assert list(tmp_path.iterdir()) == [previous]
