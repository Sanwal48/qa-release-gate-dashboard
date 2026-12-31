"""Unit tests for the QA release gate."""
from pathlib import Path

import release_gate as rg

HERE = Path(__file__).parent
PASSING = HERE / "sample-junit.xml"
BLOCKED = HERE / "sample-junit-blocked.xml"


def test_parses_passing_sample_counts():
    summary = rg.summarize(rg.parse_junit(PASSING))
    assert summary.total == 22
    assert summary.failed == 1
    assert summary.errors == 0
    assert summary.skipped == 1
    assert summary.passed == 20
    assert summary.blockers == 0  # the [blocker] test passed, so it is not a blocker failure


def test_pass_rate_excludes_skipped():
    summary = rg.summarize(rg.parse_junit(PASSING))
    assert summary.executed == 21
    assert summary.pass_rate == round(20 / 21 * 100, 2)


def test_passing_sample_passes_gate(tmp_path):
    html_out = tmp_path / "gate.html"
    assert rg.main([str(PASSING), "--html", str(html_out)]) == 0
    text = html_out.read_text(encoding="utf-8")
    assert "READY TO RELEASE" in text
    assert "sanwal48.github.io/qa-portfolio" in text


def test_blocker_property_fails_gate(tmp_path):
    summary = rg.summarize(rg.parse_junit(BLOCKED))
    assert summary.blockers == 1
    assert rg.main([str(BLOCKED), "--html", str(tmp_path / "blocked.html")]) == 1
    assert "RELEASE BLOCKED" in (tmp_path / "blocked.html").read_text(encoding="utf-8")


def test_blocker_marker_in_name(tmp_path):
    report = tmp_path / "marker.xml"
    report.write_text(
        '<testsuite name="s">'
        '<testcase classname="a" name="[BLOCKER] login"/>'
        '<testcase classname="a" name="ok one"/>'
        '<testcase classname="a" name="bad"><failure message="@blocker data loss"/></testcase>'
        "</testsuite>",
        encoding="utf-8",
    )
    summary = rg.summarize(rg.parse_junit(report))
    assert summary.blockers == 1


def test_pass_rate_threshold_is_configurable(tmp_path):
    out = str(tmp_path / "x.html")
    assert rg.main([str(PASSING), "--min-pass-rate", "90", "--html", out]) == 0
    assert rg.main([str(PASSING), "--min-pass-rate", "99", "--html", out]) == 1


def test_errors_fail_gate(tmp_path):
    report = tmp_path / "errors.xml"
    report.write_text(
        '<testsuites><testsuite name="s">'
        + "".join(f'<testcase classname="a" name="t{i}"/>' for i in range(30))
        + '<testcase classname="a" name="boom"><error message="setup failed"/></testcase>'
        "</testsuite></testsuites>",
        encoding="utf-8",
    )
    summary = rg.summarize(rg.parse_junit(report))
    assert summary.errors == 1
    assert summary.pass_rate > 95
    assert rg.main([str(report), "--html", str(tmp_path / "e.html")]) == 1
    assert rg.main([str(report), "--max-errors", "1", "--html", str(tmp_path / "e.html")]) == 0


def test_multiple_reports_are_combined(tmp_path):
    summary_paths = [str(PASSING), str(BLOCKED)]
    rc = rg.main(summary_paths + ["--html", str(tmp_path / "combined.html")])
    assert rc == 1
    text = (tmp_path / "combined.html").read_text(encoding="utf-8")
    assert "<div class='value'>28</div><div class='label'>Total</div>" in text


def test_html_escapes_messages(tmp_path):
    report = tmp_path / "xss.xml"
    report.write_text(
        '<testsuite name="s"><testcase classname="a" name="x"><failure message="&lt;script&gt;alert(1)&lt;/script&gt;"/></testcase></testsuite>',
        encoding="utf-8",
    )
    out = tmp_path / "xss.html"
    rg.main([str(report), "--html", str(out)])
    text = out.read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in text
    assert "&lt;script&gt;" in text


def test_invalid_inputs_return_error_code(tmp_path):
    assert rg.main([str(tmp_path / "missing.xml")]) == 2
    bad = tmp_path / "bad.xml"
    bad.write_text("<html></html>", encoding="utf-8")
    assert rg.main([str(bad)]) == 2
    broken = tmp_path / "broken.xml"
    broken.write_text("<testsuite>", encoding="utf-8")
    assert rg.main([str(broken)]) == 2
    empty = tmp_path / "empty.xml"
    empty.write_text('<testsuite name="s"></testsuite>', encoding="utf-8")
    assert rg.main([str(empty)]) == 2
