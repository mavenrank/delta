# Issue tracker

Observed defects only. Fix checklists are in [REMEDIATION.md](REMEDIATION.md).
Keep IDs and history after resolution. Feature plans belong in docs/proposals/ and ROADMAP.md.

## DELTA-001: Version values disagree
Severity: medium. Status: resolved.
Observed: 2026-10-11.
VERSION.txt and the release history report 0.3.0, while package metadata, CLI and TUI report 0.2.0.
History: 2026-10-11 â€” confirmed on clean HEAD 37e9425.

History: 2026-10-11 — resolved in 0.3.1; tests.test_baseline passes on Windows.

## DELTA-002: Scanner can hide a valid parent repository
Severity: high. Status: resolved.
Observed: 2026-10-11.
A Git root with at least three child repositories is treated as a container and omitted.
Finding a .git marker also does not prove the location is a valid Git repository.
History: 2026-10-11 â€” confirmed in scanner.py during catalogue design.

History: 2026-10-11 — resolved in 0.3.1; tests.test_baseline passes on Windows.

## DELTA-003: Reading a missing config writes a file
Severity: medium. Status: resolved.
Observed: 2026-10-11.
config.load() saves a default file on absence, so inspection commands and initial scanning can mutate disk.
History: 2026-10-11 â€” confirmed in config.py.

History: 2026-10-11 — resolved in 0.3.1; tests.test_baseline passes on Windows.

## DELTA-004: Remote endpoint direction is discarded
Severity: medium. Status: resolved.
Observed: 2026-10-11.
Remote parsing deduplicates by name and URL without retaining whether the endpoint is for fetch or push.
This obscures intentionally disabled or different push destinations.
History: 2026-10-11 â€” confirmed in git_ops.py and git_info.py.

## DELTA-005: Refresh workers can interleave stale results
Severity: medium. Status: resolved.
Observed: 2026-10-11.
Starting another scan clears the view but older workers still post batches and completion messages,
which have no scan identity. Filter state is also bypassed by incoming batches.
History: 2026-10-11 â€” confirmed in app.py and scanner_worker.py.

History: 2026-10-11 — scan identities and streamed filters verified by tests.test_tui; resolved.
