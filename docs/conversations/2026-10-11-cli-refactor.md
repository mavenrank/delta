# CLI application-layer refactor

Date: 2026-10-11.

## Requirements and authorization

The user requested a read-only CLI/whole-app assessment. The review recommended a focused
application-layer extraction, preserving native usage and documenting queue boundaries.
The user then authorized writing research/proposal/ADR records and implementation, with
every existing option mapped correctly and verified. This is a summary, not a transcript.

## Decisions

Accepted [proposal 0004](../proposals/0004-shared-application-services.md) and
[ADR 0006](../adr/0006-shared-application-workflows.md). Preserve commands, data formats,
preview/apply and compatibility imports; fix operation result recording under concurrent
edits. Retain standalone CLI/TUI and the current browser queue boundary.

## Baseline

Branch feat/project-catalogue; clean 0.5.0 working tree at 29da5cf. One pre-existing TUI stash
is preserved. Captured all CLI parameters before implementation. No user projects/remotes
are used for verification. Implementation and verified outcomes will be appended after checks.

## Implementation

Extracted application/context.py, folders.py, projects.py and operations.py. CLI command
registration/formatting stays in cli/; config commands have their own module. TUI imports
shared context directly and uses common root/index/edit/action workflows. API Service
delegates shared workflows while retaining confined evidence, SQLite state and its queue.

DELTA-013 records the stale post-Git save problem. Result recording reloads metadata, merges
checkout result fields, retries three write conflicts, detects removed registrations/device
changes and reports completed Git separately from recording failure. DELTA-014 records
accepted-but-ignored API job options; typed action semantics now reject them before admission.
Omitted folder edit restrictions preserve their previous values.

## Verification so far

The complete CLI parameter contract equals 0.5.0. Forwarding tests exercise configuration
and catalogue overrides, every editable metadata option, classification/declassification,
foreign locations, review boolean pairs, targets, export/import, scan modes, batch/apply/path,
publication target and GUI setup/defaults. Typer completion remains contract-checked; shell
profiles are not modified. Help traversal uses temporary catalogue paths.

Initial checks exposed endpoint-validation ordering and a TUI apply interaction; targeted
regressions pass after correcting preview freshness and endpoint-check ordering. A new test
also assumed a nonexistent --no-open flag; the test now omits --open, preserving the original
interface. CLI/TUI-worker/API concurrent-edit fixtures and catalogue-conflict retries pass;
Git runs once. Frontend graph tests, formatting, TypeScript and production build pass.
Final release/package/native-only checks are recorded below when complete.
