# Run and use the local GUI

## Build and start on Windows

Install native Git, uv and Bun. The repository's `.python-version` selects Python 3.12 without
pinning a patch release. From the repository:

```powershell
uv sync --extra web
cd web
bun install --frozen-lockfile
bun run build
cd ..
uv run --extra web delta gui --open
```

Open http://127.0.0.1:8877. Use `--port 8878` if another local preview occupies the default port.
No Docker is required. Built wheels include the generated assets; building from a source checkout
requires the Bun build above. CLI/TUI remain `uv run delta ...` and need no web dependencies.

`--config PATH`, `--catalogue PATH` and `--state-dir PATH` select local state; they are optional.
Default config is ~/.config/delta/config.yaml, catalogue is beside it unless configured otherwise,
and browser cache/queue history lives in .delta-state/web.sqlite3 beside the catalogue.
The SQLite cache contains local observations and branch notes; keep it private with local catalogue
files. It is not a portable export. Changing a state directory starts another independent cache.

## Bring the existing folders into view

1. In Folders & rules, add GitHub, Codeberg, Repos and non-git-code by absolute path. Add any custom
   roots you want. Adding a rule saves discovery scope; it does not move files or initialize Git.
2. Keep non-git-code local and excluded from exports. The form supplies that default for this name.
   Mark any other sensitive root explicitly. Strongest overlapping project/folder/shared-store policy wins.
3. Choose Index folders and review the action. Discovered entries start unclassified. Classify them
   after inspection: public, reference, local, adopted or sensitive. Folder/host names never imply ownership.
4. Search, filter by root/category and inspect duplicate candidates. Matching upstream URLs never
   cause Delta to merge or remove folders, files or histories.

Indexing recognizes repositories and code/project markers using the existing recursive scanner;
ordinary nested folders inside a recognized project are not all inferred to be separate projects. Register a missed project by its
existing path. Roots are traversed without following directory links. The GUI, CLI scan/index and
TUI use current-device folder rules; old CLI scan_folders remain supported.

## Five project policies

| Category | Intended use | Managed remote operations |
| --- | --- | --- |
| public | Your public/planned project | Fetch and explicit branch listing |
| reference | Other people's source you want nearby | Download, fetch, clean fast-forward pull |
| local | Yours, unpublished/local Git or ordinary folder | Blocked |
| adopted | Imported work awaiting publication review | Fetch/listing; review and manual publication plan |
| sensitive | Private work kept on this device | Blocked; local inspection remains available |

Unclassified entries also block remote actions. Project policy is checked again when a job starts.
Privacy is enforced by Delta's managed operations and exports; other Git tools retain their own behavior.
Delta never executes a push. Adoption review records contents, history, licensing, attribution and
destination/account checks in metadata. Accounts are labels; native Git/SSH supplies authentication.

## Source library, devices and branches

Save your preferred source-library root in Settings. Add a reference with a source URL without a
checkout, then review Download source. A destination must be beneath this root or a registered
folder; an existing directory is never overwritten. Existing copies can be registered in place.

A row distinguishes local checkout, missing folder, not-downloaded source and other-device metadata.
Register another computer's absolute path in Overview; this server never probes that machine.
Portable import/export is metadata transfer, not continuous checkout synchronization.

Click a project to open its right-side shadcn Sheet. Tabs: Overview, Branches, History, Changes,
Remotes, Docs and Skills. Links retain page/project/tab; reload/back work through React Router.
Escape closes panels and returns focus to the clicked row when that row is still present.

Branches separates local refs, cached refs mapped through the selected remote's actual fetch
refspecs, and advertised tips. Check remote is an explicit queued `ls-remote --heads` request;
its timestamp/endpoint describe a snapshot. Cached refs may be stale; a listing can hide refs and
absence does not prove deletion. Failed checks preserve the prior successful snapshot; inspect
Jobs for their error and do another check when appropriate.

Local tracking comparisons name the cached upstream and tip used. Choosing a different listing
remote never silently changes branch tracking. An available advertised commit object does not
prove all ancestor commits/blobs or checkout files exist. Shallow/partial/sparse flags appear in
Overview. Inspection disables Git's implicit lazy fetching.

Lifecycle labels and retention notes apply to an existing full local ref on a specific device/copy.
Deprecated labels never delete, prune, switch or rename branches. Rename/shared-store/device label
reconciliation remains future work; labels do not automatically follow a renamed branch.

History draws actual parent edges from at most 100 locally available commits. Dashed boundaries
leave that window. Changes shows staged/unstaged literal previews, bounded to 400 lines each;
operation outcomes show before/after checkout IDs. Link-outs use native remote URLs, with Settings
mappings for custom Forgejo hosts and SSH aliases. Credentials stay in Git/SSH.

## Actions and resource limits

Refresh reads local state; it never silently fetches. Fetch downloads refs/history without advancing
checked-out files. Pull ff-only is limited to reference copies and refuses dirty, pinned, detached,
diverged, unexpected-branch or missing-upstream copies. Each remote action has a preview and Queue action.

Jobs has one worker, at most 100 waiting jobs and a default five-second delay between starts for
one host. Adjust delay from 0–300 seconds, pause/resume admission, or cancel a waiting job. Pausing
lets active work finish or time out. Identical jobs coalesce. At most 200 completed outcomes remain.
Interrupted jobs are marked after restart and never replayed automatically.

Two native Git processes may run at once in each Delta application process. Output is limited to
2 MiB per stdout/stderr stream; commands have deadlines. Common Git-store mutation locks also
coordinate separate CLI/API processes. A leftover delta-operation.lock requires checking that the
recorded process has ended before manually removing it. These controls bound competing work;
they are not an OS CPU/RAM cap, a global scheduler or a multiple-server deployment guarantee.

## Documentation, themes and setup

Docs/Skills reads root Markdown/text files and docs/, .agents/skills/, .opencode/skills/ and
.claude/skills/. Up to 200 files, 600 visited directories and 256 KiB per preview. Links/junctions,
hidden/dependency directories and files outside the project are excluded. Content is literal text;
scripts/external images stay inactive. Browsing a skill never installs or executes it.

Docs & skills includes a copyable project setup prompt carrying research/proposals/ADRs,
conversation records, short conventional commits, VERSION.txt/Changelog.txt and separate issue
and remediation files. It does not automatically write scaffolding into your projects.

All appearance controls live in Settings. GitHub and Delta slate palettes support light, dark
and system modes; preferences persist in this browser. Motion honors reduced-motion preferences.

The current server binds loopback only and uses session/host/origin guards with bundled assets.
A homelab deployment needs a separately designed authenticated server/device mode. No Forgejo
installation or migration is required to manage ordinary GitHub/Codeberg/Forgejo remotes locally.

[Verified screenshots using test fixtures](screenshots/README.md).
