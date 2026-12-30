# Delta

Every project, on every machine. Delta answers:

- What projects do I have, including ideas that have no code yet?
- Which laptop has which copy, and which copy is newest?
- What is dirty, unpushed, behind, stashed, or only on a remote?
- Which projects are active, paused, deprecated or archived, and what replaced them?
- Which T3 Code threads worked on each project?
- Which account owns each remote, is it public or private, does it still exist, and is every copy pushed?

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

### Restricted endpoint (preferred)

A Delta-only key that can do nothing but sync, instead of sftp with your normal SSH keys:

```sh
delta keygen                                   # on each machine: ~/.ssh/delta_ed25519 (prints the public key)
delta hub-line delta_ed25519.pub --peer fjora  # on the hub: the authorized_keys line for that peer's key
delta config peer endpoint:ananth@friday-mba   # on the peer
```

The line looks like `restrict,command="<python> -I -m delta.endpoint --share <data_dir> --hub <hub>
--peer <peer>" ssh-ed25519 ...`. With it, the key can run `version`, `pull` and `exchange` (one SSH
session per sync), and nothing else: no shell, sftp, terminal or forwarding. Pushes are size-capped
and validated, and a bad one changes nothing. The fleet exclusions apply on the hub too, and each key
gets 6 syncs a minute. Refusals are logged in `<data_dir>/.endpoint/endpoint.log`.

### Backups

Each day the scheduled check copies `projects.yaml` and `machines/` to `~/.local/share/delta-backups/<date>/`,
where peer keys can't write, and keeps 30 days. `delta restore` lists the backups and `delta restore <date>`
puts one back; the restored values win on every machine at the next sync. Each restore first saves the
current state as `pre-restore-<time>`, so `delta restore pre-restore-<time>` undoes it.

Checkouts sharing a remote (including GitHub + Codeberg mirrors) become one project automatically.
A copy without a remote joins the project whose remote has the same repo name, if exactly one does.
Otherwise it groups with same-named folders on other machines. `delta set` pins anything that groups wrong.

Every T3 Code project folder is scanned too, even outside `scan_folders` (`~/.t3/projects/...`).
That way a T3 project you opened on two laptops shows as one project, with the threads from both.
Scratch chats (`~/.t3/scratch`) and a T3 project opened on your home folder are not projects.

## Sync on activity

`delta autosync` schedules `delta-gate` every 5 minutes. That run only reads file timestamps (no git,
no network), and syncs when something changed:

- a commit, branch change, project-list edit or new project folder → once it has been quiet for a minute;
- editor or T3 activity → at most every 30 minutes;
- nothing at all → a heartbeat every 6 hours, so other machines can tell "quiet" from "off".

A sync then looks for changes only. Git runs only in checkouts whose Git files changed (a stat per
file, nothing read). The scan folders are walked only when a project folder appeared or went away.
An unchanged snapshot isn't sent again, and an exchange carries only what the other side lacks.
Every 6 hours one sync inspects everything, to catch uncommitted edits Git hasn't noticed yet.

Scheduled runs use low CPU and I/O priority: background mode, EcoQoS and a 10 % CPU cap on
Windows; nice 10 with throttled I/O on macOS. A due sync waits while a game is in front, or while
CPU or GPU is above 50 %, or the battery is under 20 % and not charging. It never waits for a
browser, a video or plain battery use, and never for more than 15 minutes.

If no peer answers, the app shows "Not shared since …" and every check retries. The app shares
edits about 10 seconds after you make them and catches up when it opens. Runs never overlap.
Project-list edits merge field by field, so the same project edited on two laptops keeps both changes.
`delta ls --at-risk` lists work that has sat uncommitted or unpushed for more than a day.

## Accounts and remotes

```sh
delta remotes                          # every remote: owner, visibility, each copy's push state
delta remotes --check                  # ask GitHub/Codeberg/GitLab first (network; uses your gh sign-ins)
delta remotes --mine -v private        # filters: --account mavenrank, --visibility unreachable, --json
delta config account github.com/purpledogg-89   # an account of yours that gh isn't signed in to
```

Accounts `gh` is signed in to on any machine count as yours automatically. A check that the API
can't answer falls back to `git ls-remote` with your SSH keys and aliases. So deploy-key repos show
as private, and deleted or renamed ones show as "unreachable". The app checks once a day while open,
or whenever you press the button next to Accounts.

## Chats (CCS)

If CCS (the chat archive) runs on the same machine, each project's **Chats** tab shows how many
chats from any app worked in its folders, where they ran, and links to the latest ones. CCS, in
turn, labels each chat with its Delta project. The two apps only read each other's localhost API:

- `GET http://127.0.0.1:8765/api/projects` (ETag) or `delta projects --json`: every project and the
  folders it lives in on each machine. Paths are matched after `bridge.norm`: forward slashes,
  Windows paths casefolded, no trailing slash. The longest matching folder on the same machine wins.
- Delta reads `GET <ccs_url>/api/activity/by-project` with a 2-second timeout and keeps the last answer.
- Project links: `http://127.0.0.1:8765/#/project/<id>` (add `/remotes`, `/history` or `/chats`).

## Private

`delta set <project> --private` or `delta config add <folder> --private`. Private checkouts and
their threads stay in the local cache (`~/.cache/delta`). They are left out of shared snapshots and
skipped by `fetch`/`pull`. This does not control other applications.

Excluded folders (`exclude_folders`, `exclude_remote_aliases`) go further: Delta never runs git
in them, never lists them, and never contacts their remotes. Remote checks also skip private copies
and never use an SSH alias (deploy keys) for `git ls-remote`.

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
exclude_folders: [~/Documents/fleet*, "*/fleet-mailbox*"]   # never scanned, shared or contacted (the default)
exclude_remote_aliases: [github-fleet*]   # ...nor any repo whose remote uses these SSH aliases
scan_workers: 8           # git processes a scan runs at once (2 keeps a slow laptop light)
repos_only: []           # scan folders where only Git repos count (a mixed ~/Documents)
data_dir: ~/delta-data
machine: fjora            # defaults to the hostname
editor: code
stale_days: 90
accounts: []              # host/owner that are yours beyond gh sign-ins, e.g. github.com/purpledogg-89
t3_state: ""              # defaults to ~/.t3/userdata/statev2.sqlite
t3_environment: ""        # T3 environment id, enables t3-thread:// links
ccs_url: http://127.0.0.1:8787   # the local CCS chat archive; "" turns the link off
ssh_key: ~/.ssh/delta_ed25519   # the Delta-only key that endpoint: peers use
backup_dir: ~/.local/share/delta-backups   # daily copies of the shared data; must be outside data_dir
backup_days: 30
```

## Development

`uv run python -m unittest` · `uv run ruff check src tests`. Records live in [docs/](docs/README.md);
releases in [Changelog.txt](Changelog.txt) and [VERSION.txt](VERSION.txt).
