# ADR 0005: Device and branch evidence in a project drawer

Date: 2026-10-11. Status: proposed; interactive mockup revised.
Research: [0003](../research/0003-branch-availability.md).
Proposal: [0003](../proposals/0003-browser-dashboard.md).

## Context

The user asked to move all appearance controls into Settings, open project details in a right-side
drawer with tabs, and distinguish what exists on the current device from remote-only and deprecated
branches. Their owned projects are the first priority. The native 0.4.0 release has no live web API
or persisted branch lifecycle model.

## Proposed decisions

- Keep the main catalogue full-width. Add a This device column distinguishing registered local
  checkout, source URL saved but not downloaded, and project known only on another device.
- Clicking or pressing Enter/Space on a project opens a modal right-side drawer. Use Overview,
  Branches, History, Changes, Remotes, Docs and Skills tabs. Close with the button, backdrop or Escape;
  restore row focus and list scroll. Respect keyboard tab navigation and reduced motion.
- Keep GitHub-inspired/Delta palettes and light/dark/system choices in Settings only.
- Branch evidence has independent local-ref, cached-ref, advertised-ref, tip-availability and
  checkout-location fields. Use bounded native Git readers with implicit lazy fetching disabled.
  Keep complete file/history availability separate from tip availability.
- Remote listings are explicit typed queue jobs, scoped to the selected remote and endpoint.
  Reload current policy at execution. Record success, completeness, endpoint and timestamp.
  Failed or partial checks retain the last good snapshot, clearly stale/unknown; they do not assert
  remote absence. Cached refs do not become live remote truth simply because a drawer was opened.
- Ahead/behind and merge status cite the upstream/base ref and commit IDs used. Report unknown when
  the necessary objects or ancestry are unavailable. Selecting a different remote does not silently
  change the configured upstream or reinterpret an origin comparison as a backup comparison.
- Store active/deprecated/not-set labels and retention notes separately from Git state. Prioritize
  lifecycle editing for owned projects. Label keys need project + full ref identity, with device/shared
  store reconciliation; do not assume names or commit hashes are permanent branch IDs. Migrate
  catalogue schema explicitly before saving these fields in production.
- Keep local unpublished and sensitive inspection available; block network listing/fetch actions
  according to project, folder and shared-store policy. Other device registration is metadata,
  not live observation or permission to query that machine.
- Branch creation, switching, pruning, deletion and push are outside this iteration. A deprecated
  label never triggers cleanup. Future destructive actions need distinct previews and authorization.

## Consequences and acceptance

The browser can explain a stale cached upstream, a local-only retained branch, a cached branch with no
local branch, and an advertised branch whose tip is absent locally without conflating those states.
The prototype uses fixtures and simulated listings; it proves no real remote/device status.
This design does not add server access to sensitive laptop inventory.

Before production acceptance, verify multi-remote name collisions, nonstandard fetch refspecs,
linked worktrees, bare/detached/unborn states, partial/shallow clones and disabled lazy fetch.
Verify listing failures, incomplete/hidden results, endpoint changes while queued and local/sensitive
policy changes. Test stale timestamps and unknown freshness, plus catalogue schema migration and
renamed refs. Check keyboard focus, nested dialogs, scrolling and laptop/mobile layouts.
