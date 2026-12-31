#!/usr/bin/env python3
"""QA release gate: parse JUnit XML reports and generate an HTML readiness dashboard.

Exit codes: 0 = gate passed, 1 = gate failed, 2 = input error.
Standard library only. Author: Sanwal Farooq.
"""
from __future__ import annotations

import argparse
import glob
import html
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

BLOCKER_MARKERS = ("[blocker]", "@blocker")


@dataclass
class TestResult:
    suite: str
    classname: str
    name: str
    status: str  # passed | failed | error | skipped
    message: str = ""
    blocker: bool = False
    time: float = 0.0


@dataclass
class GateConfig:
    min_pass_rate: float = 95.0
    max_blockers: int = 0
    max_errors: int = 0


@dataclass
class Summary:
    total: int = 0
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    blockers: int = 0
    duration: float = 0.0
    results: list[TestResult] = field(default_factory=list)

    @property
    def executed(self) -> int:
        return self.total - self.skipped

    @property
    def pass_rate(self) -> float:
        return round(self.passed / self.executed * 100, 2) if self.executed else 0.0


def _is_blocker(testcase: ET.Element, message: str) -> bool:
    haystack = " ".join(
        [testcase.get("name", ""), testcase.get("classname", ""), message]
    ).lower()
    if any(marker in haystack for marker in BLOCKER_MARKERS):
        return True
    for prop in testcase.findall("./properties/property"):
        if prop.get("name", "").lower() == "severity" and prop.get("value", "").lower() == "blocker":
            return True
    return False


def parse_junit(path: Path) -> list[TestResult]:
    root = ET.parse(path).getroot()
    if root.tag not in {"testsuites", "testsuite"}:
        raise ValueError(f"{path}: root element <{root.tag}> is not a JUnit report")
    results: list[TestResult] = []
    for testcase in root.iter("testcase"):
        suite_el = None
        # ElementTree has no parent pointers; suite name is resolved below.
        failure = testcase.find("failure")
        error = testcase.find("error")
        skipped = testcase.find("skipped")
        if error is not None:
            status, node = "error", error
        elif failure is not None:
            status, node = "failed", failure
        elif skipped is not None:
            status, node = "skipped", skipped
        else:
            status, node = "passed", None
        message = ""
        if node is not None:
            message = (node.get("message") or (node.text or "")).strip()
        try:
            duration = float(testcase.get("time", "0") or 0)
        except ValueError:
            duration = 0.0
        results.append(
            TestResult(
                suite=testcase.get("classname", "").rsplit(".", 1)[0] or path.stem,
                classname=testcase.get("classname", ""),
                name=testcase.get("name", ""),
                status=status,
                message=message,
                blocker=status in {"failed", "error"} and _is_blocker(testcase, message),
                time=duration,
            )
        )
        _ = suite_el
    return results


def summarize(results: list[TestResult]) -> Summary:
    s = Summary(results=results)
    for r in results:
        s.total += 1
        s.duration += r.time
        if r.status == "passed":
            s.passed += 1
        elif r.status == "failed":
            s.failed += 1
        elif r.status == "error":
            s.errors += 1
        elif r.status == "skipped":
            s.skipped += 1
        if r.blocker:
            s.blockers += 1
    s.duration = round(s.duration, 3)
    return s


def evaluate(summary: Summary, config: GateConfig) -> list[dict]:
    return [
        {
            "rule": "Minimum pass rate (%)",
            "actual": summary.pass_rate,
            "limit": f">= {config.min_pass_rate}",
            "passed": summary.executed > 0 and summary.pass_rate >= config.min_pass_rate,
        },
        {
            "rule": "Blocker failures",
            "actual": summary.blockers,
            "limit": f"<= {config.max_blockers}",
            "passed": summary.blockers <= config.max_blockers,
        },
        {
            "rule": "Errors",
            "actual": summary.errors,
            "limit": f"<= {config.max_errors}",
            "passed": summary.errors <= config.max_errors,
        },
    ]


def render_html(summary: Summary, rules: list[dict], sources: list[str]) -> str:
    gate_passed = all(r["passed"] for r in rules)
    status = "READY TO RELEASE" if gate_passed else "RELEASE BLOCKED"
    color = "#15803d" if gate_passed else "#b91c1c"

    rule_rows = "\n".join(
        "<tr><td>{rule}</td><td>{actual}</td><td>{limit}</td>"
        "<td class='{cls}'>{label}</td></tr>".format(
            rule=html.escape(r["rule"]),
            actual=r["actual"],
            limit=html.escape(r["limit"]),
            cls="pass" if r["passed"] else "fail",
            label="PASS" if r["passed"] else "FAIL",
        )
        for r in rules
    )
    order = {"error": 0, "failed": 1, "skipped": 2, "passed": 3}
    test_rows = "\n".join(
        "<tr><td>{suite}</td><td>{name}</td><td class='{cls}'>{status}{blocker}</td><td>{time:.3f}s</td><td>{msg}</td></tr>".format(
            suite=html.escape(r.classname or r.suite),
            name=html.escape(r.name),
            cls="pass" if r.status == "passed" else ("skip" if r.status == "skipped" else "fail"),
            status=r.status.upper(),
            blocker=" (BLOCKER)" if r.blocker else "",
            time=r.time,
            msg=html.escape(r.message),
        )
        for r in sorted(summary.results, key=lambda r: (not r.blocker, order[r.status], r.name))
    )
    cards = [
        ("Total", summary.total),
        ("Passed", summary.passed),
        ("Failed", summary.failed),
        ("Errors", summary.errors),
        ("Skipped", summary.skipped),
        ("Blockers", summary.blockers),
        ("Pass rate", f"{summary.pass_rate}%"),
    ]
    card_html = "\n".join(f"<div class='card'><div class='value'>{v}</div><div class='label'>{k}</div></div>" for k, v in cards)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>QA Release Gate Dashboard</title>
<style>
  body {{ font-family: -apple-system, "Segoe UI", Roboto, Arial, sans-serif; margin: 0; background: #f8fafc; color: #0f172a; }}
  header {{ background: #0f172a; color: #fff; padding: 24px 32px; }}
  header h1 {{ margin: 0 0 6px; font-size: 24px; }}
  header p {{ margin: 0; color: #cbd5e1; font-size: 14px; }}
  main {{ padding: 24px 32px; }}
  .status {{ display: inline-block; background: {color}; color: #fff; padding: 8px 16px; border-radius: 999px; font-weight: 700; letter-spacing: .04em; }}
  .cards {{ display: flex; flex-wrap: wrap; gap: 12px; margin: 20px 0; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 14px 18px; min-width: 110px; }}
  .card .value {{ font-size: 22px; font-weight: 700; }}
  .card .label {{ color: #64748b; font-size: 13px; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #e2e8f0; margin-bottom: 24px; }}
  th, td {{ text-align: left; padding: 8px 12px; border-bottom: 1px solid #e2e8f0; font-size: 14px; vertical-align: top; }}
  th {{ background: #f1f5f9; }}
  .pass {{ color: #15803d; font-weight: 600; }}
  .fail {{ color: #b91c1c; font-weight: 600; }}
  .skip {{ color: #a16207; font-weight: 600; }}
  footer {{ padding: 0 32px 24px; color: #64748b; font-size: 13px; }}
  footer a {{ color: #2563eb; }}
</style>
</head>
<body>
<header>
  <h1>QA Release Gate Dashboard</h1>
  <p>Sources: {html.escape(", ".join(sources))}</p>
</header>
<main>
  <span class="status">{status}</span>
  <div class="cards">
{card_html}
  </div>
  <h2>Gate rules</h2>
  <table>
    <tr><th>Rule</th><th>Actual</th><th>Threshold</th><th>Status</th></tr>
{rule_rows}
  </table>
  <h2>Test results</h2>
  <table>
    <tr><th>Suite</th><th>Test</th><th>Status</th><th>Duration</th><th>Message</th></tr>
{test_rows}
  </table>
</main>
<footer>
  Built by Sanwal Farooq · <a href="https://sanwal48.github.io/qa-portfolio/">Portfolio</a> ·
  <a href="https://www.linkedin.com/in/sanwalfarooq/">LinkedIn</a>
</footer>
</body>
</html>
"""


def expand_inputs(patterns: list[str]) -> list[Path]:
    paths: list[Path] = []
    for pattern in patterns:
        matches = sorted(glob.glob(pattern))
        if matches:
            paths.extend(Path(m) for m in matches)
        elif Path(pattern).exists():
            paths.append(Path(pattern))
        else:
            raise FileNotFoundError(f"No JUnit report matched: {pattern}")
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate JUnit XML reports against release-readiness thresholds.")
    parser.add_argument("reports", nargs="+", help="JUnit XML files or glob patterns")
    parser.add_argument("--min-pass-rate", type=float, default=95.0)
    parser.add_argument("--max-blockers", type=int, default=0)
    parser.add_argument("--max-errors", type=int, default=0)
    parser.add_argument("--html", type=Path, default=Path("reports/release-gate.html"))
    args = parser.parse_args(argv)

    try:
        paths = expand_inputs(args.reports)
        results: list[TestResult] = []
        for p in paths:
            results.extend(parse_junit(p))
        if not results:
            raise ValueError("No test cases found in the supplied reports")
    except (OSError, ValueError, ET.ParseError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    summary = summarize(results)
    rules = evaluate(summary, GateConfig(args.min_pass_rate, args.max_blockers, args.max_errors))
    passed = all(r["passed"] for r in rules)

    args.html.parent.mkdir(parents=True, exist_ok=True)
    args.html.write_text(render_html(summary, rules, [str(p) for p in paths]), encoding="utf-8")

    print(f"Tests: {summary.total} | Passed: {summary.passed} | Failed: {summary.failed} | "
          f"Errors: {summary.errors} | Skipped: {summary.skipped} | Blockers: {summary.blockers} | "
          f"Pass rate: {summary.pass_rate}%")
    for r in rules:
        print(f"  [{'PASS' if r['passed'] else 'FAIL'}] {r['rule']}: {r['actual']} (threshold {r['limit']})")
    print(f"Dashboard: {args.html}")
    print("RELEASE GATE: " + ("PASS" if passed else "FAIL"))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
