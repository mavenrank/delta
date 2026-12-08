# Lean rework

Date: 2026-12-08.

## Requirements

The user disliked the October redesign. They asked for the values they had expressed across threads
to be collected ([values](../values.md)). Then they asked to remove all stashes and uncommitted work,
scrutinize the codebase, cut it down massively and implement features in batches of commits.

Stated goals, across threads: keep projects across laptops and T3 threads. Show which copy was updated
and which branches exist, where the code is and which projects are archived. Spin up new ideas as part
of project management.

## Decisions

- Dropped the stash (TUI detail panel, already integrated in 0.4.0) and the uncommitted Oct 15 audit
  record. Patches were kept outside the repository.
- Work happens on branch `rework/lean`, from `feat/project-catalogue`. Nothing is pushed.
- Scope: [proposal 0005](../proposals/0005-lean-project-first-rework.md),
  [ADR 0007](../adr/0007-lean-project-first-core.md).
- Defaults chosen by the agent, open to the user's review in values.md: project-first, CLI + TUI +
  static HTML, one `private` flag instead of five categories, cross-device through a synced data folder.

## Implementation

Commits on `rework/lean`: design records, lean core (removing GUI/API/policy code), ideas and statuses,
T3 thread linking, sync, HTML dashboard, TUI, fetch/pull, and the 0.6.0 release.

## Verification

- 24 unittest cases on temporary repos, data folders and a synthetic T3 database: discovery, Git state,
  grouping, private exclusion, CLI commands, two-machine sync through a bare hub, dashboard escaping,
  a TUI pilot, and fast-forward/skip rules. `ruff check` passes.
- Read-only smoke run against the real scan folders on Fjora, using a throwaway data directory:
  108 checkouts and 99 projects; ~36 s cold, ~3.5 s warm. Threads linked (cadence 8, chamber 13).
  The dashboard rendered without console errors.
- Real-data findings: `mental-math` and `video-analyses-2` fail with Git "dubious ownership"
  (owned by the Codex sandbox account). `tunevault/tmp/uv-cache/sdists-v9` has an invalid `.git` file.

## Open questions

The values document still needs the user's keep/drop marks. The shared data folder choice
(private Git remote, Syncthing or Fleet) is the user's decision.
