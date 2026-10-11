# Delta

A local project catalogue with a browser dashboard, CLI and TUI for projects spread across folders, Git hosts and computers.
Inspect Git status, explicitly classify ownership/privacy, keep source copies updated, and track
publication review without moving your existing projects.

## Run on Windows

```powershell
cd C:\Users\FrostyFjord\Repos\delta
uv sync --extra web
cd web
bun install --frozen-lockfile
bun run build
cd ..
uv run --extra web delta gui --open
```

Open http://127.0.0.1:8877. Use `--port 8878` if a preview already occupies that port.
Requires Python 3.12+, native Git and uv; Bun builds the frontend. No Docker required.
The minor Python pin is 3.12. CLI/TUI remain `uv run delta ...` / `uv run delta tui` without web dependencies.
Optional native global installation: `uv tool install .`. See [GUI usage](docs/gui/usage.md).

## First workflow

1. In Folders & rules, add existing roots in place, including GitHub, Codeberg, Repos and custom folders.
2. Keep non-git-code local/excluded and mark sensitive folders explicitly; choose Index folders.
3. Classify each entry: public, reference, local, adopted or sensitive. New entries start unclassified.
4. Add reference source URLs and register copies; review download/fetch/pull actions before queuing.

For terminal setup, use `uv run delta config add "<path>"`, then TUI **c** / **i** to open/index the catalogue.

The full [usage guide](docs/usage.md) covers settings, CLI commands, review checkpoints,
multiple copies/accounts, portable exports and source-library updates.
[config.example.yaml](config.example.yaml) describes the scan roots and source-library location.

## Behavior

- Search projects, paths, tags, notes, account labels and upstreams.
- Inspect branch/dirty/ahead/behind status, remote endpoints, history, diffs and stashes.
- Sort by name, folder, remote, recent activity, category or health.
- Wide terminals show a split detail panel; Enter retains full details on narrow terminals.
- Index folders in place; ownership/privacy are never guessed from a folder name or Git host.
- Reference copies support explicit clone, fetch and clean fast-forward updates.
- Local, unclassified and sensitive entries are denied managed remote operations.
- Sensitive policy also protects known shared Git stores and nested project folders.
- Adopted work tracks contents/history/license/attribution/destination review.
- Publication plans verify a reviewed target; Delta does not execute the push.
- Portable export omits sensitive/protected aliases, unclassified entries, notes and checkout paths.
  Remaining metadata still needs review before sharing.

## CLI examples

```powershell
uv run delta scan --detail
uv run delta config show
uv run delta catalogue list --search tools
uv run delta catalogue classify PROJECT_ID sensitive
uv run delta catalogue add ripgrep --category reference --upstream https://github.com/BurntSushi/ripgrep.git
uv run delta catalogue clone ripgrep
uv run delta catalogue update ripgrep --apply
uv run delta catalogue duplicates
uv run delta version
```

Managed operations preview by default; `--apply` executes them.
Authentication stays in Git/SSH. Source updates do not install applications or manage releases,
LFS, submodules and build dependencies automatically.

## Browser dashboard

React/Vite/Bun with reusable shadcn components and React Router. Search/filter the full catalogue;
open a right-side project drawer with Overview, Branches, History, Changes, Remotes, Docs and Skills.
Local/cached/advertised branch evidence stays distinct; explicit lifecycle labels retain old branches.
Settings holds GitHub/Delta slate light/dark/system themes, source-library roots and custom forge links.

The optional localhost Python API shares native Git/policies with the retained CLI/TUI. Typed jobs
use one worker, a manual host delay, finite queue/history/output and common-store mutation locks.
These controls limit competing work, not OS CPU/RAM. Sensitive/local entries block managed network
operations; publication remains manual. Device registration/portable metadata is not automatic sync.

Read [the GUI guide](docs/gui/usage.md), [architecture](docs/adr/0004-browser-ui-and-bounded-jobs.md)
and [scope](docs/proposals/0003-browser-dashboard.md). The earlier
[example mockup](docs/mockups/catalogue/index.html) remains a design record with simulated actions.

## Development

[AGENTS.md](AGENTS.md) defines the workflow. [docs/README.md](docs/README.md) indexes research,
proposals, ADRs, conversation records and a reusable setup prompt.
[ISSUES.md](ISSUES.md) records observed defects; [REMEDIATION.md](REMEDIATION.md) tracks verified steps.

```powershell
uv run --extra web python -B -m unittest discover -s tests -v
cd web
bun run format:check
bun test
bun run build
```

Tests use temporary local repositories, not working projects or external remotes.
Short Conventional Commits and [SemVer](https://semver.org/) are used.
[VERSION.txt](VERSION.txt) contains the current version; [Changelog.txt](Changelog.txt) is canonical.

[Roadmap](ROADMAP.md) · [MIT license](LICENSE)
