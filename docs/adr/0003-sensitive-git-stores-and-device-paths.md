# ADR 0003: Sensitive Git stores and foreign-device paths

Date: 2026-10-11. Status: accepted.

## Context

A linked worktree shares history and refs with its main repository. Separate catalogue rows do not
create a privacy boundary. A checkout may also sit beneath a sensitive project folder.
A path registered for another computer must not be normalized against the current Windows drive.

## Decision

- Record the device-local Git common-directory identity when a local checkout is registered.
- Both interfaces check the full catalogue before any managed remote operation or publication plan.
  A protected parent folder or common Git store blocks the action even when another row has a less
  restrictive classification.
- Recheck accessible Git identities before execution. Retain known identities for unavailable
  sensitive worktrees, and omit associated entries from portable exports.
- Refresh catalogue policies for each applied CLI batch item.
- Preserve foreign absolute paths using their own Windows or POSIX syntax; never probe those paths
  as local directories when they are registered.
- Keep UTF-8 decoding explicit and use NUL-delimited Git log fields to preserve Unicode and pipe characters.

## Consequences

Linked worktrees can be represented independently for navigation without allowing a classification
alias to bypass a known sensitive Git store. This governs Delta; other Git clients remain separate.
Paths and Git-store identities remain device-specific and are omitted from exports.

## Sources

- [Git worktrees](https://git-scm.com/docs/git-worktree)
- [Git revision parsing](https://git-scm.com/docs/git-rev-parse)
- [Git pretty formats](https://git-scm.com/docs/pretty-formats)

Verified outcomes are recorded in the issue/remediation history and tests/test_access.py.
