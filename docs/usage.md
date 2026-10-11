# Using Delta

Delta 0.4.0 provides a native terminal UI and CLI. The browser interface is described in
[proposal 0003](proposals/0003-browser-dashboard.md); it is not implemented in this release.

## Start on Windows

From the Delta checkout:

```powershell
cd C:\Users\FrostyFjord\Repos\delta
uv run delta tui
```

Python 3.12+, Git and uv are required. The existing environment can also run
`.venv\Scripts\delta.exe tui`. Optional global installation: `uv tool install .`.

Configuration defaults to `~/.config/delta/config.yaml`. Reading an absent config or catalogue
does not create it. To initialize explicitly:

```powershell
uv run delta config init
uv run delta config add "C:\Users\FrostyFjord\Repos"
uv run delta config add "C:\Users\FrostyFjord\GitHub"
uv run delta config add "C:\Users\FrostyFjord\Codeberg"
uv run delta config add "C:\Users\FrostyFjord\non-git-code"
```

An existing folder reports that it is already configured. These commands save scan roots; they
do not move projects. Folder names and remote hosts do not establish ownership or sensitivity.

See [config.example.yaml](../config.example.yaml). `source_root` defaults to `~/SourceLibrary`.
Set `machine` to a stable device label or leave it empty to use the hostname.
Set `catalogue` to override the metadata path; relative overrides resolve beside the config.
The default catalogue is `catalogue.local.yaml` beside the config, outside Delta's source checkout.

A custom config uses `delta tui -c <path>` and `delta catalogue -c <path> <command>`.

## Index and classify the existing folders

Open the TUI, wait for scanning to finish, press **c** for the saved catalogue, then **i** to index
the scanned projects. Indexing saves unclassified entries in place. It does not initialize Git,
fetch, move directories or guess categories. Press **m** or Enter to edit the selected project.

| Category | Intended use | Managed remote actions |
| --- | --- | --- |
| public | Your project intended for public release | Fetch; reviewed manual publication plan when ready |
| reference | Someone else's source you want to retain | Download, fetch, clean fast-forward update |
| local | Your unpublished local work | Local inspection |
| adopted | Existing work you intend to publish after review | Fetch; publication plan after all review checkpoints |
| sensitive | Work that must stay local | Local inspection; excluded from exports |
| unclassified | Discovered work awaiting your decision | Local inspection |

Classification is a workflow label. It does not change visibility on GitHub, Codeberg or Forgejo.
Sensitive restrictions also cover known linked worktrees sharing Git history and nested folders.
Removing sensitivity requires an explicit declassification action.
A non-Git folder stays non-Git until you initialize it yourself.

CLI equivalents:

```powershell
uv run delta catalogue index
uv run delta catalogue list
uv run delta catalogue classify PROJECT_ID local
uv run delta catalogue classify PROJECT_ID sensitive
uv run delta catalogue set PROJECT_ID --tags "tools,learning" --notes "Review before publishing"
uv run delta catalogue duplicates
```

Selectors accept an exact name or unique ID/prefix. Duplicate candidates match recorded upstream
URLs; histories and files have not been compared. Delta does not merge or delete candidates.

## TUI controls

| Main screen key | Action |
| --- | --- |
| j/k or arrows | Select a repository |
| Enter | Full repository details, history, branches, remotes, diffs and stashes |
| / | Search names, paths, tags, accounts, notes, upstreams and cached health |
| Escape | Clear main-screen search |
| s | Cycle sorting by name, folder, remote, recent activity, category or health |
| g | Cycle category filtering |
| m | Edit the selected project's metadata |
| c | Open the saved catalogue, including sources not downloaded yet |
| a | Add a scan folder |
| r | Refresh local status |
| q / Ctrl+q | Quit |

Wide terminals show a split detail panel. Narrow terminals retain details through Enter.
On the catalogue screen, focus the table to use **n** (add source), **d** (duplicate candidates),
**f** (fetch), **u** (update source files), **x** (download), **p** (publication plan) and **i** (index).
Tab moves between search, category filter and table. Escape returns.

Operations open with a preview. The action button performs the operation after reloading policy
and checking actual local Git state. A publication plan only displays a manual command.

## Keep a source library

Add URLs before cloning. No hosted-provider API is required for ordinary Git remotes.
For example:

```powershell
uv run delta catalogue add textual --category reference --upstream https://github.com/Textualize/textual.git --tags "source,ui"
uv run delta catalogue clone textual
uv run delta catalogue clone textual --apply
uv run delta catalogue fetch textual
uv run delta catalogue fetch textual --apply
uv run delta catalogue update textual
uv run delta catalogue update textual --apply
```

Download defaults to a host/owner/repository folder beneath `source_root`; use `--path` to choose
another destination. Existing destinations are refused. Failed partial clones are retained for inspection.

**Fetch** retrieves history and remote refs without changing checked-out files.
**Update** fetches the selected upstream, then advances a clean branch using `--ff-only`.
Dirty, divergent, detached, pinned, missing or incorrectly tracked checkouts are blocked.
A preview sees cached refs; availability can change after fetching.
When several copies exist on this device, use `--path` to select one.

```powershell
uv run delta catalogue set textual --remote origin --branch main --update ff-only
uv run delta catalogue update --all
uv run delta catalogue update --all --apply
```

Batch updates include only explicitly opted-in, unpinned reference entries.
Pins can be set with `--pin <tag-or-commit>` before downloading; pinned clones are detached.
Git authentication uses your existing SSH/credential configuration. Account labels do not select
credentials. Native Git supports GitHub, Codeberg, a future Forgejo host and other Git endpoints.

Source updates do not install applications, download releases, build code or guarantee a complete
historical backup. Automatic submodule, LFS and dependency management are outside this release.

## Review adopted work and publication destinations

The five checkpoints are `contents`, `history`, `license`, `attribution` and `destination`.
They record your review; Delta does not perform a legal or secrets audit.

```powershell
uv run delta catalogue review PROJECT_ID contents --done
uv run delta catalogue review PROJECT_ID history --done
uv run delta catalogue review PROJECT_ID license --done
uv run delta catalogue review PROJECT_ID attribution --done
uv run delta catalogue review PROJECT_ID destination --done
uv run delta catalogue target PROJECT_ID github-personal --remote github --url git@github.com:YOUR_ACCOUNT/YOUR_REPO.git --account YOUR_ACCOUNT
uv run delta catalogue set PROJECT_ID --publication ready
uv run delta catalogue publish-plan PROJECT_ID --target github-personal
```

Configure the actual Git remote separately. The plan verifies that its sole push URL matches the
saved destination and that the checkout has a clean, attached branch. Multiple destinations may
be saved and reviewed individually. Delta does not create a hosted repository or execute the push.

## Other computers and a future server

```powershell
uv run delta catalogue export portable-projects.yaml
uv run delta catalogue import portable-projects.yaml
uv run delta catalogue location PROJECT_ID "D:\Repos\example" --machine second-laptop
uv run delta catalogue location PROJECT_ID "/srv/repos/example" --machine homelab
```

Export omits sensitive entries and their known protected aliases, unclassified entries, notes and
all checkout paths. Inspect the remaining metadata before sharing: names, tags and remote URLs
are still present. Import adds new IDs and preserves existing entries rather than synchronizing them.
Each computer registers its own checkout paths and Git authentication.
Registering another machine's absolute path does not inspect or operate on that machine.

A server will need its own checkouts. A browser on a server cannot read this laptop's drives.
Sensitive projects stay in the laptop's local catalogue. Delta's restrictions do not govern other
Git clients, and catalogue metadata is not encrypted.

## Development records and verification

Use [docs/README.md](README.md), [ISSUES.md](../ISSUES.md) and [REMEDIATION.md](../REMEDIATION.md).
[Changelog.txt](../Changelog.txt) is canonical; [VERSION.txt](../VERSION.txt) contains the version.
Tests use temporary local Git repositories:

```powershell
uv run python -m unittest discover -s tests -v
```

Browser UI, job scheduling/resource controls, hosted issue/PR integrations and documentation/skill
browsing are proposed follow-ups. The current TUI and CLI perform operations directly.

## Shared application services (0.5.1)

CLI, TUI and API now share framework-free application workflows. Existing commands/options
are unchanged; [the complete option map](cli/option-map.md) explains each destination.
`config show` includes effective current-device folder rules, catalogue path and source root.
Completed Git actions merge result fields into fresh metadata and preserve concurrent edits.
A recording failure is reported separately; inspect the result rather than rerunning Git blindly.
The browser queue cooldown/history still belongs to its server process. Native commands use
the shared Git-store locks and their own bounded process budget. No data migration is needed.
