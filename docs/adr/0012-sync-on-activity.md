# ADR 0012: Sync on activity

Status: accepted, 2026-12-23 (reviewed by the fleet orchestrator, approved by the owner)

## Context

A full scan and sync ran every 30 minutes on every machine, whether or not anything had changed.
The owner wants syncing to follow work ("if i am working with these things then its necessary to
sync and save them") and never to lose work, while keeping friday-mbp light.

## Decision

- **Push on change, pull on look.** The scheduler runs `delta-gate` every 5 minutes. It compares file
  timestamps (git HEAD, logs/HEAD, refs, packed-refs; the project list; config; scan folders) with
  the state recorded after the last sync. Strong changes sync after 60 s of quiet, weak ones (git
  index, T3 state database) at most every 30 min, and a heartbeat runs every 6 h. Looking (opening the
  app, `delta ls`) pulls if the data is more than 10 min old.
- **Nothing is lost.** Project-list edits are pushed about 10 s after they're made. A sync that
  reaches no peer is recorded as unsent and retried at every check. The app server shares anything
  unsent before it exits. Code itself is never moved; work that sits uncommitted or unpushed for
  more than 24 h is shown as "at risk".
- **Merges work field by field** (`Entry.stamps`). The newest edit of each field wins, ties break
  deterministically, and notes keep every line from both sides. Merging never deletes an entry, so a
  wiped copy is refilled from the others.
- **No stacking.** A lock file in the cache (taken over after 15 min if a run crashed), plus
  `MultipleInstances IgnoreNew` on Windows. The Mac job is a low-priority background process.
- **Fewer remote commands.** Peers are no longer asked to rescan over SSH; only sftp runs remotely.

## Measured

On friday-mbp, the check takes 0.02 s of CPU (48 checkouts, 206 file checks in 2 ms). A full sync
there is about 3 s of CPU (12.7% of the machine for about 3 s).

## Not yet

Two hubs (Fjora and friday-mba reconciling when both are awake) wait for the restricted SSH design.
Delta's own key, a forced-command endpoint and a non-admin account on Fjora come first, so the new
hub links don't use general admin keys.
