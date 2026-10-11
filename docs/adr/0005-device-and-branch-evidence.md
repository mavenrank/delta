# ADR 0005: Device and branch evidence in a project drawer

Date: 2026-10-11. Status: accepted for the localhost release.
Research: [0003](../research/0003-branch-availability.md).
Proposal: [0003](../proposals/0003-browser-dashboard.md).

## Context

The user asked for Settings-only appearance, a tabbed right-side drawer and an honest account
of what exists on this laptop versus another device or a remote, including retained deprecated
branches. The original prototype used simulated examples. The accepted implementation reads
native Git evidence and keeps remote requests explicit.

## Decision

- Use the full-width catalogue and reusable shadcn Sheet/Tabs. React Router owns page and
  project/tab URLs; direct reload and back navigation work. Closing restores the clicked row's
  focus where the row remains present. Nested metadata editors use the same shared primitives.
- Keep device registration distinct from observation. Local paths are checked on this device;
  other-device absolute paths retain their native syntax and are never probed here.
- Local refs, cached selected-remote refs and advertised tips are independent fields. Resolve
  cached identity from real fetch refspec destinations, including custom namespaces. Record the
  local tracking ref and cached comparison tip; a different listing remote does not change it.
- Use bounded native readers with GIT_NO_LAZY_FETCH=1. An available tip commit proves neither
  complete ancestry/blobs nor checked-out files. Expose shallow/partial/sparse flags.
- Queue explicit ls-remote branch listings, scoped by project/copy/remote/endpoint. Record a
  successful command and timestamp; it is not a guarantee that the host revealed every branch.
  Reject endpoint changes while queued. A failed/oversized check does not replace the last good
  listing; Jobs records the error, and the prior snapshot's timestamp remains visible.
- Store lifecycle/retention labels in local SQLite under project + device + copy path + full
  refs/heads identity. Require an existing local ref. Active/deprecated/not-set metadata never
  changes Git refs. Labels do not automatically follow renames or reconcile across devices/stores.
- Keep YAML schema_version=1 and stable project/copy IDs. Folder rules are an additive 0.5 field,
  defaulting empty when reading existing 0.4 records; read-only loading never rewrites them.
  All interfaces writing a catalogue must use the upgraded code: strict older readers reject
  unknown folder_rules instead of ignoring privacy. Portable export omits device-local rules,
  paths, notes and protected entries. Lifecycle/cache data never enters portable exports.
- Sensitive/local inspection remains available while their managed remote operations are blocked.
  No branch creation/switch/prune/delete/push in this slice.

## Consequences and verification

The GUI distinguishes a retained local branch, stale cached branch, remote-only advertised branch
and advertised commit available locally without conflating them. Cache freshness is explicit.
This is one device's view, not a live query of every computer or a server synchronization service.

Fixture tests cover multiple remotes, custom refspecs, changed queued endpoints, linked worktrees,
bare/detached/unborn Git, shallow/partial history and policy changes. Browser checks cover direct
URLs, focus restoration, nested editors, themes and laptop/mobile layouts. Symlink escape testing
requires Windows symlink privilege and is skipped when unavailable; traversal tests still run.

Future work: renamed-ref reconciliation, incremental histories, cross-device authentication and
load measurement. The first version deliberately preserves branch history and lifecycle notes.
