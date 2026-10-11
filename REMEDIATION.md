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

## DELTA-006
- [x] Use explicit UTF-8 decoding for Git readers.
- [x] Parse Git log fields with NUL separators and display user text literally.
- [x] Verify Unicode paths, pipe subjects, authors and timestamps with local fixtures.
- [x] Record resolution.

## DELTA-007
- [x] Retain device-local Git common-store identity when registering a checkout.
- [x] Block both interfaces for protected parent folders and shared sensitive Git stores.
- [x] Omit associated entries from exports and reload policy for each applied batch item.
- [x] Verify linked worktrees, nested roots and unrelated allowed projects.
- [x] Record resolution.

## DELTA-008
- [x] Preserve foreign absolute paths without probing them as local folders.
- [x] Respect POSIX case sensitivity and Windows path case rules.
- [x] Verify foreign paths via model/store and CLI fixtures.
- [x] Record resolution.

## DELTA-009
- [x] Route native readers through the shared Git environment with implicit fetching disabled.
- [x] Bound concurrent Git processes, output and timeouts without interactive prompts.
- [x] Verify an absent promisor blob stays unavailable to Delta inspection.
- [x] Retain native CLI/TUI behavior and record resolution.


## DELTA-010
- [x] Handle a terminal state returned immediately by job submission.
- [x] Verify the browser refreshes advertised branches after a fast local listing.
- [x] Record the verified outcome.

## DELTA-011
- [x] Resolve parent edge destinations after all lane insertions.
- [x] Reserve space for truncated octopus boundary edges.
- [x] Verify merge reconvergence and displaced-lane regressions with Bun tests.
- [x] Record resolution.

## DELTA-012
- [x] Reproduce conflicting publication/category metadata with an isolated API fixture.
- [x] Reject conflicts without replacing the stored project.
- [x] Constrain reusable publication controls to applicable categories.
- [x] Verify the regression and record the outcome.

## DELTA-013
- [x] Share result recording between CLI, TUI and API.
- [x] Preserve concurrent edits and detect changed checkout registrations.
- [x] Retry only catalogue conflicts; verify Git runs once.
- [x] Report completed Git work truthfully when metadata recording fails.
- [x] Verify CLI, TUI-worker and queued API fixtures and record resolution.

## DELTA-014
- [x] Define typed operation-specific option semantics.
- [x] Reject ignored job fields before native Git or queue admission.
- [x] Preserve supported remote-listing and every existing CLI option.
- [x] Verify option forwarding and record resolution.
