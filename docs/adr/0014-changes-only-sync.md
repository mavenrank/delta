# ADR 0014: Changes-only sync, out of the way

Status: accepted, 2026-12-30. Requested by the owner through the fleet orchestrator.

## Context

On 2026-12-27 the owner stopped Delta and CCS everywhere: they loaded the disk and CPU while gaming.
The 5-minute change check (ADR 0012) was already cheap, about 0.1 CPU-seconds and a few hundred
stats. The sync it triggered was not. Every sync re-inspected every checkout, and activity (T3's
database, an editor refreshing `.git/index`) triggered one every 30 minutes while the owner worked.

On Fjora (100 Git checkouts, 124 projects) one sync cost:
- 196 Git processes and 11,202 folders listed;
- 6–7 CPU-seconds;
- 190 MB read and 169 MB written.

Most of the I/O came from one checkout: a sparse, partial clone with Git LFS files whose index entries are
stat-dirty. Each `git status` piped about 167 MB through `git-lfs filter-process`. Delta can't refresh
that index (a scan never writes to a repository). An ordinary `git status` run there by the owner would.

The owner's requirements: look for changes only and pull only changes; no pausing just for running on
battery (io and friday-mba always are); caps so Delta never gets in the way of games. The schedule's
shape (the 5-minute check, two hubs) is approved and stays.

## Decision

- **Stat-only change detection per checkout.** A full inspection records each checkout's watch
  list: HEAD, index, logs/HEAD, ORIG_HEAD, packed-refs, config, FETCH_HEAD, the stash, and every
  folder under `refs/` except `refs/tags`. For a worktree or submodule it also records the `.git`
  file. Refs are written by renaming a lock file, so a ref folder's timestamp moves with every
  branch update. The git folder's own timestamp is not watched: every git command's lock file
  moves it. The list and its (mtime, size) stamps live in `~/.cache/delta/scan-memo.json`, which
  is never shared.
- **The walk runs only when the layout changed.** It runs when the timestamp of a scan folder, or of
  a folder of projects inside one, changed. Project folders themselves are not watched, since files
  come and go in them all the time.
- **An unchanged snapshot is not re-sent.** A sync with nothing new keeps the last snapshot and its
  `taken_at`. A full inspection runs every 6 hours. It also bumps the snapshot, so other machines can
  still tell "quiet" from "off".
- **Exchanges send only changes.** The bundle gets two optional fields, `have` and
  `catalogue_sig`, which are validated like the rest. They are used only when both sides are 0.15,
  so 0.14 machines keep working. If a hub loses data (for example after a restore), its `have`
  says so and the next exchange re-sends it.
- **Out of the way.** These are CCS's rules, in `delta.quiet`, applied to scheduled runs only:
  - Priority: Windows background mode, then below-normal priority (in that order: background mode
    resets the class), EcoQoS, and a 10 % job-object CPU cap. On macOS, nice 10 with throttled
    disk I/O.
  - Pausing: a due sync waits while a game is in front, or while CPU or GPU is above 50 %, or the
    battery is below 20 % and not charging. It waits at most 15 minutes.
  - The busy check runs only when a sync that scans is due, so a quiet check costs nothing extra.

## Consequences

- An uncommitted edit that touches no Git file shows up within 6 hours instead of within 30 minutes.
  The editor's own `git status` usually refreshes the index sooner, and that counts as a change.
- A run that does wait still runs at once if someone asks (`delta sync`, the app).
- EcoQoS runs the work on slower, efficient clocks. A full inspection then takes a few more
  CPU-seconds, and more energy-efficient ones; it now happens once every 6 hours instead of every
  30 minutes.
