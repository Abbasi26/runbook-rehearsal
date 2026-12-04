# Changelog

## Unreleased

- Removed internal restore notes, shared agent rules and the original agent task prompt (`RESTORE_REPORT.md`, `GEMEINSAME_REGELN.md`, `SPEC.md`) from the repository root.
- PowerShell script checks fall back to Windows PowerShell 5.1 on Windows when `pwsh` is missing. Both use the bundled parser helper without executing the target script; missing interpreters remain a warning.
- `rehearse init --from <runbook.yaml>` copies owner and contacts from an existing runbook into the new skeleton. Missing or invalid source files produce a clear error and exit non-zero; nothing is written.
- `rehearse check --root DIR` and config `root` optionally confine canonically resolved local file, evidence, link, and script paths. Outward traversal, absolute paths, and symlinks fail before protected scripts are read; reports state whether a root was active.
- The existing `placeholders` check now also recognizes `example.com`, case-insensitive sample values, and `TODO` in owner and contact fields. Findings include logical field paths; the additional warnings can lower existing scores.
- CI: the setuptools build backend is in the hash-pinned `requirements-ci.txt`, and the project is installed with `--no-build-isolation`, so the build no longer downloads an unhashed setuptools.
- Dependabot: weekly Python updates (uv ecosystem) for `pyproject.toml`, `requirements-ci.in` and the hash-pinned `requirements-ci.txt`. `requirements-ci.txt` is now compiled from `requirements-ci.in` so Dependabot can recompile it with hashes.
- Dependencies: runtime, dev and build requirements in `pyproject.toml` are pinned to exact versions (`==`). CI installs from the hash-pinned `requirements-ci.txt` (`pip install --require-hashes`), then the project itself with `--no-deps`. Prompted by the malicious `agent-framework` 1.26.1/1.26.2 releases on PyPI ([MAL-2026-20101](https://osv.dev/vulnerability/MAL-2026-20101)); none of these projects depend on it.

## 0.2.0 — 2026-10-28

- `rehearse diff BEFORE AFTER` compares two `report.json` files: overall and per-runbook score deltas, band changes, new failures, fixed findings, other status changes, and added or removed runbooks. `--format text|markdown|json`. `--fail-on-regression` exits 1 on a new failure or a band drop. Freshness findings are matched per runbook, so a new review date counts as a fix and not as a new finding.
- `rehearse check --baseline report.json` prints the comparison, writes `diff.md` into `--output`, and `--fail-on-regression` gates on what got worse. Without `--baseline` that flag is a usage error (exit 2).
- `rehearse init ID` writes a runbook skeleton that passes `rehearse validate` (`--title`, `--service`, `--severity`, `--output -` for stdout, `--force`). Review interval 90/180 days for high and critical, 180/365 otherwise.
- `examples/github-actions/rehearse-pull-request.yml`: base-versus-PR comparison in the job summary, offline.
- ROADMAP.md with good first issues, issue forms, and a pull request template. CI runs Python 3.11 to 3.13 and a diff smoke test.

## 0.1.0 — 2026-10-21

First public slice.

- Runbook YAML schema (draft 2020-12) and a VS Code example.
- Non-destructive checks: DNS, TCP, and HTTP; Python, bash, and PowerShell syntax; local files and one level of links; review age; contact shape; optional LDAP, Microsoft Graph, or a stub group list.
- Maturity score per runbook and overall, with HTML, Markdown, and JSON reports.
- `rehearse tabletop` for a terminal walkthrough, including an answers file for non-interactive records.
- `rehearse demo` with fictional Harbor and Pine procedures and planted rot. Offline, no probes.
- pytest suite, a CI workflow, and an example scheduled GitHub Actions workflow.
