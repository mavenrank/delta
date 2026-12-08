# ADR 0007: Lean, project-first core

Date: 2026-12-08. Status: accepted. Supersedes ADRs 0001–0006 where they conflict.
Proposal: [0005](../proposals/0005-lean-project-first-rework.md).

## Decision

1. **Dependencies:** Python 3.12, Typer, Textual, PyYAML and native Git only. Drop pydantic, FastAPI,
   uvicorn and the Bun/React frontend.
2. **Data:** `projects.yaml` (human-editable project metadata) and `machines/<machine>.json`
   (generated snapshots) live in one `data_dir`. The current machine's full scan, including private
   checkouts, is cached outside `data_dir` in `~/.cache/delta/`.
3. **Identity:** a remote URL normalizes to `host/owner/repo` (SSH host aliases such as
   `github-fleet` map to `github.com`). Checkouts sharing a key form one project (union–find).
   Catalogue entries claim projects by listing remote keys or folder names.
4. **Read-only inspection:** scans set `GIT_OPTIONAL_LOCKS=0`, never contact remotes and never
   write to repositories. T3's database opens with SQLite `mode=ro`.
5. **Network actions** (`fetch`, `pull --ff-only`, `sync`) are explicit commands. Private projects
   are skipped. `pull` requires a clean checkout with an upstream and no local commits.
6. **Dashboard:** a generated static HTML file with embedded JSON, replacing the localhost API.
7. **Process conventions stay:** docs/research, proposals, ADRs, conversation records,
   Changelog.txt, VERSION.txt, ISSUES.md, REMEDIATION.md, conventional commits.

## Consequences

About 90% of the code goes. Cross-device visibility depends on syncing one folder, which the user
chooses (Git, Syncthing or Fleet). Snapshots are only as fresh as the last `delta scan` on each machine.
Grouping by remote can merge unrelated repos with an identical remote, which is intended (they are the same project).
Grouping no-remote repos by folder name can be wrong; a catalogue entry can override it.
