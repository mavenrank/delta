# Delta

A native terminal catalogue for projects spread across several folders, Git hosts and computers.
Inspect Git status, explicitly classify ownership/privacy, keep source copies updated, and track
publication review without moving your existing projects.

## Run on Windows

```powershell
cd C:\Users\FrostyFjord\Repos\delta
uv run delta tui
```

Requires Python 3.12+, native Git and uv. Optional global installation: `uv tool install .`.
Built with Python, Textual, Typer, Pydantic and YAML.

## First workflow

1. Add your scan folders with `uv run delta config add "<path>"`.
2. Open the TUI, wait for scanning, press **c** for the catalogue and **i** to index.
3. Press **m** or Enter to classify each entry: public, reference, local, adopted or sensitive.
4. Add source URLs with **n**; preview download/fetch/update before choosing the action button.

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

## Browser design

A clickable [design mockup](docs/mockups/catalogue/index.html) explores GitHub-inspired and Delta
slate light/dark themes, folders/privacy rules, commit lanes, docs/skills and a bounded job queue.
It uses example data and simulated actions, with no Git/filesystem access.
The React/Vite/shadcn API-backed implementation and folder-wide rules remain proposed:
see [proposal 0003](docs/proposals/0003-browser-dashboard.md).

## Development

[AGENTS.md](AGENTS.md) defines the workflow. [docs/README.md](docs/README.md) indexes research,
proposals, ADRs, conversation records and a reusable setup prompt.
[ISSUES.md](ISSUES.md) records observed defects; [REMEDIATION.md](REMEDIATION.md) tracks verified steps.

```powershell
uv run python -m unittest discover -s tests -v
```

Tests use temporary local repositories, not working projects or external remotes.
Short Conventional Commits and [SemVer](https://semver.org/) are used.
[VERSION.txt](VERSION.txt) contains the current version; [Changelog.txt](Changelog.txt) is canonical.

[Roadmap](ROADMAP.md) · [MIT license](LICENSE)
