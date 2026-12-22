# Delta

Every project, on every machine. Delta answers:

- What projects do I have, including ideas that have no code yet?
- Which laptop has which copy, and which copy is newest?
- What is dirty, unpushed, behind, stashed, or only on a remote?
- Which projects are active, paused, deprecated or archived, and what replaced them?
- Which T3 Code threads worked on each project?

It is a small Python CLI with a terminal UI and a generated HTML dashboard. It uses native Git and
reads only, apart from the explicit `fetch`, `pull` (Git) and `sync` (SSH to your own peers) commands.

## Install

```sh
uv tool install .          # installs the `delta` command
delta config init          # writes ~/.config/delta/config.yaml
```

## Daily use

```sh
delta                      # TUI: / filter, a attention, h show archived, r rescan, o open, q quit
delta scan                 # inspect this machine (read-only), update its snapshot
delta ls                   # projects across machines; --attention, --status idea, --machine mac, --all, --json
delta show tunevault       # copies, branches (incl. remote-only), threads, notes
delta threads --unlinked   # T3 threads that don't belong to any project yet
delta report --open        # self-contained HTML dashboard
```

## Ideas and status

```sh
delta new "Photo organizer" -d "FOSS organizer + sharing"   # warns about near-duplicates
delta set tunevault --status deprecated --successor photo-organizer --note "too slow"
delta set delta --t3 projects-manager        # claim every thread of a T3 project
delta link delta https://github.com/mavenrank/delta
delta import-ideas ~/project_ideas           # bring in the old OpenCode/Syncthing catalogue
```

Statuses: `idea`, `active`, `paused`, `done`, `deprecated`, `archived`. The last three are hidden
unless you pass `--all`. Projects with no status show `-`; they are flagged stale after `stale_days`.

## The app

```sh
delta app                  # opens a window; the server stops by itself after the window closes
```

The app is a live view of every project on every machine. Set status right in the table, and open
a project for its copies, commit graph, T3 threads, notes and links. **Sync all machines** asks
peers to rescan, then pulls everything in. Scan, sync, fetch and pull run in a background queue,
and the window updates by itself whenever new data arrives, including from the scheduled sync.
It serves 127.0.0.1 only. `delta app --foreground` keeps the server in your terminal.

## Across machines

`delta scan` writes this machine's snapshot to `data_dir/machines/<machine>.json` (default data dir
`~/.local/share/delta`), next to `projects.yaml`. `delta sync` scans, then exchanges snapshots and
catalogue edits with each peer over SFTP. That means plain SSH, so Tailscale hostnames just work:

```sh
delta config peer ananth@friday-mba      # any ssh target; user@host:path for a non-default data dir
delta sync                               # scan + swap with every peer (newest snapshot per machine wins)
delta autosync --every 30                # schtasks / launchd / cron; `--off` removes it, `--dry-run` shows it
```

Sync is gossip: each machine downloads what the peer has and uploads only what is newer, so one
always-on machine can act as the hub for the rest. A machine with no peers just scans and waits to
be synced with. A peer can also be a local folder (Syncthing, a mounted drive). Catalogue entries
merge by their `updated` time. Logs go to `~/.cache/delta/sync.log`.

Current setup: `friday-mba` is the hub. `fjora`, `notebook14` and `friday-mbp` list it as their peer.

Checkouts sharing a remote (including GitHub + Codeberg mirrors) become one project automatically.
A copy without a remote joins the project whose remote has the same repo name, if exactly one does.
Otherwise it groups with same-named folders on other machines. `delta set` pins anything that groups wrong.

Every T3 Code project folder is scanned too, even outside `scan_folders` (`~/.t3/projects/...`).
That way a T3 project you opened on two laptops shows as one project, with the threads from both.
Scratch chats (`~/.t3/scratch`) and a T3 project opened on your home folder are not projects.

## Private

`delta set <project> --private` or `delta config add <folder> --private`. Private checkouts and
their threads stay in the local cache (`~/.cache/delta`). They are left out of shared snapshots and
skipped by `fetch`/`pull`. This does not control other applications.

## Fetch and pull

```sh
delta fetch grove cadence      # or --all; downloads history, never touches files
delta pull --all               # fast-forward only; skips dirty, ahead, detached and private copies
```

## Configuration

`~/.config/delta/config.yaml` (override with `DELTA_CONFIG`):

```yaml
scan_folders: [~/Repos, ~/GitHub, ~/Codeberg, ~/non-git-code]
private_folders: [~/non-git-code]
repos_only: []           # scan folders where only Git repos count (a mixed ~/Documents)
data_dir: ~/delta-data
machine: fjora            # defaults to the hostname
editor: code
stale_days: 90
t3_state: ""              # defaults to ~/.t3/userdata/statev2.sqlite
t3_environment: ""        # T3 environment id, enables t3-thread:// links
```

## Development

`uv run python -m unittest` · `uv run ruff check src tests`. Records live in [docs/](docs/README.md);
releases in [Changelog.txt](Changelog.txt) and [VERSION.txt](VERSION.txt).
