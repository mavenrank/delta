# Delta

Every project, on every machine. Delta answers:

- What projects do I have, including ideas that have no code yet?
- Which laptop has which copy, and which copy is newest?
- What is dirty, unpushed, behind, stashed, or only on a remote?
- Which projects are active, paused, deprecated or archived, and what replaced them?
- Which T3 Code threads worked on each project?

It is a small Python CLI with a terminal UI and a generated HTML dashboard. It uses native Git and
reads only, apart from the explicit `fetch`, `pull` and `sync` commands.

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

## Across machines

`delta scan` writes `machines/<machine>.json` into `data_dir` (default `~/.local/share/delta`), next to
`projects.yaml`. Put `data_dir` somewhere every machine shares:

- **Git:** make it a repo with a *private* remote, then run `delta sync` on each machine
  (scan, commit, pull --rebase, push).
- **Syncthing / Fleet:** point `data_dir` at a synced folder and just run `delta scan`.

Checkouts sharing a remote (including GitHub + Codeberg mirrors) become one project automatically.
Repos without remotes group by folder name; `delta set` pins anything that groups wrong.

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
