# Remediation

A checked item means the corresponding change was implemented and verified.
An unchecked item is remaining work. Issue descriptions/history are in [ISSUES.md](ISSUES.md).

## DELTA-001
- [ ] Align package, CLI, lockfile and VERSION.txt.
- [ ] Derive the TUI header from the package version.
- [ ] Preserve historical releases in canonical Changelog.txt and document its location.
- [ ] Verify version consistency and record resolution.

## DELTA-002
- [ ] Retain valid parent repositories alongside nested repositories.
- [ ] Validate Git markers, recognize real worktrees and prevent recursion through directory links.
- [ ] Verify nested roots, invalid markers and overlapping scan roots using temporary fixtures.
- [ ] Record resolution and any remaining discovery limitations.

## DELTA-003
- [ ] Make missing config inspection return defaults without writing.
- [ ] Keep explicit config initialization/addition working, including relative config paths.
- [ ] Verify read-only inspection and explicit save behavior.
- [ ] Record resolution.

## DELTA-004
- [ ] Preserve fetch/push direction while retaining remote name/URL compatibility.
- [ ] Show endpoint direction in repository details.
- [ ] Verify separate/disabled push URLs and selected-upstream operation behavior.
- [ ] Record resolution.

## DELTA-005
- [ ] Identify scan runs and ignore messages from earlier refreshes.
- [ ] Apply active search/category filters to streamed batches.
- [ ] Verify repeated refresh and filtering in Textual.
- [ ] Record resolution.
