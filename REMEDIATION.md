# Remediation

A checked item means the corresponding change was implemented and verified.
An unchecked item is remaining work. Issue descriptions/history are in [ISSUES.md](ISSUES.md).

## DELTA-001
- [x] Align package, CLI, lockfile and VERSION.txt.
- [x] Derive the TUI header from the package version.
- [x] Preserve historical releases in canonical Changelog.txt and document its location.
- [x] Verify version consistency and record resolution.

## DELTA-002
- [x] Retain valid parent repositories alongside nested repositories.
- [x] Validate Git markers, recognize real worktrees and prevent recursion through directory links.
- [x] Verify nested roots, invalid markers and overlapping scan roots using temporary fixtures.
- [x] Record resolution and any remaining discovery limitations.

## DELTA-003
- [x] Make missing config inspection return defaults without writing.
- [x] Keep explicit config initialization/addition working, including relative config paths.
- [x] Verify read-only inspection and explicit save behavior.
- [x] Record resolution.

## DELTA-004
- [x] Preserve fetch/push direction while retaining remote name/URL compatibility.
- [x] Show endpoint direction in repository details.
- [x] Verify separate/disabled push URLs with local fixtures.
- [x] Verify selected-upstream operation behavior.
- [x] Record resolution.

## DELTA-005
- [x] Identify scan runs and ignore messages from earlier refreshes.
- [x] Apply active search/category filters to streamed batches.
- [x] Verify repeated refresh and filtering in Textual.
- [x] Record resolution.
