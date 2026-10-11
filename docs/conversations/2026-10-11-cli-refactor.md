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
