# QA Release Gate Dashboard

![CI](https://github.com/Sanwal48/qa-release-gate-dashboard/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![JUnit](https://img.shields.io/badge/JUnit-XML%20Reports-25A162)
![License](https://img.shields.io/badge/License-MIT-green)

A lightweight **release-readiness gate** for QA. `release_gate.py` parses one or more **JUnit XML** reports (produced by Pytest, Playwright, Cypress, Newman, Jest, and most CI test runners), calculates pass rate and blocker counts, applies release thresholds, and generates a self-contained **HTML dashboard**. The process exits with a non-zero code when the gate fails, so it can block a release pipeline.

## Gate rules

| Rule | Default | Flag |
| --- | --- | --- |
| Minimum pass rate (passed / executed) | 95% | `--min-pass-rate` |
| Maximum blocker failures | 0 | `--max-blockers` |
| Maximum errors | 0 | `--max-errors` |

A failed or errored test counts as a **blocker** when its name, classname, or failure message contains `[blocker]` or `@blocker` (case-insensitive), or when the testcase has a `<property name="severity" value="blocker"/>`.

## Architecture

```
qa-release-gate-dashboard/
├── release_gate.py          # JUnit parser, gate evaluation, HTML dashboard
├── sample-junit.xml         # sample report that passes the gate
├── sample-junit-blocked.xml # sample report with a blocker that fails the gate
├── test_release_gate.py     # Pytest unit tests
└── .github/workflows/ci.yml
```

## Getting started

```bash
pip install pytest

# Evaluate the sample report and write the dashboard
python release_gate.py sample-junit.xml --html reports/release-gate.html

# Combine several reports with stricter thresholds
python release_gate.py results/*.xml --min-pass-rate 98 --max-blockers 0 --html reports/release-gate.html

# Unit tests
pytest -v
```

Exit codes: `0` gate passed, `1` gate failed, `2` input error.

## CI

GitHub Actions runs the unit tests, evaluates the passing sample report, confirms the blocked sample is rejected, and uploads the HTML dashboard as an artifact.

## Author

**Sanwal Farooq** — Lead SQA Engineer (Manual & Automation, AI-Powered QA)

- Portfolio: [sanwal48.github.io/qa-portfolio](https://sanwal48.github.io/qa-portfolio/)
- LinkedIn: [linkedin.com/in/sanwalfarooq](https://www.linkedin.com/in/sanwalfarooq/)
- GitHub: [github.com/Sanwal48](https://github.com/Sanwal48)

> Portfolio demo project built with public demo targets only. No company or client data is included.
