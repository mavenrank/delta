# Issue tracker

Observed defects only. Fix checklists are in [REMEDIATION.md](REMEDIATION.md).
Keep IDs and history after resolution. Feature plans belong in docs/proposals/ and ROADMAP.md.

DELTA-001 to DELTA-014 concern code that 0.6.0 removed (ADR 0007). Their history is kept for reference.

## DELTA-001: Version values disagree
Severity: medium. Status: resolved.
Observed: 2026-10-11.
VERSION.txt and the release history report 0.3.0, while package metadata, CLI and TUI report 0.2.0.
History: 2026-10-11 — confirmed on clean HEAD 37e9425.

History: 2026-10-11 — resolved in 0.3.1; tests.test_baseline passes on Windows.

## DELTA-002: Scanner can hide a valid parent repository
Severity: high. Status: resolved.
Observed: 2026-10-11.
A Git root with at least three child repositories is treated as a container and omitted.
Finding a .git marker also does not prove the location is a valid Git repository.
History: 2026-10-11 — confirmed in scanner.py during catalogue design.

History: 2026-10-11 — resolved in 0.3.1; tests.test_baseline passes on Windows.

## DELTA-003: Reading a missing config writes a file
Severity: medium. Status: resolved.
Observed: 2026-10-11.
config.load() saves a default file on absence, so inspection commands and initial scanning can mutate disk.
History: 2026-10-11 — confirmed in config.py.

History: 2026-10-11 — resolved in 0.3.1; tests.test_baseline passes on Windows.

## DELTA-004: Remote endpoint direction is discarded
Severity: medium. Status: resolved.
Observed: 2026-10-11.
Remote parsing deduplicates by name and URL without retaining whether the endpoint is for fetch or push.
This obscures intentionally disabled or different push destinations.
History: 2026-10-11 — confirmed in git_ops.py and git_info.py.
History: 2026-10-11 — resolved; directional endpoints and selected upstreams pass local Git fixture checks.

## DELTA-005: Refresh workers can interleave stale results
Severity: medium. Status: resolved.
Observed: 2026-10-11.
Starting another scan clears the view but older workers still post batches and completion messages,
which have no scan identity. Filter state is also bypassed by incoming batches.
History: 2026-10-11 — confirmed in app.py and scanner_worker.py.

History: 2026-10-11 — scan identities and streamed filters verified by tests.test_tui; resolved.

## DELTA-006: Git history fields and Unicode decoding are ambiguous
Severity: medium. Status: resolved.
Observed: 2026-10-11.
Pipe-separated commit subjects can shift author/date fields, and default Windows decoding can
corrupt Unicode repository paths and messages.
History: 2026-10-11 — confirmed while integrating the saved detail panel.
History: 2026-10-11 — resolved; UTF-8 Git readers, NUL log fields and literal text rendering verified with Unicode/pipe fixtures and Textual checks.

## DELTA-007: Separate rows can share a sensitive Git store
Severity: high. Status: resolved.
Observed: 2026-10-11.
Per-entry policy alone misses linked worktrees sharing history with a sensitive entry and source
folders nested inside protected project roots.
History: 2026-10-11 — found during policy review of multiple checkout support.
History: 2026-10-11 — resolved; linked-worktree, nested-folder and unrelated-reference fixtures pass; protected aliases are excluded from export and policies reload for each applied batch item.

## DELTA-008: Foreign device paths use current-device normalization
Severity: medium. Status: resolved.
Observed: 2026-10-11.
Registering a server POSIX path on Windows can attach the current drive and collapse case-sensitive
foreign locations, rather than preserving the server path.
History: 2026-10-11 — found while reviewing location --machine behavior.
History: 2026-10-11 — resolved; foreign POSIX paths retain case and syntax without local Git probes; store and CLI fixtures pass.

## DELTA-009: Local readers can lazily fetch missing objects
Severity: high. Status: resolved.
Observed: 2026-10-11.
The native subprocess readers lacked GIT_NO_LAZY_FETCH, allowing Git to contact a promisor remote
during object inspection in a partial clone. A local filtered-clone fixture confirms ordinary
cat-file obtains an absent blob, while the corrected Delta reader refuses it.
History: 2026-10-11 — shared runner disables lazy fetching; verified in tests.test_web.


## DELTA-010: Fast jobs can leave the browser showing an old snapshot
Severity: medium. Status: resolved.
Observed: 2026-10-11 during GUI fixture verification.
A coalesced active job can already be terminal when returned by submission. Seeding the
browser's observed state from that terminal response prevents completion detection and detail refresh.
History: 2026-10-11 — seed submitted jobs as queued; immediate terminal outcomes now refresh local
catalogue and open details. Verified with a fixture listing followed by advertised-branch display.

## DELTA-011: Merge graph edges can point to a displaced lane
Severity: medium. Status: resolved.
Observed: 2026-10-11 during commit graph review.
Inserting a later merge parent can shift an earlier parent's lane after its edge was assigned.
History: 2026-10-11 — compute destinations after every parent insertion and reserve boundary lanes;
verified with a reconverging merge regression and truncated octopus parents.

## DELTA-012: Publication metadata can override an explicit local classification
Severity: high. Status: resolved.
Observed: 2026-10-11 in a failing API fixture regression.
Saving category=local with publication=published previously returned success and changed the
derived category to public, enabling future managed fetches. The two form choices contradicted
each other without a validation error.
History: 2026-10-11 — reject conflicting category/publication metadata before saving and constrain
the form's publication choices. The regression verifies rejection, retained local category and
continued denial of network operations.

## DELTA-013: Completed native operations can fail while saving stale metadata
Severity: medium. Status: resolved.
Observed: 2026-10-11 during CLI/app architecture review.
CLI/TUI previously saved the Store loaded before Git ran. A concurrent catalogue edit
causes the optimistic revision guard to reject that save after Git has completed. The
operation result and timestamps are then missing, although the user's edit is protected.
History: 2026-10-11 — application services now reload and merge result fields; fixture
regressions verify concurrent CLI/TUI/API edits survive; result writes retry without repeating Git. No completed Git action is replayed.

## DELTA-014: API job options can be accepted without affecting the operation
Severity: medium. Status: resolved.
Observed: 2026-10-11 during operation adapter audit.
The API Job.remote field previously accepted an alternate remote for fetch/update/clone,
but those operations used saved project metadata. Index also accepted project/path fields
that were ignored. This makes accepted requests misleading.
History: 2026-10-11 — reject unsupported action/option combinations before queue admission;
valid check-remote selection remains supported. API rejection, alternate-remote listing and the full CLI contract/forwarding fixtures pass.

History: 2026-10-11 — both corrections verified with temporary local repositories; no user project was scanned or contacted.
